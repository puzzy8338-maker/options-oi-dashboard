# -*- coding: utf-8 -*-
"""Durable repository archive for the official TAIFEX monthly chart inputs.

The repository stores normalized CSVs (not the transient HTTP responses).
A stable manifest records source, date coverage, rows and SHA-256 of each file.
The rolling Actions cache remains a disposable working copy.
"""
from pathlib import Path
from datetime import datetime, date
import argparse
import hashlib
import json
import re
import pandas as pd
import numpy as np
import futures as f

ROOT=Path(__file__).resolve().parent
ARCHIVE=ROOT/'data'/'futures'/'monthly'
KINDS=('futures','TE','TF','SOF')
SOURCE={'futures':f.FUTURES_URL,'TE':f.PRICE_URL,'TF':f.PRICE_URL,'SOF':f.PRICE_URL}


def state_read(path):
    try:
        v=json.loads(path.read_text(encoding='utf-8'))
        return v if isinstance(v,dict) else {}
    except (OSError, ValueError):
        return {}


def key_parts(key):
    m=re.fullmatch(r'(futures|TE|TF|SOF)_(\d{4}-\d{2})',key)
    if m:
        try:
            pd.Period(m.group(2),freq='M')
            return m.groups()
        except ValueError:
            pass
    return None


def keys(kind):
    return ['date','contract'] if kind=='futures' else ['date']


def validated(path,kind,period,sha=None):
    """Reject corrupt/misdated inputs; never synthesize missing observations."""
    raw=path.read_bytes()
    if sha and hashlib.sha256(raw).hexdigest()!=sha:
        raise ValueError('archive SHA-256 mismatch')
    d=pd.read_csv(path,parse_dates=['date'])
    if set(d.columns)!=set(f.empty(kind).columns) or d.empty:
        raise ValueError('empty/invalid monthly archive schema')
    if not pd.api.types.is_datetime64_any_dtype(d.date):
        raise ValueError('invalid archive dates')
    if not d.date.dt.to_period('M').eq(pd.Period(period)).all() or d.duplicated(keys(kind)).any():
        raise ValueError('wrong-month or duplicate archive rows')
    if kind=='futures':
        if not d.contract.isin(set(f.PRODUCTS)-{'TX_EQ'}).all():
            raise ValueError('unexpected contract')
        for col in ('net_trade','net_oi','institutions'):
            d[col]=pd.to_numeric(d[col],errors='raise')
            if np.isinf(d[col].to_numpy(dtype=float)).any():raise ValueError('infinite amount')
        if ((d[['net_trade','net_oi']].notna().any(axis=1)) & (d.institutions!=3)).any():
            raise ValueError('incomplete institution total')
    else:
        col=kind+'_price'
        d[col]=pd.to_numeric(d[col],errors='raise')
        if not (d[col].notna() & np.isfinite(d[col]) & (d[col]>0)).all():
            raise ValueError('invalid price')
    return d[list(f.empty(kind).columns)].sort_values(keys(kind)).reset_index(drop=True)


def read_valid(path,kind,period,sha=None):
    try:return validated(path,kind,period,sha)
    except (OSError,ValueError,TypeError,KeyError):return f.empty(kind)


def manifest(archive):
    d=state_read(Path(archive)/'manifest.json')
    if d.get('version')!=1 or not isinstance(d.get('months'),dict):
        return {'version':1,'source':SOURCE,'months':{}}
    return d


def write_if_changed(path,raw):
    path=Path(path)
    if path.exists() and path.read_bytes()==raw:return False
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_bytes(raw);tmp.replace(path)
    return True


def csv_bytes(frame):
    return frame.to_csv(index=False,date_format='%Y-%m-%d',lineterminator='\n').encode('utf-8')


def merge(preferred,older,kind):
    if preferred.empty:return older.copy()
    if older.empty:return preferred.copy()
    ix=keys(kind)
    d=preferred.set_index(ix).combine_first(older.set_index(ix)).reset_index()
    if kind=='futures':
        d.loc[d[['net_trade','net_oi']].notna().any(axis=1),'institutions']=3
    return d[list(f.empty(kind).columns)].sort_values(ix).reset_index(drop=True)


def stronger(meta,prior):
    """A finalized complete archive supersedes an incomplete/narrow cache."""
    if not meta.get('complete') or not meta.get('finalized'):return False
    return (not prior.get('complete') or not prior.get('finalized') or
            meta.get('from','9999')<prior.get('from','9999') or
            meta.get('through','')>prior.get('through',''))


def restore_history(cache=f.CACHE,archive=ARCHIVE):
    """Seed a new runner from Git, preserving fresher validated cache values."""
    archive,cache=Path(archive),Path(cache)
    count=0
    for key,meta in manifest(archive)['months'].items():
        parts=key_parts(key)
        if not parts or not isinstance(meta,dict):continue
        kind,period=parts
        saved=read_valid(archive/(key+'.csv'),kind,period,meta.get('sha256'))
        if saved.empty:
            print('[Archive] Invalid archived file; will try official source:',key,flush=True)
            continue
        dest=cache/(key+'.csv');state=dest.with_suffix('.json')
        old=read_valid(dest,kind,period);prior=state_read(state)
        combined=merge(old,saved,kind)
        write_if_changed(dest,csv_bytes(combined))
        if old.empty or stronger(meta,prior):
            restored={k:meta.get(k) for k in ('from','through','complete','finalized')}
            restored.update(status='ok' if meta.get('complete') else 'partial',
                            last_attempt=prior.get('last_attempt',0) if not old.empty else 0)
            write_if_changed(state,json.dumps(restored,ensure_ascii=False,sort_keys=True).encode('utf-8'))
        count+=1
    return count


def persist_history(cache=f.CACHE,archive=ARCHIVE,now=None):
    """Archive only validated observations, retain every older month and value."""
    now=(now or datetime.now(f.TZ)).astimezone(f.TZ)
    cache,archive=Path(cache),Path(archive)
    m=manifest(archive);records=m['months']
    changes=0
    for path in sorted(cache.glob('*.csv')):
        parts=key_parts(path.stem)
        if not parts:continue
        kind,period=parts
        fresh=read_valid(path,kind,period)
        if fresh.empty:continue
        fresh=fresh.loc[fresh.date<=pd.Timestamp(now.date())]
        if kind=='futures':
            fresh=fresh.loc[fresh[['net_trade','net_oi']].notna().any(axis=1)]
            if now.hour<18:
                fresh=fresh.loc[~(fresh.contract.eq('ETF') & fresh.date.eq(pd.Timestamp(now.date())))]
        if fresh.empty:continue
        old_meta=records.get(path.stem,{})
        old=read_valid(archive/path.name,kind,period,old_meta.get('sha256'))
        combined=merge(fresh,old,kind)
        valid=combined[['net_trade','net_oi']].notna().all(axis=1) if kind=='futures' else combined[kind+'_price'].notna()
        raw=csv_bytes(combined)
        state=state_read(path.with_suffix('.json'))
        verified=state.get('status') in ('ok','partial')
        prior_ok=not old.empty and old_meta.get('complete') and old_meta.get('finalized')
        complete=bool((verified and state.get('complete')) or prior_ok)
        finalized=bool(complete and ((verified and state.get('finalized')) or prior_ok))
        start=combined.date.min().strftime('%Y-%m-%d');end=combined.date.max().strftime('%Y-%m-%d')
        # Preserve verified query coverage, not the time a failed request happened.
        ranges=[(start,end)]
        if verified and state.get('from') and state.get('through'):
            ranges.append((state['from'],state['through']))
        if not old.empty and old_meta.get('from') and old_meta.get('through'):
            ranges.append((old_meta['from'],old_meta['through']))
        record={'from':min(a for a,b in ranges),'through':max(b for a,b in ranges),
                'complete':complete,'finalized':finalized,'rows':len(combined),
                'valid_dates':int(combined.loc[valid,'date'].nunique()),
                'first_data_date':start,'last_data_date':end,
                'sha256':hashlib.sha256(raw).hexdigest()}
        if kind=='futures':
            record['contract_valid_dates']={str(k):int(v) for k,v in
                combined[valid].groupby('contract').date.nunique().items()}
        changes+=int(write_if_changed(archive/path.name,raw))
        records[path.stem]=record
    m.update(version=1,source=SOURCE,months=records)
    changes+=int(write_if_changed(archive/'manifest.json',
        (json.dumps(m,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode('utf-8')))
    count=sum(1 for k in records if k.startswith('futures_'))
    print(f'[Archive] {count} institutional month files; {len(records)} total monthly series files; {changes} changed',flush=True)
    return count,changes


def refresh_history(start,end,cache=f.CACHE,archive=ARCHIVE,now=None):
    """Fetch the complete first calendar month, then maintain stable month keys."""
    now=(now or datetime.now(f.TZ)).astimezone(f.TZ)
    cache,archive=Path(cache),Path(archive)
    restored=restore_history(cache,archive)
    print('[Archive] Restored from Git:',restored,flush=True)
    spans=list(f.months(start.replace(day=1),end))
    tx_dates={}
    for kind in KINDS:
        for period,a,b in reversed(spans):
            frame,note=f.cached_month(kind,period,a,b,now,cache,f.taifex_month,
                expected=tx_dates.get(period) if kind!='futures' else None)
            if kind=='futures' and not frame.empty:
                tx=frame.loc[frame.contract.eq('TX') & frame[['net_trade','net_oi']].notna().all(axis=1),'date']
                tx_dates[period]=set(tx)
            if note!='cache':
                print('[Archive]',period,kind,len(frame),note,flush=True)
        # Materialize after each series, even if a later source fails.
        persist_history(cache,archive,now)
    return manifest(archive)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start');p.add_argument('--end')
    p.add_argument('--cache',type=Path,default=f.CACHE)
    p.add_argument('--archive',type=Path,default=ARCHIVE)
    p.add_argument('--promote-only',action='store_true',help='Archive already downloaded monthly CSVs without network requests')
    args=p.parse_args();now=datetime.now(f.TZ);start,end=f.dates_for(now)
    if args.start:start=date.fromisoformat(args.start)
    if args.end:end=date.fromisoformat(args.end)
    if not start<=end<=now.date():p.error('invalid date range')
    if args.promote_only:
        persist_history(args.cache,args.archive,now)
    else:
        refresh_history(start,end,args.cache,args.archive,now)

if __name__=='__main__':main()
