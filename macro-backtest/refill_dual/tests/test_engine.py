"""Known-answer accounting and boundary tests, independent of market outcomes."""
import importlib
import pathlib
import sys
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]))


class EngineTests(unittest.TestCase):
    def module(self):
        try: return importlib.import_module('refill_dual.engine')
        except ModuleNotFoundError: self.fail('refill_dual.engine implementation is missing')

    def prices(self):
        return pd.DataFrame({'AAA':[100.,100.,100.]}, index=pd.to_datetime(['2025-01-31','2025-02-28','2025-03-31']))

    def record(self, **changes):
        chart=dict(qualified=True,routes=['defended_base'],chart_score=50.,floor=80.,
                   cross_bonus=0,trend_bonus=0,history_ok=True,observed_at='2024-12-31')
        row=dict(ticker='AAA',seat='PASS',thesis='PASS',financials='PASS',valuation='PASS',
                    valuation_ceiling=110.,valuation_score=50.,earnings_score=50.,risk_tier=0,
                    evidence_kind='POINT_IN_TIME_EVIDENCE',known_at='2024-12-31T00:00:00Z',
                    chart_override=chart) | changes
        if row['ticker']=='SGOV':
            row.setdefault('reserve_entry_evidence',dict(status='PASS',known_at='2024-12-31',observed_at='2024-12-31',source='Synthetic unit fixture',invalidation='No longer within the reviewed near-NAV band'))
        return row

    def config(self, **changes):
        return dict(initial=100.,monthly=100.,fee=0.,cash_target=.01,drift=.10,
                    broker_minimum=1.,quantity_step=0.,as_of='2025-04-01',
                    source_aging='RETAIN_FRESH_UNTIL_SPENT',prominence=.01) | changes

    def test_flat_prices_and_contributions_are_not_profit(self):
        e=self.module()
        r=e.run_new(self.prices(),{}, {'AAA':.99},{'AAA':[self.record()]},'strict',self.config())
        self.assertEqual(r['performance']['total_return'],0.)
        self.assertEqual(r['performance']['metrics']['ending_value'],300.)
        self.assertEqual(r['performance']['metrics']['months'],2)
        self.assertEqual(r['contributions_total'],300.)

    def test_fees_reduce_wealth_exactly_once(self):
        e=self.module()
        r=e.run_new(self.prices(),{}, {'AAA':.99},{'AAA':[self.record()]},'strict',self.config(fee=.01))
        self.assertGreater(r['fees_paid'],0.)
        self.assertAlmostEqual(r['performance']['metrics']['ending_value'],300.-r['fees_paid'])
        self.assertLess(r['performance']['total_return'],0.)

    def test_initial_buy_cannot_bypass_financial_gate(self):
        e=self.module()
        r=e.run_new(self.prices(),{}, {'AAA':.99},{'AAA':[self.record(financials='FAIL')]},'strict',self.config())
        self.assertEqual(r['trades'],[])
        self.assertEqual(r['ledger'][0]['positions']['AAA'],0.)
        self.assertEqual(r['performance']['metrics']['ending_value'],300.)

    def test_strict_missing_evidence_never_turns_into_pass(self):
        e=self.module()
        r=e.run_new(self.prices(),{}, {'AAA':.99},{},'strict',self.config())
        self.assertEqual(r['trades'],[])
        self.assertEqual(r['evidence_summary']['missing_decisions'],3)
        self.assertEqual(r['faithful_policy_acceptance'],False)
        self.assertEqual(r['evidence_summary']['assumed_decisions'],0)

    def test_all_cash_slices_reconcile_and_operating_floor_holds(self):
        e=self.module()
        p=self.prices();p.loc[p.index[1],'AAA']=1000.;p.loc[p.index[2],'AAA']=180.
        r=e.run_new(p,{}, {'AAA':.70},{'AAA':[self.record(valuation_ceiling=2000)]},'strict',self.config(cash_target=.30,initial_fresh=50.))
        self.assertTrue(any(t['side']=='SELL' for t in r['trades']))
        self.assertTrue(any(t['source']=='existing' for t in r['trades'] if t['side']=='BUY'))
        for row in r['ledger']:
            self.assertAlmostEqual(sum(row['cash_sources'].values()),row['cash'])
            self.assertGreaterEqual(row['cash']+1e-9,.30*row['nlv'])
            self.assertAlmostEqual(row['cash']+sum(row['positions'].values()),row['nlv'])

    def test_gap_is_not_enlarged_to_satisfy_minimum(self):
        e=self.module()
        r=e.run_new(self.prices(),{}, {'AAA':.005},{'AAA':[self.record()]},'strict',self.config(initial=100,monthly=0,cash_target=.995))
        self.assertEqual(r['trades'],[])

    def test_invalid_prices_fail_instead_of_forward_filling(self):
        e=self.module()
        for value in [0.,-1.,float('nan'),float('inf')]:
            p=self.prices();p.iloc[1,0]=value
            with self.subTest(value=value), self.assertRaises(ValueError):
                e.run_new(p,{}, {'AAA':.99},{},'strict',self.config())

    def test_current_calendar_month_excluded_even_on_month_end_day(self):
        e=self.module()
        f=pd.DataFrame({'ticker':['AAA']*3,'date':pd.to_datetime(['2026-09-30','2026-10-30','2026-11-27']),
                        'open':[1.,2.,3.],'high':[1.,2.,3.],'low':[1.,2.,3.],'close':[1.,2.,3.],'volume':[1,1,1]})
        p,obs=e.monthly_inputs(f,['AAA'],'2026-11-30T18:00:00Z','2026-09-01')
        self.assertEqual([str(d.date()) for d in p.index],['2026-09-30','2026-10-31'])
        self.assertEqual(obs['2026-10-31'],'2026-10-30')

    def test_future_dated_record_is_withheld(self):
        e=self.module()
        r=e.run_new(self.prices(),{}, {'AAA':.99},{'AAA':[self.record(known_at='2025-04-01')]},'strict',self.config())
        self.assertEqual(r['trades'],[])
        self.assertEqual(r['evidence_summary']['missing_decisions'],3)

    def test_model_inputs_are_counted_as_assumptions(self):
        e=self.module()
        r=e.run_new(self.prices(),{}, {'AAA':.99},{'AAA':[self.record(evidence_kind='MODELING_ASSUMPTION')]},'model',self.config())
        self.assertEqual(r['evidence_summary']['assumed_decisions'],3)
        self.assertEqual(r['evidence_summary']['verified_decisions'],0)
        self.assertFalse(r['faithful_policy_acceptance'])

    def test_performance_uses_actual_session_not_weekend_month_label(self):
        e=self.module()
        p=pd.DataFrame({'AAA':[100.,110.,121.]},index=pd.to_datetime(['2026-08-31','2026-09-30','2026-10-31']))
        c=self.config(monthly=0.,cash_target=0.,as_of='2026-11-30',observation_dates={'2026-08-31':'2026-08-31','2026-09-30':'2026-09-30','2026-10-31':'2026-10-30'})
        r=e.run_new(p,{}, {'AAA':1.},{'AAA':[self.record(valuation_ceiling=1000)]},'strict',c)
        self.assertEqual(r['performance']['final_observation_date'],'2026-10-30')
        self.assertEqual(r['performance']['elapsed_days'],60)
        self.assertAlmostEqual(r['performance']['metrics']['ann_return'],1.21**(365.25/60)-1)

    def test_decision_preserves_score_used_before_allocation(self):
        e=self.module()
        r=e.run_new(self.prices(),{}, {'AAA':.99},{'AAA':[self.record()]},'strict',self.config(fee=.01))
        first=r['decisions'][0]
        self.assertEqual(first['final_score'],60.)
        self.assertEqual(first['ranking_snapshots']['fresh']['gap_score'],100.)
        self.assertEqual(first['ranking_snapshots']['fresh']['base_score'],60.)

    def test_passive_cash_weight_decline_does_not_force_unrequested_sale(self):
        e=self.module();p=self.prices();p['AAA']=[100.,110.,121.]
        r=e.run_new(p,{}, {'AAA':.99},{'AAA':[self.record(valuation_ceiling=1000)]},'strict',self.config(monthly=0.))
        self.assertEqual([t['side'] for t in r['trades']],['BUY'])
        self.assertEqual(r['ledger'][-1]['cash'],1.)
        self.assertAlmostEqual(r['ledger'][-1]['operating_cash_shortfall'],.2079)

    def test_sgov_quarter_reserve_budget_is_shared_across_names_and_reviews(self):
        e=self.module()
        p=self.prices();p['AAA']=[100.,50.,50.];p['BBB']=[100.,50.,50.];p['SGOV']=[100.,100.,100.]
        records={t:[self.record(ticker=t,sgov_gates=[True]*6,sgov_tier='T1',
                               chart_override=dict(qualified=True,routes=['defended_base'],chart_score=50.,floor=10.,cross_bonus=0,trend_bonus=0,observed_at='2024-12-31'))] for t in p}
        c=self.config(initial=1000.,monthly=0.,drift=10.,reserve_authorizations={'2025-02-28':['AAA','BBB'],'2025-03-31':['AAA','BBB']})
        r=e.run_new(p,{}, {'AAA':.45,'BBB':.46,'SGOV':.08},records,'strict',c)
        reserve_sales=sum(t['dollars'] for t in r['trades'] if t['source']=='authorized_reserve')
        self.assertGreater(reserve_sales,0.)
        self.assertLessEqual(reserve_sales,20.+1e-10)

    def test_strict_cutoff_uses_actual_early_session_close(self):
        e=self.module()
        p=pd.DataFrame({'AAA':[100.,100.]},index=pd.to_datetime(['2025-10-31','2025-11-30']))
        c=self.config(monthly=0.,as_of='2025-12-01',observation_dates={'2025-11-30':'2025-11-28'})
        after=self.record(known_at='2025-11-28T14:00:00-05:00')
        r=e.run_new(p,{}, {'AAA':.99},{'AAA':[after]},'strict',c)
        self.assertEqual(r['trades'],[])
        before=self.record(known_at='2025-11-28T12:59:00-05:00')
        r=e.run_new(p,{}, {'AAA':.99},{'AAA':[before]},'strict',c)
        self.assertEqual(len(r['trades']),1)

    def test_sgov_not_sold_when_target_risk_cap_prevents_purchase(self):
        e=self.module();p=self.prices()
        p['AAA']=[100.,50.,50.];p['SGOV']=[100.,100.,100.]
        chart=dict(qualified=True,routes=['defended_base'],chart_score=50.,floor=10.,cross_bonus=0,trend_bonus=0,observed_at='2024-12-31')
        base=self.record(sgov_gates=[True]*6,sgov_tier='T1',chart_override=chart)
        records={'AAA':[base,base|dict(known_at='2025-02-01',risk_cap_dollars=0.)], 'SGOV':[self.record(ticker='SGOV',chart_override=chart)]}
        c=self.config(initial=1000.,monthly=0.,drift=10.,reserve_authorizations={'2025-02-28':['AAA']})
        r=e.run_new(p,{}, {'AAA':.91,'SGOV':.08},records,'strict',c)
        self.assertEqual([t for t in r['trades'] if t['source']=='authorized_reserve'],[])

    def test_missing_actual_month_endpoint_is_rejected(self):
        e=self.module()
        f=pd.DataFrame({'ticker':['AAA']*3,'date':pd.to_datetime(['2026-09-30','2026-10-30','2026-11-27']),
                        'open':[1.,2.,3.],'high':[1.,2.,3.],'low':[1.,2.,3.],'close':[1.,2.,3.],'volume':[1,1,1]})
        with self.assertRaisesRegex(ValueError,'month.*endpoint'):
            e.monthly_inputs(f,['AAA'],'2026-12-01T18:00:00Z','2026-09-01')

    def test_wrong_symbol_evidence_is_rejected(self):
        e=self.module()
        with self.assertRaisesRegex(ValueError,'ticker.*mismatch'):
            e.run_new(self.prices(),{}, {'AAA':.99},{'AAA':[self.record(ticker='OTHER')]},'strict',self.config())

    def test_override_chart_must_precede_execution_session(self):
        e=self.module()
        future=self.record(known_at='2025-02-01',chart_override=dict(qualified=True,routes=['defended_base'],chart_score=50.,floor=90.,cross_bonus=0,trend_bonus=0,observed_at='2025-02-28T12:00:00-05:00'))
        r=e.run_new(self.prices(),{}, {'AAA':.99},{'AAA':[self.record(),future]},'strict',self.config())
        feb=next(d for d in r['decisions'] if d['date']=='2025-02-28')
        self.assertFalse(feb['investment_eligible'])

    def test_modeled_reserve_does_not_inherit_equity_floor(self):
        e=self.module();record=e._modeled_record('SGOV',99.4,'2026-01-30')
        ordinary=dict(qualified=True,routes=['defended_base'],chart_score=50.,floor=99.5,route_floors=[99.5],established_floor=99.5,cross_bonus=3,trend_bonus=5,observed_at='2026-01-30')
        with patch.object(e,'chart_snapshot',return_value=ordinary):
            chart=e._chart('SGOV',{},'2026-01-30',record,.01)
        self.assertTrue(e.qualify(record,chart,99.4,'2026-02-01','model')['eligible'])
        self.assertFalse(chart.get('route_floors'))
        self.assertIsNone(chart.get('floor'))
        self.assertIsNone(chart.get('established_floor'))

    def test_reserve_sale_is_exact_contingent_funding_for_partial_lot_buy(self):
        e=self.module();p=self.prices()
        p['AAA']=[30.,13.,13.];p['SGOV']=[1.,1.,1.]
        chart=dict(qualified=True,routes=['defended_base'],chart_score=50.,floor=.1,cross_bonus=0,trend_bonus=0,observed_at='2024-12-31')
        records={t:[self.record(ticker=t,sgov_gates=[True]*6,sgov_tier='T1',chart_override=chart)] for t in p}
        c=self.config(initial=1000.,monthly=0.,drift=10.,quantity_step=1.,reserve_authorizations={'2025-02-28':['AAA']})
        r=e.run_new(p,{}, {'AAA':.91,'SGOV':.08},records,'strict',c)
        sales=[t for t in r['trades'] if t['source']=='authorized_reserve']
        buys=[t for t in r['trades'] if t['source']=='sgov']
        self.assertEqual(len(sales),1);self.assertEqual(len(buys),1)
        self.assertEqual(sales[0]['dollars'],13.);self.assertEqual(buys[0]['dollars'],13.)
        self.assertEqual(r['reserve_tier_ledger']['T1']['gross_debits'],13.)
        self.assertAlmostEqual(r['final_cash_sources']['sgov'],0.)


if __name__=='__main__': unittest.main()
