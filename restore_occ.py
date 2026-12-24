"""Restore V22 aggregate OCC report, with validation; never invent dates."""
import argparse
from pathlib import Path
import re
import pandas as pd
import market as m

def restore(path):
    df=pd.read_csv(path,keep_default_na=False)
    if not set(m.OCC_RAW_FIELDS).issubset(df): raise ValueError('Missing V22 fields')
    df=df[m.OCC_RAW_FIELDS].copy()
    df['日期']=pd.to_datetime(df['日期'],format='%Y-%m-%d',errors='raise').dt.strftime('%Y-%m-%d')
    for col in ('put','call'):
        n=pd.to_numeric(df[col],errors='raise')
        if n.isna().any() or (n<0).any() or (n%1!=0).any():raise ValueError('Invalid OI')
        df[col]=n.astype('int64')
    cache=m.occ_cache_dir()
    paths={}
    for (kind,underlying,date),group in df.groupby(['kind','underlying','日期']):
        if not re.fullmatch(r'[A-Za-z0-9. /-]{1,20}',underlying) or '/' in underlying: raise ValueError('Invalid underlying')
        if kind=='snapshot':
            if pd.to_datetime(group.captured_utc,utc=True,errors='coerce').isna().any():raise ValueError('Invalid capture date')
            target=cache/f'snapshot_{underlying}_{date}.csv'
        elif kind=='market' and underlying=='MARKET':
            target=cache/f'market_{date[:7]}.csv'
        else:raise ValueError('Invalid kind')
        paths.setdefault(target,[]).append(group)
    for target,groups in paths.items():
        frames=[*groups]
        if target.exists():frames.append(pd.read_csv(target,keep_default_na=False))
        out=pd.concat(frames,ignore_index=True).sort_values('captured_utc',kind='stable').drop_duplicates(['日期','underlying','root','kind'],keep='last')
        tmp=target.with_suffix('.tmp');out.to_csv(tmp,index=False);tmp.replace(target)
    print(f'Restored {len(paths)} cache files into {cache}')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('csv');restore(p.parse_args().csv)
