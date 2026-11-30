"""Independent known answers for capital permissions, score and funding ceilings."""
import importlib
import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))


class PolicyTests(unittest.TestCase):
    def module(self):
        try:
            return importlib.import_module('refill_dual.policy')
        except ModuleNotFoundError:
            self.fail('refill_dual.policy implementation is missing')

    def record(self, **changes):
        row = dict(ticker='AAA', seat='PASS', thesis='PASS', financials='PASS',
                   valuation='PASS', valuation_ceiling=110., valuation_score=50.,
                   earnings_score=50., risk_tier=0, evidence_kind='POINT_IN_TIME_EVIDENCE',
                   known_at='2026-01-01T00:00:00Z')
        return row | changes

    def chart(self, **changes):
        return dict(qualified=True, routes=['defended_base'], chart_score=50.,
                    floor=90., cross_bonus=0, trend_bonus=0, history_ok=True,
                    support=90., resistance=100.01, observed_at='2026-01-30') | changes

    def test_weighted_score_and_positive_bonuses(self):
        p = self.module()
        self.assertEqual(p.score(50, 50, 100, 50, 3, 5), {'base': 60., 'final': 68.})
        self.assertEqual(p.score(100, 100, 100, 100, 3, 5)['final'], 108.)

    def test_invalid_scores_never_create_rank(self):
        p = self.module()
        for vals in [(101,50,50,50,0,0), (50,50,50,float('nan'),0,0),
                     (50,50,50,50,-3,0), (50,50,50,50,3,7)]:
            with self.subTest(vals=vals), self.assertRaises(ValueError): p.score(*vals)

    def test_adverse_revisions_and_nearby_resistance_do_not_veto_equity(self):
        p = self.module()
        q = p.qualify(self.record(earnings_score=0), self.chart(), 100., '2026-02-01', 'strict')
        self.assertTrue(q['eligible'])
        self.assertEqual(q['evidence_kind'], 'POINT_IN_TIME_EVIDENCE')

    def test_each_ordinary_equity_route_is_sufficient(self):
        p = self.module()
        for route in ['defended_base', 'intact_uptrend', 'daily_recovery']:
            with self.subTest(route=route):
                self.assertTrue(p.qualify(self.record(), self.chart(routes=[route]), 100, '2026-02-01', 'strict')['eligible'])

    def test_strict_unknown_and_model_assumptions_are_not_verified_pass(self):
        p = self.module()
        cases = [self.record(thesis='UNKNOWN'), self.record(valuation_ceiling=None),
                 self.record(evidence_kind='MODELING_ASSUMPTION'),
                 self.record(known_at='2026-03-01'), self.record(known_at=None)]
        for row in cases:
            with self.subTest(row=row):
                q = p.qualify(row, self.chart(), 100, '2026-02-01', 'strict')
                self.assertFalse(q['eligible']); self.assertTrue(q['reasons'])

    def test_model_mode_keeps_assumption_label(self):
        p = self.module()
        q = p.qualify(self.record(evidence_kind='MODELING_ASSUMPTION'), self.chart(), 100, '2026-02-01', 'model')
        self.assertTrue(q['eligible']); self.assertFalse(q['verified_gate_pass'])

    def test_explicit_all_prices_model_does_not_fabricate_dated_fair_value(self):
        p=self.module()
        r=self.record(evidence_kind='MODELING_ASSUMPTION',valuation_ceiling=None,valuation_gate_model='ALL_PRICES_ACCEPTABLE')
        self.assertTrue(p.qualify(r,self.chart(),100,'2026-02-01','model')['eligible'])
        self.assertFalse(p.qualify(r,self.chart(),100,'2026-02-01','strict')['eligible'])

    def test_broken_execution_floor_blocks_but_another_route_can_survive(self):
        p=self.module()
        self.assertFalse(p.qualify(self.record(),self.chart(),89,'2026-02-01','strict')['eligible'])
        self.assertTrue(p.qualify(self.record(),self.chart(route_floors=[90.,80.]),89,'2026-02-01','strict')['eligible'])

    def test_missing_optional_ema_does_not_veto_valid_structure(self):
        p=self.module()
        self.assertTrue(p.qualify(self.record(),self.chart(history_ok=False),100,'2026-02-01','strict')['eligible'])

    def test_missing_chart_score_withholds_dependent_ranking(self):
        p=self.module()
        q=p.qualify(self.record(),self.chart(chart_score=None),100,'2026-02-01','strict')
        self.assertFalse(q['eligible']);self.assertIn('chart_score:MISSING',q['reasons'])

    def test_qualified_flag_without_recognized_route_does_not_verify(self):
        p=self.module()
        for routes in (None, [], [''], ['invented_route'], 'defended_base', ['NEAR_NAV_RESERVE']):
            with self.subTest(routes=routes):
                q=p.qualify(self.record(),self.chart(routes=routes),100,'2026-02-01')
                self.assertFalse(q['eligible']);self.assertFalse(q['verified_gate_pass'])

    def test_equity_requires_a_usable_positive_protected_floor(self):
        p=self.module()
        for fields in (dict(floor=None), dict(floor=None,route_floors=[]),
                       dict(floor=None,route_floors=[None]), dict(floor=0.),
                       dict(floor=-1.), dict(floor=float('nan'))):
            with self.subTest(fields=fields):
                q=p.qualify(self.record(),self.chart(**fields),100,'2026-02-01')
                self.assertFalse(q['eligible']);self.assertFalse(q['verified_gate_pass'])
        self.assertTrue(p.qualify(self.record(),self.chart(floor=None,route_floors=[90.]),100,'2026-02-01')['eligible'])
        self.assertTrue(p.qualify(self.record(),self.chart(floor=90.,route_floors=[]),100,'2026-02-01')['eligible'])

    def test_missing_or_invalid_chart_timestamp_withholds_qualification(self):
        p=self.module()
        for observed_at in (None, '', 'NaT', 'not-a-timestamp'):
            with self.subTest(observed_at=observed_at):
                q=p.qualify(self.record(),self.chart(observed_at=observed_at),100,'2026-02-01')
                self.assertFalse(q['eligible']);self.assertFalse(q['verified_gate_pass'])

    def test_chart_cutoff_compares_instants_instead_of_calendar_dates(self):
        p=self.module()
        for observed_at, eligible in [('2026-01-30T21:00:00Z',True),
                                      ('2026-01-30T16:00:01-05:00',False),
                                      ('2026-01-31T01:00:00+05:00',True)]:
            with self.subTest(observed_at=observed_at):
                q=p.qualify(self.record(),self.chart(observed_at=observed_at),100,'2026-01-30T16:00:00-05:00')
                self.assertEqual(q['eligible'],eligible)

    def test_separate_chart_cutoff_excludes_execution_day_chart(self):
        p=self.module()
        row=self.record(known_at='2026-02-02T15:00:00-05:00')
        for observed_at, eligible in [('2026-01-30T21:00:00Z',True),
                                      ('2026-02-02T15:00:00-05:00',False)]:
            with self.subTest(observed_at=observed_at):
                q=p.qualify(row,self.chart(observed_at=observed_at),100,'2026-02-02T16:00:00-05:00',
                            chart_as_of='2026-01-30T16:00:00-05:00')
                self.assertEqual(q['eligible'],eligible)

    def test_naive_chart_dates_use_utc_not_local_timezone(self):
        p=self.module()
        for as_of, eligible in [('2026-01-29T19:00:00-05:00',True),
                                ('2026-01-29T18:59:59-05:00',False)]:
            with self.subTest(as_of=as_of):
                self.assertEqual(p.qualify(self.record(),self.chart(observed_at='2026-01-30'),100,as_of)['eligible'],eligible)

    def test_invalid_known_timestamp_cannot_be_verified(self):
        p=self.module()
        for known_at in ('NaT', 'not-a-timestamp'):
            with self.subTest(known_at=known_at):
                q=p.qualify(self.record(known_at=known_at),self.chart(),100,'2026-02-01')
                self.assertFalse(q['eligible']);self.assertFalse(q['verified_gate_pass'])

    def test_modeled_reserve_waiver_requires_every_explicit_assumption(self):
        p=self.module()
        row=self.record(ticker='SGOV',evidence_kind='MODELING_ASSUMPTION')
        chart=self.chart(routes=['MODELED_NEAR_NAV_RESERVE'],near_nav_model=True,floor=None,route_floors=[])
        cases=[(row,chart,'model',True), (row,chart,'strict',False),
               (row,self.chart(routes=['defended_base']),'model',False),
               (row,chart|dict(near_nav_model=False),'model',False),
               (row,chart|dict(routes=['NEAR_NAV_RESERVE']),'model',False),
               (row|dict(evidence_kind='POINT_IN_TIME_EVIDENCE'),chart,'model',False),
               (row|dict(ticker='AAA'),chart,'model',False)]
        for record,snapshot,mode,eligible in cases:
            with self.subTest(record=record,snapshot=snapshot,mode=mode):
                q=p.qualify(record,snapshot,100,'2026-02-01',mode)
                self.assertEqual(q['eligible'],eligible);self.assertFalse(q['verified_gate_pass'])

    def test_strict_reserve_requires_dated_nav_evidence_and_reserved_route(self):
        p=self.module()
        evidence=dict(status='PASS',known_at='2026-02-02T15:00:00-05:00',
                      observed_at='2026-01-30T16:00:00-05:00',source='dated NAV review fixture',
                      invalidation='Withdraw eligibility when reviewed NAV entry condition fails')
        row=self.record(ticker='SGOV',reserve_entry_evidence=evidence)
        chart=self.chart(routes=['NEAR_NAV_RESERVE'],floor=None,route_floors=[])
        valid=p.qualify(row,chart,100,'2026-02-02T16:00:00-05:00',chart_as_of='2026-01-30T21:00:00Z')
        self.assertTrue(valid['eligible']);self.assertTrue(valid['verified_gate_pass'])
        for reserve in (None, {}, evidence|dict(status='UNKNOWN'), evidence|dict(known_at=None),
                        evidence|dict(known_at='2026-02-02T16:00:01-05:00'),
                        evidence|dict(observed_at=None), evidence|dict(observed_at='2026-01-30T16:00:01-05:00'),
                        evidence|dict(source='  '), evidence|dict(invalidation='')):
            with self.subTest(reserve=reserve):
                q=p.qualify(row|dict(reserve_entry_evidence=reserve),chart,100,'2026-02-02T16:00:00-05:00',
                            chart_as_of='2026-01-30T21:00:00Z')
                self.assertFalse(q['eligible']);self.assertFalse(q['verified_gate_pass'])
        for routes in (['defended_base'],['MODELED_NEAR_NAV_RESERVE'],[]):
            with self.subTest(routes=routes):
                self.assertFalse(p.qualify(row,self.chart(routes=routes),100,'2026-02-02T21:00:00Z')['eligible'])

    def test_model_fund_route_is_never_verified_evidence(self):
        p=self.module()
        for ticker in ('GLD','TPYP'):
            chart=self.chart(routes=['MODELED_FUND_SUPPORT_WITH_ROOM'])
            for mode,kind,eligible in [('model','MODELING_ASSUMPTION',True),
                                       ('strict','POINT_IN_TIME_EVIDENCE',False),
                                       ('model','POINT_IN_TIME_EVIDENCE',False)]:
                with self.subTest(ticker=ticker,mode=mode,kind=kind):
                    q=p.qualify(self.record(ticker=ticker,evidence_kind=kind),chart,100,'2026-02-01',mode)
                    self.assertEqual(q['eligible'],eligible);self.assertFalse(q['verified_gate_pass'])

    def test_strict_fund_requires_external_room_review_and_fund_route(self):
        p=self.module()
        for ticker in ('GLD','TPYP'):
            row=self.record(ticker=ticker)
            chart=self.chart(routes=['FUND_SUPPORT_WITH_ROOM'],fund_room_verified=True)
            self.assertTrue(p.qualify(row,chart,100,'2026-02-01')['verified_gate_pass'])
            for snapshot in (self.chart(), chart|dict(fund_room_verified=False),
                             chart|dict(fund_room_verified=None), chart|dict(floor=None)):
                with self.subTest(ticker=ticker,snapshot=snapshot):
                    q=p.qualify(row,snapshot,100,'2026-02-01')
                    self.assertFalse(q['eligible']);self.assertFalse(q['verified_gate_pass'])

    def test_valuation_limit_and_broken_structure_remain_binding(self):
        p = self.module()
        self.assertFalse(p.qualify(self.record(), self.chart(), 111, '2026-02-01', 'strict')['eligible'])
        self.assertFalse(p.qualify(self.record(), self.chart(qualified=False,routes=[]), 100, '2026-02-01', 'strict')['eligible'])

    def test_fresh_tie_priority_is_score_then_value_then_risk_then_unowned(self):
        p = self.module()
        base = dict(final_score=60., valuation_score=50., risk_tier=0, unowned=False,
                    instrument='equity', gap=10., gap_score=50., earnings_score=50.)
        rows = [base|dict(ticker='HELD',final_score=61.), base|dict(ticker='NEW',unowned=True),
                base|dict(ticker='LOW',unowned=True,valuation_score=49.),
                base|dict(ticker='RISK',unowned=True,risk_tier=1), base|dict(ticker='OWN')]
        self.assertEqual([r['ticker'] for r in p.rank_candidates(rows,'fresh')], ['HELD','NEW','OWN','RISK','LOW'])

    def test_existing_cash_uses_revisions_before_fresh_score(self):
        p = self.module()
        base = dict(valuation_score=50., risk_tier=0, unowned=False, instrument='equity', gap=10., gap_score=50.)
        rows = [base|dict(ticker='A',earnings_score=0,final_score=90),
                base|dict(ticker='B',earnings_score=100,final_score=50)]
        self.assertEqual([r['ticker'] for r in p.rank_candidates(rows,'existing')], ['B','A'])

    def test_budget_floors_and_never_upsizes_for_minimum(self):
        p = self.module()
        self.assertEqual(p.buy_budget(9.999,20,1,None),9.99)
        self.assertEqual(p.buy_budget(.999,20,1,None),0.)
        self.assertEqual(p.buy_budget(100,20,1,7.333),7.33)
        self.assertEqual(p.buy_budget(100,20,1,None),20.)

    def test_sgov_requires_separate_permission_all_gates_and_existing_holding(self):
        p = self.module()
        self.assertEqual(p.sgov_tranche(80,1000,30,True,True,[True]*6),20)
        self.assertEqual(p.sgov_tranche(42,1000,30,True,True,[True]*6),2)
        self.assertEqual(p.sgov_tranche(40,1000,30,True,True,[True]*6),0)
        self.assertEqual(p.sgov_tranche(80,1000,30,False,True,[True]*6),0)
        self.assertEqual(p.sgov_tranche(80,1000,30,True,False,[True]*6),0)
        self.assertEqual(p.sgov_tranche(80,1000,30,True,True,[True]*5+[False]),0)


if __name__ == '__main__': unittest.main()
