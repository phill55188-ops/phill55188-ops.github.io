"""Refill Authority v1.7.1 mechanics with explicit evidence and model boundaries.

This module consumes dated judgments. It never infers financial capacity or
fair value from price history. Research assumptions are never verified PASS.
"""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_FLOOR
from typing import Any
import pandas as pd


def _number(value: Any, name: str, minimum=0., maximum=None) -> float:
    if isinstance(value, bool): raise ValueError(f'{name} must be numeric')
    result = float(value)
    if not math.isfinite(result) or result < minimum or (maximum is not None and result > maximum):
        raise ValueError(f'invalid {name}')
    return result


def score(valuation, chart, gap, earnings, cross=0, trend=0) -> dict:
    values=[_number(v,n,0,100) for v,n in zip((valuation,chart,gap,earnings),('valuation','chart','gap','earnings'))]
    if cross not in (0,3) or trend not in (0,2,5): raise ValueError('invalid positive-only bonus')
    base=sum(w*v for w,v in zip((.45,.25,.20,.10),values))
    return {'base':base,'final':base+cross+trend}


def _utc_timestamp(value) -> pd.Timestamp:
    stamp=pd.Timestamp(value)
    if pd.isna(stamp): raise ValueError('timestamp is missing')
    return stamp.tz_localize('UTC') if stamp.tzinfo is None else stamp.tz_convert('UTC')


def _check_timestamp(value, name, cutoff, reasons) -> None:
    if value is None or (isinstance(value,str) and not value.strip()):
        reasons.append(f'{name}:MISSING')
        return
    try:
        stamp=_utc_timestamp(value)
    except (ValueError,TypeError,OverflowError):
        reasons.append(f'{name}:INVALID')
        return
    if stamp>cutoff: reasons.append(f'{name}:FUTURE')


def qualify(record: dict, chart: dict, price: float, as_of, mode='strict', chart_as_of=None) -> dict:
    if mode not in ('strict','model'): raise ValueError('unknown evidence mode')
    price=_number(price,'price',1e-300)
    kind=record.get('evidence_kind','MISSING')
    reasons=[]
    cutoff=_utc_timestamp(as_of)
    chart_cutoff=cutoff if chart_as_of is None else _utc_timestamp(chart_as_of)
    for name in ('seat','thesis','financials','valuation'):
        if record.get(name)!='PASS': reasons.append(f'{name}:{record.get(name,"UNKNOWN")}')
    _check_timestamp(record.get('known_at'),'known_at',cutoff,reasons)
    if mode=='strict' and kind not in ('POINT_IN_TIME_EVIDENCE','REVIEWER_JUDGMENT'):
        reasons.append('evidence:NOT_VERIFIED')
    if mode=='model' and kind not in ('POINT_IN_TIME_EVIDENCE','REVIEWER_JUDGMENT','MODELING_ASSUMPTION'):
        reasons.append('evidence:MISSING')
    ceiling=record.get('valuation_ceiling')
    assumed_acceptable=(mode=='model' and kind=='MODELING_ASSUMPTION' and record.get('valuation_gate_model')=='ALL_PRICES_ACCEPTABLE')
    if ceiling is None and not assumed_acceptable:
        reasons.append('valuation_ceiling:MISSING')
    elif ceiling is not None:
        ceiling=_number(ceiling,'valuation ceiling',1e-300)
        if price>ceiling: reasons.append('valuation:ABOVE_CEILING')
    for name in ('valuation_score','earnings_score'):
        if record.get(name) is None: reasons.append(f'{name}:MISSING')
        else: _number(record[name],name,0,100)
    if record.get('risk_tier') is None: reasons.append('risk_tier:MISSING')
    elif not isinstance(record['risk_tier'],int) or record['risk_tier']<0: raise ValueError('invalid risk tier')
    if chart.get('qualified') is not True: reasons.append('chart:NO_QUALIFYING_STRUCTURE')
    if chart.get('chart_score') is None: reasons.append('chart_score:MISSING')
    else: _number(chart['chart_score'],'chart score',0,100)
    _check_timestamp(chart.get('observed_at'),'chart.observed_at',chart_cutoff,reasons)
    raw_routes=chart.get('routes')
    routes=set(raw_routes) if isinstance(raw_routes,(list,tuple)) and all(isinstance(r,str) for r in raw_routes) else set()
    modeled=mode=='model' and kind=='MODELING_ASSUMPTION'
    reserve_floor_waiver=False
    ticker=record.get('ticker')
    if ticker=='SGOV':
        if modeled:
            reserve_floor_waiver='MODELED_NEAR_NAV_RESERVE' in routes and chart.get('near_nav_model') is True
            if not reserve_floor_waiver: reasons.append('chart:RESERVE_MODEL_INCOMPLETE')
        else:
            reserve_start=len(reasons)
            if 'NEAR_NAV_RESERVE' not in routes: reasons.append('chart:RESERVE_ROUTE_REQUIRED')
            reserve=record.get('reserve_entry_evidence')
            reserve=reserve if isinstance(reserve,dict) else {}
            if reserve.get('status')!='PASS': reasons.append('reserve_entry:NOT_PASS')
            for field in ('source','invalidation'):
                value=reserve.get(field)
                if not isinstance(value,str) or not value.strip(): reasons.append(f'reserve_entry.{field}:MISSING')
            _check_timestamp(reserve.get('known_at'),'reserve_entry.known_at',cutoff,reasons)
            _check_timestamp(reserve.get('observed_at'),'reserve_entry.observed_at',chart_cutoff,reasons)
            reserve_floor_waiver=len(reasons)==reserve_start
    elif ticker in ('GLD','TPYP'):
        if modeled and 'MODELED_FUND_SUPPORT_WITH_ROOM' in routes:
            pass
        elif 'FUND_SUPPORT_WITH_ROOM' not in routes or chart.get('fund_room_verified') is not True:
            # Room is an externally dated reviewer judgment, not a newly invented
            # canonical room/risk threshold. Model routes cannot verify this gate.
            reasons.append('chart:FUND_ROOM_EVIDENCE_REQUIRED')
    elif not routes.intersection({'defended_base','intact_uptrend','daily_recovery'}):
        reasons.append('chart:NO_RECOGNIZED_ROUTE')
    if not reserve_floor_waiver:
        raw_floors=chart.get('route_floors')
        if raw_floors is None: raw_floors=[]
        if not isinstance(raw_floors,(list,tuple)):
            reasons.append('chart:INVALID_PROTECTED_FLOOR')
            raw_floors=[]
        floors=[]
        for floor in [*raw_floors,chart.get('floor')]:
            if floor is None: continue
            try:
                floors.append(_number(floor,'structure floor',1e-300))
            except (ValueError,TypeError,OverflowError):
                reasons.append('chart:INVALID_PROTECTED_FLOOR')
        if not floors: reasons.append('chart:PROTECTED_FLOOR_MISSING')
        elif not any(price>=floor for floor in floors): reasons.append('chart:ALL_PROTECTED_FLOORS_BROKEN')
    # Optional missing EMA history or nearby resistance is not a hard equity gate.
    return {'eligible':not reasons,'reasons':reasons,'evidence_kind':kind,
            'verified_gate_pass':not reasons and kind in ('POINT_IN_TIME_EVIDENCE','REVIEWER_JUDGMENT')}


def rank_candidates(rows: list[dict], source='fresh') -> list[dict]:
    if source not in ('fresh','existing','sgov'): raise ValueError('unknown source')
    def key(row):
        ownership=0 if row.get('instrument','equity')=='equity' and row.get('unowned') else 1
        primary=(-row['final_score'],-row['valuation_score']) if source=='fresh' else (-row['earnings_score'],-row['valuation_score'],-row['gap_score'])
        return (*primary,row['risk_tier'],ownership,-row['gap'],row['ticker'])
    return sorted(rows,key=key)


def buy_budget(gap, available, minimum=1., cap=None) -> float:
    limit=min(_number(gap,'gap'),_number(available,'available'))
    if cap is not None: limit=min(limit,_number(cap,'cap'))
    minimum=_number(minimum,'minimum')
    cents=float(Decimal(str(limit)).quantize(Decimal('.01'),rounding=ROUND_FLOOR))
    return cents if cents>=minimum else 0.


def sgov_tranche(reserve, nlv, gap, authorized, existing_holding, gates) -> float:
    reserve=_number(reserve,'reserve'); nlv=_number(nlv,'NLV',1e-300); gap=_number(gap,'gap')
    if not authorized or not existing_holding or len(gates)!=6 or not all(g is True for g in gates): return 0.
    return max(0.,min(.25*reserve,gap,reserve-.04*nlv))
