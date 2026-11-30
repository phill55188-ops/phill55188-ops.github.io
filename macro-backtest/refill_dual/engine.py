"""Flow-accounted, evidence-aware research implementation of refill v1.7.1.

The monthly clock matches the preserved engine. Charts use the preceding
completed daily session. Filled prices are a disclosed adjusted-close model,
never a claim that an actionable historical ask was authenticated.
"""
from __future__ import annotations
from collections import Counter
from functools import lru_cache
from decimal import Decimal, ROUND_FLOOR
import math
import numpy as np
import pandas as pd
import exchange_calendars as xcals
from performance_metrics import UnitizedPerformance, validate_capital
from .charts import chart_snapshot
from .policy import qualify, score, rank_candidates, buy_budget, sgov_tranche


def monthly_inputs(daily: pd.DataFrame, tickers: list[str], as_of, requested_start='2024-01-01'):
    now=pd.Timestamp(as_of)
    now=now.tz_localize('America/New_York') if now.tzinfo is None else now.tz_convert('America/New_York')
    cutoff=now.tz_localize(None).to_period('M').start_time
    f=daily.copy();f['date']=pd.to_datetime(f['date']).dt.tz_localize(None)
    f=f.loc[(f['date']<cutoff)&(f['date']>=pd.Timestamp(requested_start))&f['ticker'].isin(tickers)]
    if f.duplicated(['ticker','date']).any(): raise ValueError('duplicate daily observation')
    wide=f.pivot(index='date',columns='ticker',values='close').sort_index().reindex(columns=tickers)
    p=wide.resample('ME').last()
    starts=[p[t].first_valid_index() for t in tickers]
    if any(d is None for d in starts): raise ValueError('missing security history')
    p=p.loc[max(starts):]
    if p.isna().any().any() or len(p)<2: raise ValueError('missing common monthly observations')
    if not np.isfinite(p.to_numpy()).all() or (p.to_numpy()<=0).any(): raise ValueError('invalid prices')
    observations={}
    for label in p.index:
        part=wide.loc[wide.index.to_period('M')==label.to_period('M')]
        latest=[part[t].last_valid_index() for t in tickers]
        if len(set(latest))!=1: raise ValueError('stale or mismatched monthly endpoint')
        calendar=xcals.get_calendar('XNYS',start=label.to_period('M').start_time,end=label)
        expected=calendar.sessions[-1].tz_localize(None)
        if latest[0]!=expected: raise ValueError(f'missing exchange month endpoint: {label.date()} expected {expected.date()}, observed {latest[0].date()}')
        observations[str(label.date())]=str(latest[0].date())
    return p,observations


def _utc(value):
    t=pd.Timestamp(value)
    return t.tz_localize('UTC') if t.tzinfo is None else t.tz_convert('UTC')


@lru_cache(maxsize=4096)
def _session_close(observed):
    date=pd.Timestamp(observed).tz_localize(None).normalize()
    calendar=xcals.get_calendar('XNYS',start=date-pd.Timedelta(days=7),end=date+pd.Timedelta(days=7))
    if not calendar.is_session(date): raise ValueError('observation date is not a US equity session')
    return calendar.session_close(date).tz_convert('America/New_York')


@lru_cache(maxsize=4096)
def _prior_session_close(observed):
    date=pd.Timestamp(observed).tz_localize(None).normalize()
    calendar=xcals.get_calendar('XNYS',start=date-pd.Timedelta(days=14),end=date+pd.Timedelta(days=7))
    return calendar.session_close(calendar.previous_session(date)).tz_convert('America/New_York')


def _dated_record(records,ticker,at):
    candidates=[]
    for row in records.get(ticker,[]):
        if row.get('ticker')!=ticker: raise ValueError(f'evidence ticker mismatch: mapping {ticker}, record {row.get("ticker")}')
        if row.get('known_at') and _utc(row['known_at'])<=_utc(at):
            if row.get('applies_on') and str(pd.Timestamp(at).date())!=row['applies_on']: continue
            if row.get('valid_until') and _utc(at)>_utc(row['valid_until']): continue
            candidates.append(row)
    return max(candidates,key=lambda r:_utc(r['known_at'])) if candidates else {}


def _modeled_record(ticker,price,signal_date):
    # A controlled acceptable-at-all-prices assumption, NOT a fair-value estimate.
    # Keep the ceiling missing, rather than backdating the later execution price.
    return dict(ticker=ticker,seat='PASS',thesis='PASS',financials='PASS',valuation='PASS',
                valuation_ceiling=None,valuation_gate_model='ALL_PRICES_ACCEPTABLE',valuation_score=50.,earnings_score=50.,risk_tier=0,
                known_at=str(signal_date),evidence_kind='MODELING_ASSUMPTION',
                assumption='All intended seats financially/strategically qualified; valuation acceptable at modeled execution price; revisions flat/mixed; equal risk. No historical judgment claim.')


def _chart(ticker,daily,signal_date,record,prominence):
    f=daily.get(ticker,pd.DataFrame(columns=['open','high','low','close','volume'],index=pd.DatetimeIndex([])))
    chart=dict(record['chart_override']) if record.get('chart_override') is not None else chart_snapshot(f,signal_date,prominence)
    if ticker=='SGOV':
        if record.get('evidence_kind')=='MODELING_ASSUMPTION':
            return chart|dict(qualified=True,routes=['MODELED_NEAR_NAV_RESERVE'],chart_score=50.,cross_bonus=0,trend_bonus=0,
                              floor=None,route_floors=[],established_floor=None,near_nav_model=True,
                              assumption='Stable near-NAV reserve entry assumed; no historical NAV/yield ledger.')
        reserve=record.get('reserve_entry_evidence',{})
        return chart|dict(qualified=reserve.get('status')=='PASS',routes=['NEAR_NAV_RESERVE'] if reserve.get('status')=='PASS' else [],
                          chart_score=record.get('reserve_chart_score',50.),floor=None,route_floors=[],established_floor=None,
                          cross_bonus=0,trend_bonus=0,observed_at=reserve.get('observed_at'),near_nav_model=False)
    if record.get('chart_override') is not None: return chart
    if ticker in ('GLD','TPYP'):
        # Retained fund rule: an equity ownership route alone does not waive room.
        close=float(f.loc[:signal_date,'close'].iloc[-1]) if len(f.loc[:signal_date]) else None
        support=chart.get('support');resistance=chart.get('resistance')
        room=(resistance-close) if resistance is not None and close is not None else None
        risk=(close-support) if support is not None and close is not None else None
        ok=bool(chart['qualified'] and room is not None and risk is not None and room>=max(0.,risk))
        return chart|dict(qualified=ok,chart_score=50. if ok else 0.,
                          routes=['MODELED_FUND_SUPPORT_WITH_ROOM'] if ok else [],cross_bonus=0,trend_bonus=0,
                          fund_room_rule='Research proxy: nearest confirmed resistance room >= support risk; no invented resistance.')
    return chart


def run_new(prices: pd.DataFrame, daily: dict[str,pd.DataFrame], targets: dict[str,float],
            records: dict[str,list[dict]], mode: str, config: dict) -> dict:
    if mode not in ('strict','model'): raise ValueError('unknown mode')
    initial=float(config.get('initial',500));monthly=float(config.get('monthly',200));fee=float(config.get('fee',.0005))
    cash_target=float(config.get('cash_target',.01));drift=float(config.get('drift',.10))
    minimum=float(config.get('broker_minimum',1));quantity_step=float(config.get('quantity_step',0))
    prominence=float(config.get('prominence',.01));as_of=config.get('as_of')
    validate_capital(initial,fee,monthly)
    if not targets or any(not math.isfinite(float(w)) or w<=0 for w in targets.values()): raise ValueError('invalid targets')
    if not math.isfinite(cash_target) or cash_target<0 or abs(sum(targets.values())+cash_target-1)>1e-8: raise ValueError('target weights and cash must sum to one')
    if not math.isfinite(drift) or drift<0 or minimum<0 or quantity_step<0: raise ValueError('invalid execution configuration')
    p=prices.reindex(columns=list(targets)).sort_index()
    if len(p)<2 or p.index.has_duplicates or p.isna().any().any() or not np.isfinite(p.to_numpy()).all() or (p.to_numpy()<=0).any():
        raise ValueError('invalid complete price matrix')
    if as_of is None: raise ValueError('explicit as_of required')
    local_now=pd.Timestamp(as_of)
    local_now=local_now.tz_localize('America/New_York') if local_now.tzinfo is None else local_now.tz_convert('America/New_York')
    cutoff=local_now.tz_localize(None).to_period('M').start_time
    if any(p.index>=cutoff): raise ValueError('incomplete calendar month supplied')
    fresh=float(config.get('initial_fresh',initial))
    if not 0<=fresh<=initial: raise ValueError('invalid initial fresh attribution')
    cash_sources={'fresh':fresh,'existing':initial-fresh,'sgov':0.}
    shares={t:0. for t in targets};trades=[];ledger=[];decisions=[];fees=0.;contributed=initial
    observation_dates=config.get('observation_dates',{})
    first_observed=observation_dates.get(str(p.index[0].date()),str(p.index[0].date()))
    performance=UnitizedPerformance(initial,first_observed);evidence_counts=Counter();reserve_tiers={}
    for index,d in enumerate(p.index):
        mark=p.loc[d].to_dict();day=str(d.date())
        observed=observation_dates.get(day,day)
        execution_at=_session_close(observed)
        chart_as_of=_prior_session_close(observed)
        signal_date=pd.Timestamp(observed)-pd.Timedelta(days=1)
        def cash(): return sum(cash_sources.values())
        def nlv(): return cash()+sum(shares[t]*mark[t] for t in targets)
        if index:
            performance.contribute(monthly,nlv());cash_sources['fresh']+=monthly;contributed+=monthly
        flow_nlv=nlv();allocated={t:0. for t in targets}
        # Keep the original relative-drift comparator and order for comparison.
        if index:
            total=nlv()
            for t,w in targets.items():
                value=shares[t]*mark[t]
                if value/total>w*(1+drift):
                    gross=value-w*total;quantity=gross/mark[t];cost=gross*fee
                    shares[t]-=quantity;cash_sources['existing']+=gross-cost;fees+=cost
                    trades.append(dict(date=day,observation_date=observed,ticker=t,side='SELL',source='drift_to_existing',
                                       dollars=gross,fee=cost,quantity=quantity,price=mark[t]))
        current={}
        for t in targets:
            record=_dated_record(records,t,execution_at)
            if not record and mode=='model': record=_modeled_record(t,mark[t],signal_date)
            if not record: record={'ticker':t,'evidence_kind':'MISSING'}
            chart=_chart(t,daily,signal_date,record,prominence)
            if chart.get('established_floor') is not None and mark[t]<chart['established_floor']:
                chart=chart|{'trend_bonus':0,'trend':'ESTABLISHED_FLOOR_BROKEN_AT_EXECUTION'}
            q=qualify(record,chart,mark[t],execution_at,mode,chart_as_of=chart_as_of)
            kind=q['evidence_kind']
            evidence_counts['assumed_decisions' if kind=='MODELING_ASSUMPTION' else 'missing_decisions' if kind=='MISSING' or any('MISSING' in r or 'UNKNOWN' in r for r in q['reasons']) else 'verified_decisions']+=1
            row=dict(date=day,observation_date=observed,ticker=t,investment_eligible=q['eligible'],
                     verified_gate_pass=q['verified_gate_pass'],evidence_kind=kind,reasons=q['reasons'],
                     record=record,chart=chart,planned_dollars=0.,funded_sources={},base_score=None,final_score=None,ranking_snapshots={})
            current[t]=row
        def candidates(source):
            total=nlv();rows=[]
            for t,w in targets.items():
                row=current[t];record=row['record'];chart=row['chart'];gap=max(0.,w*total-shares[t]*mark[t])
                if not row['investment_eligible'] or gap<=1e-10: continue
                gs=min(100.,max(0.,100*gap/(w*total)))
                scored=score(record['valuation_score'],chart['chart_score'],gs,record['earnings_score'],chart.get('cross_bonus',0),chart.get('trend_bonus',0))
                if source=='fresh':
                    row['base_score']=scored['base'];row['final_score']=scored['final']
                row['ranking_snapshots'][source]={'nlv':total,'position_value':shares[t]*mark[t],
                    'gap':gap,'gap_score':gs,'base_score':scored['base'],'final_score':scored['final'],
                    'valuation_score':record['valuation_score'],'earnings_score':record['earnings_score'],
                    'source_available':cash_sources[source]}
                rows.append(dict(ticker=t,final_score=scored['final'],valuation_score=record['valuation_score'],
                                 earnings_score=record['earnings_score'],gap_score=gs,gap=gap,
                                 risk_tier=record['risk_tier'],unowned=shares[t]<=1e-14,
                                 instrument='fund' if t in ('GLD','TPYP','SGOV') else 'equity'))
            ordered=rank_candidates(rows,source)
            for rank,row in enumerate(ordered,1): current[row['ticker']]['ranking_snapshots'][source]['rank']=rank
            return ordered
        def plan_buy(t,source,limit=None,extra_cash=0.,total_override=None):
            total=nlv() if total_override is None else total_override
            gap=max(0.,targets[t]*total-shares[t]*mark[t])
            available=min(cash_sources[source]+extra_cash,max(0.,cash()+extra_cash-cash_target*total))
            cap=current[t]['record'].get('risk_cap_dollars')
            if cap is not None: cap=max(0.,float(cap)-allocated[t])
            if limit is not None: cap=min(cap,float(limit)) if cap is not None else float(limit)
            gross=buy_budget(gap,available,minimum,cap)
            if gross<=0: return 0.,0.
            qty=gross*(1-fee)/mark[t]
            if quantity_step:
                qty=float((Decimal(str(qty))/Decimal(str(quantity_step))).to_integral_value(rounding=ROUND_FLOOR)*Decimal(str(quantity_step)))
                gross=qty*mark[t]/(1-fee)
            return (gross,qty) if gross>=minimum and qty>0 else (0.,0.)
        def execute_buy(t,source,gross,qty):
            nonlocal fees
            if gross<=0 or qty<=0: return
            cost=gross*fee;shares[t]+=qty;cash_sources[source]-=gross;fees+=cost;allocated[t]+=gross
            current[t]['planned_dollars']+=gross;current[t]['funded_sources'][source]=current[t]['funded_sources'].get(source,0.)+gross
            trades.append(dict(date=day,observation_date=observed,ticker=t,side='BUY',source=source,
                               dollars=gross,fee=cost,quantity=qty,price=mark[t]))
        def buy(t,source,limit=None):
            execute_buy(t,source,*plan_buy(t,source,limit))
        for source in ('fresh','existing'):
            if cash_sources[source]>1e-10:
                for row in candidates(source): buy(row['ticker'],source)
        authorizations=config.get('reserve_authorizations',{}).get(day,[])
        if authorizations and 'SGOV' in targets:
            for row in candidates('sgov'):
                t=row['ticker'];record=current[t]['record'];tier=record.get('sgov_tier')
                if t=='SGOV' or t not in authorizations or tier is None: continue
                tranche=sgov_tranche(shares['SGOV']*mark['SGOV'],nlv(),max(0.,targets[t]*nlv()-shares[t]*mark[t]),True,shares[t]>0,record.get('sgov_gates',[]))
                if tranche<=0: continue
                tier_state=reserve_tiers.get(tier,{'starting_reserve':shares['SGOV']*mark['SGOV'],
                            'authorized_gross_budget':.25*shares['SGOV']*mark['SGOV'],'gross_debits':0.})
                remaining=tier_state['authorized_gross_budget']-tier_state['gross_debits']
                if remaining<=1e-10: continue
                tranche=min(tranche,remaining)
                tranche=buy_budget(tranche,tranche,minimum,None)
                if tranche<=0: continue
                # Plan the actual purchase and its exact contingent funding.
                # Never sell an unused remainder merely to consume a tier.
                planned,planned_qty=plan_buy(t,'sgov',extra_cash=tranche*(1-fee),total_override=nlv()-tranche*fee)
                if planned<=0: continue
                sale=max(0.,(planned-cash_sources['sgov'])/(1-fee))
                if sale>tranche+1e-9 or (0<sale<minimum): continue
                sale_qty=sale/mark['SGOV']
                if quantity_step and not math.isclose(sale_qty/quantity_step,round(sale_qty/quantity_step),abs_tol=1e-9,rel_tol=0.):
                    continue  # No authority to round up a sale and strand proceeds.
                final_cash=cash()+sale*(1-fee)-planned
                final_nlv=nlv()-sale*fee-planned*fee
                if final_cash+1e-9<cash_target*final_nlv: continue
                if sale:
                    cost=sale*fee;shares['SGOV']-=sale_qty;cash_sources['sgov']+=sale-cost;fees+=cost
                    trades.append(dict(date=day,observation_date=observed,ticker='SGOV',side='SELL',source='authorized_reserve',dollars=sale,fee=cost,quantity=sale_qty,price=mark['SGOV']))
                    reserve_tiers[tier]=tier_state;reserve_tiers[tier]['gross_debits']+=sale
                execute_buy(t,'sgov',planned,planned_qty)
        value=nlv()
        if any(v<-1e-8 for v in cash_sources.values()): raise ValueError('cash conservation breach')
        # Passive price appreciation can reduce the cash weight. It blocks new
        # spending but is not authority to manufacture a sale solely for cash.
        for row in current.values():
            row['post_position_value']=shares[row['ticker']]*mark[row['ticker']]
            row['post_nlv']=value
            row['status']='FUNDED_MODEL' if row['planned_dollars']>0 and row['evidence_kind']=='MODELING_ASSUMPTION' else 'FUNDED_REPLAY' if row['planned_dollars']>0 else 'WAIT'
            decisions.append(row)
        positions={t:shares[t]*mark[t] for t in targets}
        ledger.append(dict(date=day,observation_date=observed,flow=initial if index==0 else monthly,
                           cash=cash(),cash_sources=dict(cash_sources),positions=positions,shares=dict(shares),
                           nlv=value,cumulative_contributions=contributed,cumulative_fees=fees,flow_nlv=flow_nlv,
                           operating_cash_shortfall=max(0.,cash_target*value-cash())))
        if index==0: performance.initial(value)
        else: performance.observe(observed,value)
    for name in ('assumed_decisions','missing_decisions','verified_decisions'): evidence_counts.setdefault(name,0)
    return dict(engine='REFILL_V1_7_1',execution_status='EXECUTED',evidence_mode=mode,
                faithful_policy_acceptance=False,acceptance_status='NOT_INDEPENDENTLY_ACCEPTED',
                performance=performance.result(as_of),trades=trades,ledger=ledger,decisions=decisions,
                contributions_total=contributed,fees_paid=fees,evidence_summary=dict(evidence_counts),
                config=config,targets=targets,final_cash_sources=dict(cash_sources),reserve_tier_ledger=reserve_tiers,
                interpretation='MODELED_MECHANICS_COMPARISON' if mode=='model' else 'STRICT_EVIDENCE_REPLAY_REQUIRES_COVERAGE_AND_ACCEPTANCE')
