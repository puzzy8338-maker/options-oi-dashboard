import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
import numpy as np
import pandas as pd
import futures as f


class FuturesTests(unittest.TestCase):
    def payload(self, rows):
        return ('日期,商品名稱,身份別,多空交易口數淨額,多空未平倉口數淨額\n' +
                '\n'.join(','.join(map(str,r)) for r in rows)).encode('cp950')

    def test_official_rows_cp950_sum_and_missing(self):
        rows = [
            ('2026/12/28','臺股期貨','外資及陸資',-320,-1200),
            ('2026/12/28','臺股期貨','投信',100,500),
            ('2026/12/28','臺股期貨','自營商',30,200),
            ('2026/12/28','小型臺指期貨','自營商',60,200),
            ('2026/12/28','小型臺指期貨','投信',20,100),
            ('2026/12/29','臺股期貨','外資及陸資',-300,-1100),
            ('2026/12/29','臺股期貨','投信','-',500),
            ('2026/12/29','臺股期貨','自營商',60,600),
        ]
        r=f.parse_futures(self.payload(rows+[rows[0]]))
        tx=r[(r.contract=='TX') & (r.date==pd.Timestamp('2026-12-28'))].iloc[0]
        self.assertEqual(tx.net_trade,-190)
        self.assertEqual(tx.net_oi,-500)
        self.assertTrue(r.loc[r.contract=='MTX','net_oi'].isna().all())
        t=r[(r.contract=='TX') & (r.date==pd.Timestamp('2026-12-29'))].iloc[0]
        self.assertEqual(t.net_oi,0)
        self.assertTrue(pd.isna(t.net_trade)) # valid zero != missing
        conflict=f.parse_futures(self.payload(rows+[('2026/12/28','臺股期貨','外資及陸資',1,2)]))
        self.assertTrue(conflict.loc[(conflict.contract=='TX') & (conflict.date==pd.Timestamp('2026-12-28')),'net_oi'].isna().all())

    def test_mapping(self):
        for code, name in [('TX','臺股期貨'),('MTX','小型臺指期貨'),('TMF','微型臺指期貨'),('TE','電子期貨'),
                           ('TF','金融期貨'),('STF','股票期貨'),('ETF','ETF期貨'),('UNF','美國那斯達克100期貨'),
                           ('SXF','美國費城半導體期貨'),('G2F','富櫃200期貨'),('M1F','臺灣中型100期貨'),('SOF','半導體30期貨')]:
            self.assertEqual(f.product_code(name),code)
        self.assertEqual(len(set(f.ORDER)),13)
        self.assertIsNone(f.product_code('不明'));

    def test_near_month_day_session(self):
        raw=('交易日期,契約,到期月份,交易時段,最後成交價,結算價\n'
             '2026/12/28,TE,202701,一般,2500,2501\n'
             '2026/12/28,TE,202702,一般,2600,2601\n'
             '2026/12/28,TE,202701,盤後,2700,2701\n'
             '2026/12/28,TE,202612W4,一般,1000,1001\n'
             '2026/12/29,TE,202701,一般,2503,-\n').encode()
        r=f.parse_price(raw,'TE')
        self.assertEqual(r.TE_price.tolist(),[2501,2503])
        with self.assertRaises(ValueError):
            f.parse_futures(b'<html>blocked</html>')

    def test_equivalence_and_figure(self):
        rows=[(pd.Timestamp(d),code,t,o,3) for d,code,t,o in [
            ('2026-12-28','TX',-10,100),('2026-12-28','MTX',20,40),
            ('2026-12-28','TMF',40,-40),('2026-12-29','TX',5,100),
            ('2026-12-29','MTX',10,100),('2026-12-29','TMF',np.nan,np.nan)]]
        start=date(2026,12,28);end=date(2026,12,30)
        price=pd.DataFrame({'date':pd.date_range(start,end),'taiex':[10000,10001,10002]})
        wide=f.wide_data(pd.DataFrame(rows,columns=f.FUT_COLS),[price],start,end)
        self.assertEqual(wide.TX_EQ_oi.iloc[0],108)
        self.assertEqual(wide.TX_EQ_trade.iloc[0],-3)
        self.assertTrue(wide.TX_EQ_oi.iloc[1:].isna().all())
        frame=f.contract_frame(wide,'TX_EQ');meta=f.meta('TX_EQ',frame)
        self.assertEqual(meta['last_date'],'2026-12-28')
        self.assertEqual(meta['price_date'],'2026-12-30')
        self.assertEqual(meta['n'],1)
        fig=f.figure('TX_EQ',frame,start,end)
        self.assertEqual([x.yaxis for x in fig.data],['y3','y3','y','y2'])
        self.assertEqual(fig.layout.shapes[0].yref,'y2')
        self.assertEqual(fig.layout.shapes[0].line.color,'#c5222d')
        self.assertEqual(fig.data[1].y[0],-3)
        self.assertIsNone(fig.data[1].y[1])
        self.assertTrue(fig.layout.xaxis.rangeslider.visible)
        self.assertTrue(f.empty_wide(start,end).empty)

    def test_cache_partial_failure_and_rollover(self):
        day=pd.Timestamp('2026-11-30')
        frame=pd.DataFrame([(day,'TX',-100,200,3)],columns=f.FUT_COLS)
        calls=[]
        def good(*args):
            calls.append(args)
            return frame.copy()
        def partial(*args):
            result=frame.copy()
            result['net_oi']=np.nan
            result['institutions']=2
            return result
        def fail(*args):
            raise RuntimeError('source failed')
        with tempfile.TemporaryDirectory() as d:
            path=Path(d);a=date(2026,11,1);b=date(2026,11,30)
            now=datetime(2026,11,30,18,tzinfo=f.TZ)
            r,_=f.cached_month('futures','2026-11',a,b,now,path,good)
            self.assertEqual(r.net_oi.iloc[0],200)
            later=datetime(2026,12,1,8,tzinfo=f.TZ)
            r,_=f.cached_month('futures','2026-11',a,b,later,path,partial,refresh=True)
            self.assertEqual(r.net_oi.iloc[0],200);self.assertEqual(r.institutions.iloc[0],3)
            r,note=f.cached_month('futures','2026-11',a,b,later,path,fail,refresh=True)
            self.assertEqual(r.net_oi.iloc[0],200)
            self.assertIn('cache retained',note)
            r,note=f.cached_month('futures','2026-11',a,b,later,path,good)
            self.assertIn('deferred',note);self.assertEqual(len(calls),1)

if __name__=='__main__':
    unittest.main()
