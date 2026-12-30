import unittest
import pandas as pd
import market as m
import build

class MarketTests(unittest.TestCase):
    def test_counts_and_extra(self):
        self.assertEqual(len(m.US_META),78)
        self.assertEqual(sum(bool(c.get('hybrid')) for c in m.US_META.values()),70)
        self.assertEqual(len({c['key'] for c in m.US_META.values()}),78)
        try:
            build.add_symbols('AAPL,APPL,BRK.B,TEST123')
            self.assertEqual(len(m.US_META),79)
        finally:
            m.US_META.pop('TEST123',None);m.OCC_META.pop('TEST123',None)
        with self.assertRaises(ValueError):build.add_symbols('../../bad')

    def test_requested_sector_and_cybersecurity_etfs(self):
        targets = ('XLV', 'XLK', 'XLU', 'CIBR', 'HACK', 'BUG', 'XLC', 'XLB')
        for root in targets:
            with self.subTest(root=root):
                matches = [(name, cfg) for name, cfg in m.US_META.items() if cfg['roots'] == (root,)]
                self.assertEqual(len(matches), 1)
                name, cfg = matches[0]
                self.assertTrue(cfg['hybrid'])
                self.assertEqual(cfg['ticker'], root)
                self.assertIs(m.OCC_META[name], cfg)
                if root in ('XLC', 'XLB'):
                    self.assertEqual(cfg['key'], 'occ_'+root.lower())
                    self.assertEqual(cfg['provider'], 'OCC')
                    self.assertEqual(cfg['kind'], 'snapshot')
                if root == 'XLK':
                    self.assertEqual(cfg['key'], 'technology')
        before = len(m.US_META)
        build.add_symbols(','.join(targets))
        self.assertEqual(len(m.US_META), before)

    def test_half_oi(self):
        d=m.TODAY.strftime('%Y%m%d')
        df=m.half_parse_csv(f'date,close,oi_calls,oi_puts,total_open_interest\n{d},20,100,150,250\n','TEST')
        self.assertEqual(df[m.US_RATIO_COL].iloc[0],150)
        with self.assertRaises(ValueError):m.half_parse_csv('<html>error','TEST')

    def test_occ_and_hybrid(self):
        # Synthetic test data, never included in production report.
        day=m.TODAY-pd.Timedelta(days=1)
        date=day.strftime('%Y%m%d')
        h=m.half_parse_csv(f'date,close,oi_calls,oi_puts,total_open_interest\n{date},20,100,100,200\n','TSM')
        raw=pd.DataFrame([
            [str(m.TODAY.date()),'TSM','TSM',300,100,'2026-12-24T01:00:00+00:00','snapshot'],
            [str(day.date()),'MARKET','TOTAL',100,100,'','market']
        ],columns=m.OCC_RAW_FIELDS)
        name='TSM（台積電 ADR）'; conf=m.US_META[name]
        df=m.hybrid_make_series(name,conf,{'TSM':h},raw)
        self.assertEqual(df[m.US_RATIO_COL].iloc[0],100)
        self.assertEqual(df['OCC P/C(%)'].iloc[0],300)
        self.assertEqual(m.us_metadata(name,conf,df)['occ_n'],1)
        self.assertGreaterEqual(len(m.half_fig(name,conf,df).data),3)
    def test_tw_net(self):
        df=pd.DataFrame([[m.TODAY,'Put','外資',2,5]],columns=m.TXO_COLS)
        index=pd.DataFrame({'日期':[m.TODAY],'加權指數':[22000]})
        result,_=m.prepare_data(df,index,'Put')
        self.assertEqual(result['外資']['外資SP－BP(億元)'].iloc[0],3)
        self.assertTrue(pd.isna(result['投信']['投信SP－BP(億元)'].iloc[0]))

if __name__=='__main__': unittest.main()
