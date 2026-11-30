"""Behavioral chart tests: time truncation, pivot confirmation and bonuses."""
import importlib
import pathlib
import sys
import unittest
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))


class ChartTests(unittest.TestCase):
    def module(self):
        try: return importlib.import_module('refill_dual.charts')
        except ModuleNotFoundError: self.fail('refill_dual.charts implementation is missing')

    def frame(self, values):
        close=np.array(values,dtype=float)
        return pd.DataFrame({'open':close,'high':close+.2,'low':close-.2,'close':close,'volume':100},
                            index=pd.bdate_range('2025-01-01',periods=len(close)))

    def test_pivot_requires_two_completed_right_sessions(self):
        p=self.module()
        f=self.frame([10,11,14,12,11,10])
        self.assertEqual(len(p.confirmed_pivots(f.iloc[:4],0)['highs']),0)
        h=p.confirmed_pivots(f.iloc[:5],0)['highs']
        self.assertEqual(len(h),1); self.assertEqual(h[0]['price'],14.2)
        self.assertEqual(h[0]['confirmed_on'],str(f.index[4].date()))

    def test_equal_neighbor_is_not_a_strict_pivot(self):
        p=self.module()
        self.assertEqual(p.confirmed_pivots(self.frame([10,11,14,14,11]),0)['highs'],[])

    def test_future_prices_cannot_change_existing_signal(self):
        p=self.module()
        f=self.frame(100+np.arange(100)*.1+np.sin(np.arange(100)/3)*3)
        d=f.index[75]
        a=p.chart_snapshot(f,d,.005)
        f.loc[f.index>d,['open','high','low','close']]*=100
        self.assertEqual(a,p.chart_snapshot(f,d,.005))

    def test_missing_warmup_cannot_use_future_bars(self):
        p=self.module()
        f=self.frame(np.linspace(100,120,100))
        q=p.chart_snapshot(f,f.index[50],0)
        self.assertFalse(q['history_ok']); self.assertFalse(q['qualified']); self.assertEqual(q['cross_bonus'],0)

    def test_fresh_ema_cross_is_positive_only(self):
        p=self.module()
        self.assertEqual(p.ema_cross_bonus(9,10,11,10,True),3)
        self.assertEqual(p.ema_cross_bonus(10,10,11,10,True),3)
        self.assertEqual(p.ema_cross_bonus(11,10,12,11,True),0)
        self.assertEqual(p.ema_cross_bonus(11,10,9,10,True),0)
        self.assertEqual(p.ema_cross_bonus(9,10,11,10,False),0)

    def test_prominence_filter_cannot_use_later_extremes(self):
        p=self.module()
        f=self.frame([100,100.1,100.2,100.1,100,50])
        self.assertEqual(len(p.confirmed_pivots(f.iloc[:5],.01)['highs']),0)
        self.assertEqual(len(p.confirmed_pivots(f,.01)['highs']),0)


if __name__ == '__main__': unittest.main()
