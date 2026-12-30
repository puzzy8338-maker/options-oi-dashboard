# -*- coding: utf-8 -*-
"""Twelve TAIFEX futures classes, ported from the supplied Colab project.

Official dated monthly files; the three published legal-person groups are summed
only when all three values exist.  No latest-only endpoint fabricates history.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from email.utils import parsedate_to_datetime
import argparse
import calendar
import io
import json
import os
import re
import time
import numpy as np
import pandas as pd
import requests
import plotly.graph_objects as go

TZ=ZoneInfo('Asia/Taipei')
CATEGORY='十二類期貨三大法人'
PRODUCTS={
 'TX':'臺股期貨（大台）','MTX':'小型臺指期貨（小台）','TMF':'微型臺指期貨（微台）',
 'TE':'電子期貨','TF':'金融期貨','STF':'股票期貨（整類）','ETF':'ETF期貨（整類）',
 'UNF':'美國那斯達克100期貨','SXF':'美國費城半導體期貨','G2F':'富櫃200期貨',
 'M1F':'臺灣中型100期貨','SOF':'半導體30期貨',
 'TX_EQ':'TX＋MTX＋TMF 大台等值合併',
}
ORDER=['TX','MTX','TMF','TX_EQ','TE','TF','STF','ETF','UNF','SXF','G2F','M1F','SOF']
PRICE_COLUMN={'TX':'taiex','MTX':'taiex','TMF':'taiex','TX_EQ':'taiex',
 'TE':'TE_price','TF':'TF_price','STF':'otc','ETF':'taiex','UNF':'NDX_index',
 'SXF':'SOX_index','G2F':'otc','M1F':'taiex','SOF':'SOF_price'}
PRICE_LABEL={'taiex':'加權指數','TE_price':'電子期貨近月結算價','TF_price':'金融期貨近月結算價',
 'SOF_price':'半導體30期貨近月結算價','otc':'櫃買指數','NDX_index':'NASDAQ-100 指數','SOX_index':'費城半導體指數'}
PRICE_COLUMNS=tuple(dict.fromkeys(PRICE_COLUMN.values()))
FUTURES_URL='https://www.taifex.com.tw/cht/3/futContractsDateDown'
FUTURES_PAGE='https://www.taifex.com.tw/cht/3/futContractsDateView'
PRICE_URL='https://www.taifex.com.tw/cht/3/futDataDown'
PRICE_PAGE='https://www.taifex.com.tw/cht/3/futDailyMarketView'
TPEX_URL='https://www.tpex.org.tw/www/zh-tw/indexInfo/inx'
TWSE_URLS=['https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST',
           'https://www.twse.com.tw/indicesReport/MI_5MINS_HIST']
ROLES=('外資','投信','自營商')
FUT_COLS=['date','contract','net_trade','net_oi','institutions']
CACHE=Path(os.environ.get('DATA_DIR','.cache')).resolve()/'taifex_futures_12_v1'
SESSION=requests.Session()
SESSION.headers.update({'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36','Accept-Language':'zh-TW,zh;q=0.9,en;q=0.8'})
_NEXT=0.0
_BLOCKED=0.0

class RateLimited(RuntimeError):
    pass

def retry_after(value):
    try:return max(0,float(value))
    except (TypeError,ValueError):
        try:return max(0,(parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds())
        except (TypeError,ValueError,OverflowError):return None

def taifex_request(method,url,**kwargs):
    global _NEXT,_BLOCKED
    if time.monotonic()<_BLOCKED:raise RateLimited('TAIFEX 本次暫停請求（429）')
    for attempt in range(3):
        time.sleep(max(0,_NEXT-time.monotonic()))
        _NEXT=time.monotonic()+3
        r=SESSION.request(method,url,**kwargs)
        if r.status_code!=429:
            r.raise_for_status();return r
        wait=retry_after(r.headers.get('Retry-After'))
        if wait is None:wait=(15,30,300)[attempt]
        if attempt==2 or wait>120:
            _BLOCKED=time.monotonic()+max(300,wait)
            raise RateLimited('TAIFEX 429；保留快取，稍後排程再試')
        _NEXT=max(_NEXT,time.monotonic()+wait)

def dates_for(now=None,years=3):
    now=now or datetime.now(TZ)
    now=now.astimezone(TZ)
    start=(pd.Timestamp(now.date())-pd.DateOffset(years=years)).date()
    # Use same publication cutoff as the Colab project; 18:30 and 22:30
    # retry the current month, including the later-published ETF class.
    end=now.date() if now.hour>=15 else now.date()-timedelta(days=1)
    return start,end

def months(start,end):
    for period in pd.period_range(pd.Timestamp(start).to_period('M'),pd.Timestamp(end).to_period('M'),freq='M'):
        yield str(period),max(start,period.start_time.date()),min(end,period.end_time.date())

def normdate(v):
    if pd.isna(v):return pd.NaT
    if isinstance(v,(date,datetime,pd.Timestamp)):return pd.Timestamp(v).normalize()
    s=str(v).strip()
    m=re.fullmatch(r'(\d{3,4})[-/.](\d{1,2})[-/.](\d{1,2})',s)
    if m:y,mo,d=map(int,m.groups())
    elif re.fullmatch(r'\d{7,8}',s):y,mo,d=int(s[:-4]),int(s[-4:-2]),int(s[-2:])
    else:return pd.NaT
    if y<1911:y+=1911
    return pd.to_datetime(f'{y:04d}-{mo:02d}-{d:02d}',errors='coerce')

def numbers(series):
    return pd.to_numeric(series.astype(str).str.replace(',','',regex=False).str.replace('−','-',regex=False).str.strip(),errors='coerce')

def product_code(value):
    v=re.sub(r'\s+','',str(value).replace('台','臺'))
    aliases={
      'TX':('臺股期貨','臺指期貨','TX','TXF'),
      'MTX':('小型臺指期貨','小臺指期貨','MTX','MXF'),
      'TMF':('微型臺指期貨','微臺指期貨','TMF'),
      'TE':('電子期貨','TE'),'TF':('金融期貨','TF'),
      'STF':('股票期貨','STF'),'ETF':('ETF期貨','ETF股票期貨','ETF'),
      'UNF':('美國那斯達克100期貨','美國那斯達克100股價指數期貨','美國納斯達克100期貨','UNF'),
      'SXF':('美國費城半導體期貨','美國費城半導體股價指數期貨','SXF'),
      'G2F':('富櫃200期貨','櫃買富櫃200指數期貨','G2F'),
      'M1F':('臺灣中型100期貨','臺灣中型100指數期貨','M1F'),
      'SOF':('半導體30期貨','臺灣半導體30期貨','臺灣半導體30指數期貨','臺灣全市場半導體精選30指數期貨','SOF')}
    return next((k for k,vs in aliases.items() if v in vs),None)

def role_code(v):
    return next((r for r in ROLES if r in str(v)),None)

def decoded_frame(payload,header_terms):
    for enc in ['utf-8-sig','cp950','big5']:
        try:s=payload.decode(enc)
        except UnicodeDecodeError:continue
        lines=s.splitlines()
        start=next((i for i,x in enumerate(lines) if all(term in x for term in header_terms)),None)
        if start is None:continue
        df=pd.read_csv(io.StringIO('\n'.join(lines[start:])),dtype=str,index_col=False,on_bad_lines='skip',engine='python')
        df.columns=[re.sub(r'\s+','',str(c).replace('\ufeff','')) for c in df]
        return df
    raise ValueError('官方回應非預期 CSV（HTML 或欄位異常）')

def column(frame,*names):
    return next((c for term in names for c in frame if term in c),None)

def parse_futures(payload):
    df=decoded_frame(payload,['商品名稱','日期'])
    dc,pc,rc=column(df,'日期'),column(df,'商品名稱'),column(df,'身份別','身分別')
    tc,oc=column(df,'多空交易口數淨額','多空交易淨額'),column(df,'多空未平倉口數淨額','多空未沖銷口數淨額')
    if not all((dc,pc,rc,tc,oc)):raise ValueError('法人 CSV 缺必要「口數」欄位')
    r=pd.DataFrame({'date':df[dc].map(normdate),'contract':df[pc].map(product_code),'role':df[rc].map(role_code),
                    'net_trade':numbers(df[tc]),'net_oi':numbers(df[oc])}).dropna(subset=['date','contract','role'])
    if r.empty:raise ValueError('沒有指定期貨法人資料')
    # Identical duplicates are harmless. Conflicting duplicates are not summed.
    ix=['date','contract','role']
    r=r.drop_duplicates()
    conflict=r.duplicated(ix,keep=False)
    r.loc[conflict,['net_trade','net_oi']]=np.nan
    r=r.drop_duplicates(ix)
    out=r.groupby(['date','contract'],as_index=False).agg(institutions=('role','nunique'),
        net_trade=('net_trade',lambda v:v.sum(min_count=3)),net_oi=('net_oi',lambda v:v.sum(min_count=3)))
    return out[FUT_COLS]

def parse_price(payload,contract):
    df=decoded_frame(payload,['到期月份','結算價'])
    dc,pc,mc,sc=column(df,'日期'),column(df,'契約代號','契約'),column(df,'到期月份'),column(df,'交易時段')
    close,settle=column(df,'最後成交價','收盤價'),column(df,'結算價')
    if not all((dc,pc,mc,sc,settle)):raise ValueError('期貨行情缺必要欄位')
    r=pd.DataFrame({'date':df[dc].map(normdate),'contract':df[pc].str.strip().str.upper(),
      'expiry':df[mc].str.strip(),'session':df[sc].str.strip(),'price':numbers(df[settle])})
    if close:r['price']=r.price.fillna(numbers(df[close]))
    r=r.loc[(r.contract==contract)&r.session.isin(['一般','0','日盤','Regular'])&r.expiry.str.fullmatch(r'\d{6}',na=False)]
    r=r.dropna(subset=['date','price']);r=r.loc[r.price>0]
    if r.empty:return empty(contract)
    r['date']=pd.to_datetime(r.date)
    r=r.loc[r.expiry>=r.date.dt.strftime('%Y%m')]
    return r.sort_values(['date','expiry']).drop_duplicates('date')[['date','price']].rename(columns={'price':contract+'_price'})

def from_tpex(payload):
    tables=payload.get('tables',[]) if isinstance(payload,dict) else []
    if not tables and isinstance(payload,dict) and payload.get('data'):tables=[payload]
    for t in tables:
        fields=t.get('fields',[]);data=t.get('data',[])
        if not data:continue
        df=pd.DataFrame(data) if isinstance(data[0],dict) else pd.DataFrame(data,columns=fields)
        df.columns=[re.sub(r'\s+','',str(c)) for c in df]
        dc=next((c for c in df if c in ('資料日期','日期','交易日期')),None)
        cc=next((c for c in df if c in ('收市','收市指數','收盤指數','櫃買指數','收盤')),None)
        if dc and cc:
            return pd.DataFrame({'date':df[dc].map(normdate),'otc':numbers(df[cc])}).dropna().drop_duplicates('date')
    raise ValueError('櫃買指數缺日期/收市欄位')

def from_twse(payload):
    df=pd.DataFrame(payload.get('data',[]),columns=payload.get('fields',[]))
    dc=column(df,'日期');cc=column(df,'收盤指數','發行量加權股價指數')
    if not dc or not cc:raise ValueError('證交所加權指數缺欄位')
    return pd.DataFrame({'date':df[dc].map(normdate),'taiex':numbers(df[cc])}).dropna().drop_duplicates('date')

def taifex_month(kind,a,b):
    params=dict(queryStartDate=a.strftime('%Y/%m/%d'),queryEndDate=b.strftime('%Y/%m/%d'))
    url,referer=FUTURES_URL,FUTURES_PAGE
    if kind=='futures':params['commodityId']='';parse=parse_futures
    else:
        url,referer=PRICE_URL,PRICE_PAGE
        params.update(down_type='1',commodity_id=kind)
        parse=lambda raw:parse_price(raw,kind)
    errors=[]
    for method in ('GET','POST'):
        try:
            response=taifex_request(method,url,headers={'Referer':referer,'Accept':'text/csv,*/*'},timeout=(8,35),
                    **({'params':params} if method=='GET' else {'data':params}))
            frame=parse(response.content)
            frame=frame[frame.date.between(pd.Timestamp(a),pd.Timestamp(b))]
            if frame.empty:raise ValueError('查詢日期沒有有效資料')
            return frame
        except RateLimited:raise
        except (requests.RequestException,ValueError,KeyError) as e:errors.append(f'{method}: {str(e)[:180]}')
    raise RuntimeError('；'.join(errors))

def index_month(kind,a,b):
    if kind=='otc':
        r=SESSION.get(TPEX_URL,params={'date':a.replace(day=1).strftime('%Y/%m/%d'),'response':'json'},timeout=(8,30))
        r.raise_for_status();return from_tpex(r.json())
    errors=[]
    for url in TWSE_URLS:
        try:
            r=SESSION.get(url,params={'date':a.replace(day=1).strftime('%Y%m%d'),'response':'json'},timeout=(8,30))
            r.raise_for_status();return from_twse(r.json())
        except (requests.RequestException,ValueError,KeyError) as e:errors.append(str(e)[:120])
    raise RuntimeError('；'.join(errors))

def empty(kind):
    return pd.DataFrame(columns=FUT_COLS if kind=='futures' else ['date',kind+'_price' if kind in ('TE','TF','SOF') else kind])

def atomic_csv(df,path):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp')
    df.to_csv(tmp,index=False,date_format='%Y-%m-%d');tmp.replace(path)

def cached_month(kind,period,a,b,now,cache,fetch,refresh=False,expected=None):
    """Use stable month keys. Re-fetch incomplete latest months; never erase valid cached fields."""
    path=cache/f'{kind}_{period}.csv';state=path.with_suffix('.json');old=empty(kind)
    try:
        old=pd.read_csv(path,parse_dates=['date'])
        if not set(empty(kind)).issubset(old):raise ValueError('cache schema')
        old=old[old.date.dt.to_period('M')==pd.Period(period)]
    except (OSError,ValueError,KeyError,TypeError):old=empty(kind)
    try:prior=json.loads(state.read_text())
    except (OSError,ValueError):prior={}
    current=pd.Period(period)==pd.Timestamp(now.date()).to_period('M')
    covered=prior.get('through','')>=str(b) and prior.get('from','9999')<=str(a)
    age=(now.timestamp()-prior.get('last_attempt',0))
    # Reuse completed closed months only if any newly available trading calendar agrees.
    expected_ok=True
    if expected is not None and not old.empty:
        dates=old.loc[old.contract.eq('TX') & old[['net_oi','net_trade']].notna().all(axis=1),'date'] if kind=='futures' else old.date
        expected_ok=set(expected).issubset(set(dates))
    if not refresh and not current and not old.empty and covered and expected_ok and prior.get('complete',False) and prior.get('finalized',False):
        return old,'cache'
    if not refresh and ((current and age<1800) or (not current and age<20*3600 and prior.get('status') in ('failed','partial'))):
        return old,'cache / retry deferred' if not old.empty else 'retry deferred'
    try:
        new=fetch(kind,a,b)
        new=new[new.date.between(pd.Timestamp(a),pd.Timestamp(b))]
        if new.empty:raise ValueError('日期區間無資料')
        keys=['date','contract'] if kind=='futures' else ['date']
        # Prefer newly verified non-null metrics; preserve earlier complete data
        # for the same day if a provider returns partial publication.
        merged=(new.set_index(keys).combine_first(old.set_index(keys)) if not old.empty else new.set_index(keys)).reset_index()
        if kind=='futures':
            # Retained verified three-group totals require an consistent count.
            merged.loc[merged[['net_oi','net_trade']].notna().any(axis=1),'institutions']=3
        merged=merged.sort_values(keys)
        atomic_csv(merged,path)
        # Explicit coverage marker: a closed month can be reused after its full
        # requested range was queried, but a partial publication is retryable.
        complete=True
        if kind=='futures':
            cols=['net_oi','net_trade']
            observed=merged['date'].nunique()
            complete=bool(observed and merged[cols].notna().all(axis=1).sum()>=observed*8)
            if expected is not None:
                valid=merged.loc[merged.contract.eq('TX') & merged[cols].notna().all(axis=1),'date']
                complete=complete and set(expected).issubset(set(valid))
        elif expected is not None and kind!='taiex':
            complete=set(expected).issubset(set(merged.date))
        status='ok' if complete else 'partial'
        note='official'
    except Exception as e:
        merged=old;status='failed';complete=False;note=('cache retained: ' if not old.empty else 'failed: ')+str(e)[:160]
    cache.mkdir(parents=True,exist_ok=True)
    state.write_text(json.dumps({'from':str(a),'through':str(b),'last_attempt':now.timestamp(),'status':status,'complete':complete,'finalized':not current and b==pd.Period(period).end_time.date()}),encoding='utf-8')
    return merged,note

def yahoo_index(ticker,col,a,b,now,cache):
    path=cache/(col+'.csv')
    old=pd.DataFrame(columns=['date',col])
    try:old=pd.read_csv(path,parse_dates=['date']).dropna(subset=['date',col])
    except (OSError,ValueError,KeyError):pass
    ny=now.astimezone(ZoneInfo('America/New_York'))
    cutoff=min(b,ny.date() if ny.hour>=16 else ny.date()-timedelta(days=1))
    if not old.empty and now.timestamp()-path.stat().st_mtime<4*3600:
        return old[old.date.between(pd.Timestamp(a),pd.Timestamp(cutoff))],'cache'
    try:
        qstart=a
        if not old.empty and old.date.min()<=pd.Timestamp(a)+pd.Timedelta(days=7):
            qstart=max(a,old.date.max().date()-timedelta(days=7))
        start=int(datetime.combine(qstart,datetime.min.time(),tzinfo=ZoneInfo('America/New_York')).timestamp())
        end=int(datetime.combine(cutoff+timedelta(days=1),datetime.min.time(),tzinfo=ZoneInfo('America/New_York')).timestamp())
        errors=[];new=None
        for host in ('query1.finance.yahoo.com','query2.finance.yahoo.com'):
            try:
                r=SESSION.get(f'https://{host}/v8/finance/chart/{ticker}',params={'period1':start,'period2':end,'interval':'1d'},timeout=(8,30));r.raise_for_status()
                res=r.json()['chart']['result'][0]
                ds=pd.to_datetime(res['timestamp'],unit='s',utc=True).tz_convert('America/New_York').tz_localize(None).normalize()
                new=pd.DataFrame({'date':ds,col:pd.to_numeric(res['indicators']['quote'][0]['close'],errors='coerce')}).dropna()
                if new.empty:raise ValueError('empty chart')
                break
            except (requests.RequestException,ValueError,KeyError,IndexError,TypeError) as e:errors.append(str(e)[:120]);new=None
        if new is None:
            import yfinance as yf
            x=yf.Ticker(ticker).history(start=str(qstart),end=str(cutoff+timedelta(days=1)),auto_adjust=False)
            if x.empty or 'Close' not in x:raise ValueError('Yahoo empty')
            new=pd.DataFrame({'date':pd.DatetimeIndex(x.index).tz_localize(None).normalize(),col:x['Close'].to_numpy()}).dropna()
        new=new.loc[(new[col]>0)&new.date.between(pd.Timestamp(a),pd.Timestamp(cutoff))]
        if new.empty:raise ValueError('Yahoo 無有效完整交易日')
        merged=pd.concat([old,new],ignore_index=True).drop_duplicates('date',keep='last').sort_values('date')
        merged=merged[merged.date.between(pd.Timestamp(a),pd.Timestamp(cutoff))]
        atomic_csv(merged,path);return merged,'Yahoo Finance'
    except Exception as e:return old[old.date.between(pd.Timestamp(a),pd.Timestamp(cutoff))],('cache retained: ' if not old.empty else 'failed: ')+str(e)[:160]

def wide_data(fut,price_frames,start,end):
    # Include benchmark dates so missing institutional dates remain visible gaps.
    fs=[f for f in price_frames if not f.empty]
    dates=set(pd.to_datetime(fut['date']))
    for p in fs:dates.update(pd.to_datetime(p['date']))
    dates=sorted(d for d in dates if pd.Timestamp(start)<=d<=pd.Timestamp(end))
    wide=pd.DataFrame({'date':pd.to_datetime(dates)})
    for p in fs:
        p=p.copy();p['date']=pd.to_datetime(p.date)
        for col in p.columns:
            if col=='date':continue
            vals=p[['date',col]].dropna(subset=[col]).drop_duplicates('date',keep='last').set_index('date')[col].reindex(wide.date).to_numpy()
            if col in wide:wide[col]=wide[col].combine_first(pd.Series(vals,index=wide.index))
            else:wide[col]=vals
    for col in PRICE_COLUMNS:
        if col not in wide:wide[col]=np.nan
    for code in PRODUCTS:
        if code=='TX_EQ':continue
        sel=fut[fut['contract'].eq(code)].copy()
        sel['date']=pd.to_datetime(sel.date)
        sel=sel.drop_duplicates('date',keep='last').set_index('date')
        for src,suffix in [('net_oi','oi'),('net_trade','trade')]:
            wide[code+'_'+suffix]=pd.to_numeric(sel[src],errors='coerce').reindex(wide.date).to_numpy()
    for suffix in ('oi','trade'):
        wide['TX_EQ_'+suffix]=wide['TX_'+suffix]+wide['MTX_'+suffix]/4+wide['TMF_'+suffix]/20
    return wide

def collect(start,end,taiex=None,cache=CACHE,now=None):
    now=now or datetime.now(TZ)
    cache=Path(cache);fs=[];ps=[];logs=[]
    # Git is the durable source; Actions cache is only a working copy.
    from futures_archive import restore_history
    restore_history(cache)
    # Newest month first, so rate limiting cannot starve today's refresh.
    spans=list(months(start.replace(day=1),end))
    if taiex is not None and len(taiex):
        shared=taiex.rename(columns={'日期':'date','加權指數':'taiex'})[['date','taiex']].dropna()
        ps.append(shared)
    else:shared=pd.DataFrame(columns=['date','taiex'])
    # Retrieve the essential OI/trade history first; price benchmarks cannot
    # consume the rate budget before historical institutional data.
    items={period:{'month':period,'range_start':str(a),'range_end':str(b)} for period,a,b in spans}
    shared_dates=pd.to_datetime(shared.date)
    for kind in ['futures','TE','TF','SOF','otc','taiex']:
        for period,a,b in reversed(spans):
            item=items[period]
            expected=set(shared_dates[shared_dates.between(pd.Timestamp(a),pd.Timestamp(b))])
            # Shared TWSE series is already downloaded by the old TW dashboard.
            if kind=='taiex' and expected:
                item[kind]='shared TWSE';continue
            fetch=taifex_month if kind in ('futures','TE','TF','SOF') else index_month
            data,note=cached_month(kind,period,a,b,now,cache,fetch,expected=expected or None)
            item[kind]=f'{len(data)} rows | {note}'
            if not data.empty:(fs if kind=='futures' else ps).append(data)
            if kind=='futures' or 'cache' not in note:
                print('[Futures]',period,kind,item[kind],flush=True)
    logs.extend(items[p] for p,_,_ in reversed(spans))
    for ticker,col in [('^NDX','NDX_index'),('^SOX','SOX_index')]:
        frame,note=yahoo_index(ticker,col,start,end,now,cache)
        ps.append(frame);logs.append({'month':'US index','source':ticker,'status':note,'rows':len(frame)})
    fut=pd.concat(fs,ignore_index=True).drop_duplicates(['date','contract'],keep='last') if fs else empty('futures')
    # Original Colab guard: a zero TX latest net OI triggers only one recheck.
    tx=fut.loc[fut.contract.eq('TX')&fut.net_oi.notna()].sort_values('date')
    if not tx.empty and tx.iloc[-1].net_oi==0:
        last=tx.iloc[-1].date;period=str(pd.Timestamp(last).to_period('M'))
        span=next((x for x in spans if x[0]==period),None)
        if span:
            corrected,note=cached_month('futures',*span,now,cache,taifex_month,refresh=True)
            if not corrected.empty:fut=pd.concat([fut,corrected],ignore_index=True).drop_duplicates(['date','contract'],keep='last')
            logs.append({'month':period,'source':'TX zero recheck','status':note})
    if now.hour<18:
        # ETF group is published later than the other classes.
        fut=fut.loc[~(fut.contract.eq('ETF') & pd.to_datetime(fut.date).eq(pd.Timestamp(now.date())))]
    return wide_data(fut,ps,start,end),logs

def empty_wide(start,end):
    return wide_data(empty('futures'),[],start,end)

def contract_frame(wide,code):
    return wide[['date',PRICE_COLUMN[code],code+'_oi',code+'_trade']].rename(columns={'date':'日期',
      PRICE_COLUMN[code]:PRICE_LABEL[PRICE_COLUMN[code]],code+'_oi':'淨未平倉',code+'_trade':'當日買賣超'})

def unit(code):return '大台等值口' if code=='TX_EQ' else '口'

def last_value(df,col,code):
    r=df.loc[df[col].notna(),['日期',col]]
    if r.empty:return '無',''
    v=r.iloc[-1]
    return f'{v[col]:+,.2f} {unit(code)}' if code=='TX_EQ' else f'{v[col]:+,.0f} 口',pd.Timestamp(v['日期']).strftime('%Y-%m-%d')

def meta(code,df):
    oi,oi_day=last_value(df,'淨未平倉',code);trade,trade_day=last_value(df,'當日買賣超',code)
    col=PRICE_LABEL[PRICE_COLUMN[code]]
    prices=df.loc[df[col].notna(),'日期']
    notes='外資＋投信＋自營商（三類合計）；多方口數減空方口數。缺任一法人不計該項合計。'
    if code=='TX_EQ':notes+=' TX＋MTX÷4＋TMF÷20；三者同日均有值才計算。'
    if code in ('STF','ETF'):notes+=' 股票／ETF 期貨為整類，非個別證券法人部位。'
    if code in ('ETF','G2F','M1F','STF'):notes+=' 價格線是參考指數，不等同正式期貨標的。'
    if code in ('UNF','SXF'):notes+=' 台灣期貨法人與美股現貨指數；日期對照非同步收盤。'
    if code in ('TE','TF','SOF'):notes+=' 近月一般交易時段結算價（缺結算價時用收盤價），非現貨指數。'
    return dict(n=int(df['淨未平倉'].notna().sum()),last_date=oi_day,ratio=oi,trade=trade,trade_date=trade_day,
      futures_trade_n=int(df['當日買賣超'].notna().sum()),price_n=int(len(prices)),price_date=pd.Timestamp(prices.max()).strftime('%Y-%m-%d') if len(prices) else '',
      source='TAIFEX；'+('Yahoo Finance' if code in ('UNF','SXF') else 'TPEx' if PRICE_COLUMN[code]=='otc' else 'TWSE' if PRICE_COLUMN[code]=='taiex' else 'TAIFEX 期貨行情'),
      notes=notes,symbols=[code]+(['TX','MTX','TMF'] if code=='TX_EQ' else []))

def figure(code,df,start,end):
    label=PRICE_LABEL[PRICE_COLUMN[code]];u=unit(code);dates=pd.to_datetime(df['日期']).dt.strftime('%Y-%m-%d').tolist()
    def values(x):return [None if pd.isna(v) else float(v) for v in x]
    tr=df['當日買賣超'];oi=df['淨未平倉']
    fmt=',.2f' if code=='TX_EQ' else ',.0f'
    fig=go.Figure()
    for name,series,color in [('當日買超',tr.where(tr>=0),'#d95d66'),('當日賣超',tr.where(tr<0),'#2e9475')]:
        fig.add_bar(x=dates,y=values(series),name=name,yaxis='y3',marker=dict(color=color,opacity=.65),
          hovertemplate='%{y:'+fmt+'} '+u+'<extra>'+name+'</extra>')
    fig.add_scatter(x=dates,y=values(df[label]),mode='lines',name=label,yaxis='y',connectgaps=False,
      line=dict(color='#2467a3',width=2),hovertemplate='%{y:,.2f} 點<extra>'+label+'</extra>')
    fig.add_scatter(x=dates,y=values(oi),mode='lines',name='三大法人淨未平倉',yaxis='y2',connectgaps=False,
      line=dict(color='#8658a7',width=2.2),hovertemplate='%{y:'+fmt+'} '+u+'<extra>淨未平倉</extra>')
    valid=oi.dropna()
    lo=min(0,float(valid.min())) if len(valid) else -1;hi=max(0,float(valid.max())) if len(valid) else 1
    pad=max((hi-lo)*.07,.1)
    fig.add_shape(type='line',xref='paper',x0=0,x1=.76,yref='y2',y0=0,y1=0,line=dict(color='#c5222d',width=2))
    fig.add_shape(type='line',xref='paper',x0=0,x1=.76,yref='y3',y0=0,y1=0,line=dict(color='#9fafc0',width=1,dash='dot'))
    fig.update_layout(template='plotly_white',height=655,autosize=True,hovermode='x unified',barmode='overlay',showlegend=True,
      margin=dict(l=68,r=88,t=95,b=65),font=dict(family='Microsoft JhengHei, Noto Sans TC, Arial',size=12),
      legend=dict(orientation='h',x=0,y=1.12),xaxis=dict(type='date',domain=[0,.76],range=[str(start),str(end)],
      rangeslider=dict(visible=True,thickness=.1),rangeselector=dict(buttons=[dict(count=1,label='1個月',step='month',stepmode='backward'),
      dict(count=3,label='3個月',step='month',stepmode='backward'),dict(count=1,label='1年',step='year',stepmode='backward'),dict(count=3,label='3年',step='year',stepmode='backward'),dict(step='all',label='全部')])),
      yaxis=dict(title=dict(text=label+'（點）',font=dict(color='#2467a3')),tickfont=dict(color='#2467a3'),zeroline=False),
      yaxis2=dict(title=dict(text='淨未平倉（'+u+'）',font=dict(color='#8658a7')),tickfont=dict(color='#8658a7'),overlaying='y',anchor='free',side='right',position=.77,range=[lo-pad,hi+pad],showgrid=False,zeroline=False,tickformat=fmt),
      yaxis3=dict(title=dict(text='當日買賣超（'+u+'）',font=dict(color='#b15c61')),tickfont=dict(color='#b15c61'),overlaying='y',anchor='free',side='right',position=.99,showgrid=False,zeroline=False,tickformat=fmt))
    return fig

def export_reports(wide,logs,report,exported):
    # Match the existing dashboard downloadable ZIP rather than introducing
    # Colab widgets or PDF-rendering dependencies.
    book=report/'十二類期貨三大法人_近三年.xlsx'
    with pd.ExcelWriter(book,engine='xlsxwriter',datetime_format='yyyy-mm-dd') as writer:
        wide.to_excel(writer,sheet_name='每日明細',index=False)
        for code in ORDER:contract_frame(wide,code).to_excel(writer,sheet_name=code,index=False)
        pd.DataFrame(logs).to_excel(writer,sheet_name='下載紀錄',index=False)
        for title,ws in writer.sheets.items():
            ws.freeze_panes(1,1);ws.set_column(0,0,15);ws.set_column(1,40,19)
    exported.append(book)
    p=report/'十二類期貨三大法人_下載紀錄.csv'
    pd.DataFrame(logs).to_csv(p,index=False,encoding='utf-8-sig');exported.append(p)
    for code in ORDER:
        p=report/('futures_'+code.lower()+'.csv');contract_frame(wide,code).to_csv(p,index=False,encoding='utf-8-sig',date_format='%Y-%m-%d');exported.append(p)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--start');p.add_argument('--end');p.add_argument('--cache',default=str(CACHE));p.add_argument('--out',default='futures_daily.csv')
    args=p.parse_args();start,end=dates_for()
    if args.start:start=date.fromisoformat(args.start)
    if args.end:end=date.fromisoformat(args.end)
    wide,logs=collect(start,end,cache=Path(args.cache));wide.to_csv(args.out,index=False)
    Path(args.out+'.logs.json').write_text(json.dumps(logs,ensure_ascii=False,indent=2),encoding='utf-8')
