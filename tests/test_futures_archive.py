import unittest, tempfile, json
from datetime import date, datetime
from pathlib import Path
import pandas as pd
import numpy as np
import futures as f
import futures_archive as a

NOW=datetime(2026,12,30,22,tzinfo=f.TZ)


def source(cache, key, frame, start='2026-11-01',end='2026-11-30',status='ok',complete=True,finalized=True):
    cache.mkdir(parents=True,exist_ok=True)
    frame.to_csv(cache/(key+'.csv'),index=False,date_format='%Y-%m-%d')
    (cache/(key+'.json')).write_text(json.dumps(dict(status=status,complete=complete,
        finalized=finalized,**{'from':start,'through':end,'last_attempt':0})),encoding='utf-8')


class ArchiveTests(unittest.TestCase):
    def test_seed_restore_and_skip_complete(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t);cache=base/'cache';arc=base/'archive';clean=base/'new'
            rows=pd.DataFrame([(pd.Timestamp('2026-11-30'),'TX',-123,321,3)],columns=f.FUT_COLS)
            source(cache,'futures_2026-11',rows)
            count,changed=a.persist_history(cache,arc,NOW)
            self.assertEqual(count,1)
            self.assertEqual(changed,2) # monthly CSV + manifest
            self.assertEqual(a.persist_history(cache,arc,NOW)[1],0)
            self.assertEqual(a.restore_history(clean,arc),1)
            state=a.state_read(clean/'futures_2026-11.json')
            self.assertTrue(state['complete'] and state['finalized'])
            def never(*args):
                raise AssertionError('archived closed month should not request HTTP')
            r,note=f.cached_month('futures','2026-11',date(2026,11,1),date(2026,11,30),NOW,clean,never,expected={pd.Timestamp('2026-11-30')})
            self.assertEqual(note,'cache')
            self.assertEqual(r.net_oi.iloc[0],321)

    def test_partial_failure_keeps_values_and_prior_month(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t);cache=base/'cache';arc=base/'archive'
            rows=pd.DataFrame([(pd.Timestamp('2026-11-30'),'TX',-123,321,3)],columns=f.FUT_COLS)
            source(cache,'futures_2026-11',rows)
            a.persist_history(cache,arc,NOW)
            part=rows.copy();part['net_oi']=np.nan;part['net_trade']=-100
            source(cache,'futures_2026-11',part,status='partial',complete=False,finalized=False)
            a.persist_history(cache,arc,NOW)
            saved=pd.read_csv(arc/'futures_2026-11.csv')
            self.assertEqual(saved.net_trade.iloc[0],-100)
            self.assertEqual(saved.net_oi.iloc[0],321)
            # Corrupt/misdated updates cannot erase a historical good file.
            bad=part.copy();bad['date']=pd.Timestamp('2026-12-30')
            source(cache,'futures_2026-11',bad,status='failed')
            a.persist_history(cache,arc,NOW)
            self.assertEqual(pd.read_csv(arc/'futures_2026-11.csv').net_oi.iloc[0],321)
            empty=base/'empty'
            self.assertEqual(a.persist_history(empty,arc,NOW)[0],1)
            self.assertTrue((arc/'futures_2026-11.csv').exists())

    def test_price_and_deferred_etf(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t);cache=base/'cache';arc=base/'archive'
            rows=pd.DataFrame([(pd.Timestamp('2026-12-30'),'TX',-3,12,3),
               (pd.Timestamp('2026-12-30'),'ETF',1,8,3)],columns=f.FUT_COLS)
            source(cache,'futures_2026-12',rows,start='2026-12-01',end='2026-12-30',finalized=False)
            source(cache,'SOF_2026-12',pd.DataFrame({'date':[pd.Timestamp('2026-12-30')],'SOF_price':[12345.0]}),
                   start='2026-12-01',end='2026-12-30',finalized=False)
            early=NOW.replace(hour=15)
            a.persist_history(cache,arc,early)
            self.assertEqual(pd.read_csv(arc/'futures_2026-12.csv').contract.tolist(),['TX'])
            a.persist_history(cache,arc,NOW)
            self.assertEqual(set(pd.read_csv(arc/'futures_2026-12.csv').contract),{'TX','ETF'})
            self.assertEqual(a.restore_history(base/'new',arc),2)
            self.assertEqual(pd.read_csv(base/'new'/'SOF_2026-12.csv').SOF_price.iloc[0],12345)

    def test_corrupt_hash_and_missing_calendar_day(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t);cache=base/'cache';arc=base/'archive'
            rows=pd.DataFrame([(pd.Timestamp('2026-11-30'),'TX',-123,321,3)],columns=f.FUT_COLS)
            source(cache,'futures_2026-11',rows)
            a.persist_history(cache,arc,NOW)
            p=arc/'futures_2026-11.csv';p.write_text(p.read_text()+'\n',encoding='utf-8')
            self.assertEqual(a.restore_history(base/'new',arc),0)
            calls=[]
            def retry(*args):
                calls.append(args);return rows.copy()
            f.cached_month('futures','2026-11',date(2026,11,1),date(2026,11,30),NOW,cache,retry,
                           expected={pd.Timestamp('2026-11-27'),pd.Timestamp('2026-11-30')})
            self.assertEqual(len(calls),1)

if __name__=='__main__':unittest.main()
