"""Build a static Pages dashboard (no notebook, credentials or browser-side API)."""
import argparse
import json
import re
import shutil
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
from plotly.utils import PlotlyJSONEncoder
from plotly.offline import get_plotlyjs
import market as m
import futures as f

ROOT = Path(__file__).resolve().parent

def add_symbols(symbols):
    existing = {r for cfg in m.US_META.values() for r in cfg['roots']}
    for token in re.split(r'[\s,，]+', symbols.upper().strip()):
        if not token:
            continue
        root = m.WIDGET_SYMBOL_ALIASES.get(token, token)
        if not re.fullmatch(r'[A-Z][A-Z0-9]{0,9}', root):
            raise ValueError(f'不支援代碼格式: {token}')
        if root in existing:
            continue
        cfg = dict(roots=(root,), key='occ_'+root.lower(), price=token+' 價格',
                   ticker='BRK-B' if root=='BRKB' else root, provider='OCC',
                   kind='snapshot', hybrid=True, note='自選標的；Half 歷史與 OCC 快照獨立。')
        m.US_META[token] = cfg
        m.OCC_META[token] = cfg
        existing.add(root)

def dump(path, obj):
    path.write_text(json.dumps(obj, cls=PlotlyJSONEncoder, ensure_ascii=False), encoding='utf-8')

def row(name, key, category, fig, df, meta, dest):
    csv_path = dest / 'data' / (key+'.csv')
    df.to_csv(csv_path, encoding='utf-8-sig', index=False, date_format='%Y-%m-%d')
    if category==f.CATEGORY:
        # Keep the third axis, rangeslider and independent zero reference lines.
        spec=fig.to_plotly_json()
    else:
        spec = m.plot_payload(fig)
        layout = spec['layout']
        layout.update(showlegend=True, height=510, legend=dict(orientation='h', y=1.12), margin=dict(l=72,r=75,t=80,b=58))
        layout['xaxis'].update(rangeselector={'buttons':[dict(count=3,label='3個月',step='month',stepmode='backward'),dict(count=1,label='1年',step='year',stepmode='backward'),dict(count=3,label='3年',step='year',stepmode='backward'),dict(step='all',label='全部')]})
        for tr in spec['data']:
            tr['showlegend']=True
    dump(dest/'data'/(key+'.json'),spec)
    return dict(name=name,key=key,category=category,**meta)

def tw_meta(name, df):
    col = m.US_RATIO_COL if name==m.PC_NAME else next(c for c in df if '－' in c)
    d = df[df[col].notna()]
    return dict(n=len(d),last_date=d['日期'].max().strftime('%Y-%m-%d') if len(d) else '',
                ratio=(f'{d.iloc[-1][col]:.2f}%' if name==m.PC_NAME else f'{d.iloc[-1][col]:,.2f} 億元') if len(d) else '無',
                source='TAIFEX／TWSE', notes='P/C 為未平倉口數比率' if name==m.PC_NAME else '未平倉契約金額：賣方減買方（億元）')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--us-only',action='store_true')
    p.add_argument('--extra-symbols',default='')
    p.add_argument('--out',default='_site')
    p.add_argument('--demo',action='store_true',help='Use empty data; no upstream queries')
    args=p.parse_args()
    cfg=json.loads((ROOT/'config.json').read_text())
    add_symbols(','.join(cfg['extra_symbols'])+','+args.extra_symbols)
    us_only=args.us_only or cfg['us_only']
    dest=Path(args.out).resolve()
    if dest.exists():
        if not (dest/'index.html').exists() or not (dest/'manifest.json').exists():
            raise ValueError('輸出目錄已存在且不是既有 dashboard，請換目錄')
        shutil.rmtree(dest)
    shutil.copytree(ROOT/'web',dest)
    (dest/'data').mkdir()
    library=get_plotlyjs()
    (dest/'plotly.min.js').write_text(library,encoding='utf-8')
    reports=dest/'reports'
    reports.mkdir()
    exported=[]
    lib=reports/'plotly.min.js'
    lib.write_text(library,encoding='utf-8')
    exported.append(lib)
    entries=[]
    shared_taiex=None
    if not us_only:
        if args.demo:
            opt=m.empty_txo()
            opt['日期']=pd.to_datetime(opt['日期'])
            ind=pd.DataFrame({'日期':pd.Series(dtype='datetime64[ns]'),'加權指數':pd.Series(dtype=float)})
            figs, dfs={},{}
            for kind in ('Put','Call'):
                group,_=m.prepare_data(opt,ind,kind)
                for who, df in group.items():
                    key=f'{who}｜{kind}'
                    dfs[key]=df; figs[key]=m.build_figure(who,df,kind)
            pc=ind.assign(**{m.US_RATIO_COL:pd.Series(dtype=float)})
            dfs[m.PC_NAME]=pc; figs[m.PC_NAME]=m.build_pc_figure(pc)
        else:
            figs,dfs=m.build_tw_report(reports,exported)
        shared_taiex=dfs[m.PC_NAME][['日期','加權指數']].copy()
        for idx,(name,fig) in enumerate(figs.items()):
            entries.append(row(name,'tw_'+str(idx),'台股',fig,dfs[name],tw_meta(name,dfs[name]),dest))
    if args.demo:
        figs,dfs,metas={},{},{}
        for name,c in m.US_META.items():
            df=pd.DataFrame(columns=['日期','Put未平倉量','Call未平倉量','總未平倉量',m.US_RATIO_COL,'指數收盤','來源'])
            df['日期']=pd.to_datetime(df['日期'])
            dfs[name]=df; metas[name]=m.us_metadata(name,c,df); figs[name]=m.half_fig(name,c,df)
    else:
        figs,dfs,metas=m.build_us_report(reports,exported)
    for name,fig in figs.items():
        c=m.US_META[name]; meta=metas[name].copy()
        meta.update(symbols=list(c['roots']))
        if c.get('hybrid'):
            sources=dfs[name].get('來源',pd.Series(dtype=str)).dropna().unique()
            if len(sources): meta['source']='；'.join(map(str,sources))+'；OCC 快照獨立'
        entries.append(row(name,c['key'],'OCC 市場' if c.get('kind')=='market' else '美股',fig,dfs[name],meta,dest))
    # Keep the existing Options data quality gate; valid futures alone must
    # not cause an empty options dashboard to replace the previous deployment.
    active_options=sum(bool(e['n'] or e.get('occ_n') or e.get('vix_n')) for e in entries)
    if not args.demo and not active_options:
        raise RuntimeError('全部選擇權來源無有效 OI；停止部署，保留先前 Pages')
    if not us_only:
        start,end=f.dates_for()
        if args.demo:
            wide=f.empty_wide(start,end);logs=[]
        else:
            try:
                wide,logs=f.collect(start,end,taiex=shared_taiex)
            except Exception as exc:
                # Do not replace an existing functioning futures section with
                # empty figures after an unexpected programming/schema error.
                raise RuntimeError('十二類期貨建置異常；保留先前 Pages') from exc
            f.export_reports(wide,logs,reports,exported)
        for code in f.ORDER:
            frame=f.contract_frame(wide,code)
            entries.append(row(code+'｜'+f.PRODUCTS[code],'futures_'+code.lower(),
                f.CATEGORY,f.figure(code,frame,start,end),frame,f.meta(code,frame),dest))
    active=sum(bool(e['n'] or e.get('occ_n') or e.get('vix_n')) for e in entries)
    if not args.demo:
        m.regenerate_zip(exported,dest/'report.zip')
    # Reports only need to live inside ZIP, not duplicate all files on Pages.
    shutil.rmtree(reports)
    dump(dest/'manifest.json',dict(version='V22 Pages + Futures',generated=datetime.now(timezone.utc).isoformat(),
         start=str(m.START.date()),end=str(m.TODAY.date()),demo=args.demo,entries=entries,
         active=active,report=None if args.demo else 'report.zip'))
    print(f'Pages: {len(entries)} charts, {active} with OI data -> {dest}')

if __name__=='__main__':
    main()
