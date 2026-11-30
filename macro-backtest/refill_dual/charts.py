"""Completed-candle structural research adapter.

Two-sided pivots follow the written rule. Minimum prominence is explicitly a
research parameter, not a numeric threshold supplied by Refill Authority.
The conservative model awards chart base 50 for any qualifying route; dated
reviewer inputs can supply the supported 75/100 anchors separately.
"""
from __future__ import annotations
import math
import numpy as np
import pandas as pd


def confirmed_pivots(frame: pd.DataFrame, prominence=0.) -> dict:
    if not math.isfinite(prominence) or prominence<0: raise ValueError('invalid prominence')
    highs=[]; lows=[]
    if len(frame)<5: return {'highs':highs,'lows':lows}
    high=frame['high'].to_numpy(dtype=float);low=frame['low'].to_numpy(dtype=float)
    h=np.lib.stride_tricks.sliding_window_view(high,5);l=np.lib.stride_tricks.sliding_window_view(low,5)
    hp=h[:,2];lp=l[:,2]
    hmask=(hp>np.maximum(h[:,:2].max(axis=1),h[:,3:].max(axis=1))) & (np.minimum(hp-h[:,:2].min(axis=1),hp-h[:,3:].min(axis=1))/hp>=prominence)
    lmask=(lp<np.minimum(l[:,:2].min(axis=1),l[:,3:].min(axis=1))) & (np.minimum(l[:,:2].max(axis=1)-lp,l[:,3:].max(axis=1)-lp)/lp>=prominence)
    for mask,values,destination in ((hmask,high,highs),(lmask,low,lows)):
        for offset in np.flatnonzero(mask):
            i=int(offset)+2
            destination.append({'index':i,'date':str(frame.index[i].date()),'confirmed_on':str(frame.index[i+2].date()),'price':float(values[i])})
    return {'highs':highs,'lows':lows}


def ema_cross_bonus(previous9,previous21,current9,current21,floor_holds):
    values=(previous9,previous21,current9,current21)
    return 3 if floor_holds and all(math.isfinite(v) for v in values) and previous9<=previous21 and current9>current21 else 0


def _held(frame,pivot):
    return bool((frame['close'].iloc[pivot['index']+1:]>=pivot['price']).all())


def chart_snapshot(frame: pd.DataFrame, signal_date, prominence=.01) -> dict:
    f=frame.sort_index().loc[:pd.Timestamp(signal_date)].copy()
    # Do not bridge a suspension or IPO discontinuity with fabricated warmup.
    if len(f)>1:
        gaps=f.index.to_series().diff().dt.days
        breaks=np.flatnonzero((gaps>14).to_numpy())
        if len(breaks): f=f.iloc[breaks[-1]:]
    result={'qualified':False,'routes':[],'chart_score':0.,'floor':None,'cross_bonus':0,
            'trend_bonus':0,'trend':'UNCLASSIFIED','history_ok':len(f)>=63,
            'support':None,'resistance':None,'ema':'UNVERIFIED',
            'observed_at':str(f.index[-1].date()) if len(f) else None,
            'bars':len(f),'prominence_model':float(prominence),'pivot_evidence':{},
            'weekly_context':'INSUFFICIENT'}
    if len(f)<5: return result
    vals=f[['open','high','low','close']].to_numpy(dtype=float)
    if not np.isfinite(vals).all() or (vals<=0).any(): raise ValueError('invalid OHLC history')
    if (f['high']<f['low']).any(): raise ValueError('inverted OHLC history')
    pivots=confirmed_pivots(f,prominence)
    lows=pivots['lows']; highs=pivots['highs']; close=float(f['close'].iloc[-1])
    result['pivot_evidence']={'lows':lows[-2:],'highs':highs[-2:]}
    valid_lows=[p for p in lows if p['price']<=close and _held(f,p)]
    valid_highs=[p for p in highs if p['price']>=close and bool((f['close'].iloc[p['index']+1:]<=p['price']).all())]
    result['support']=max((p['price'] for p in valid_lows),default=None)
    result['resistance']=min((p['price'] for p in valid_highs),default=None)
    routes=[]; floors=[]; declined=False
    if lows:
        latest=lows[-1]; i=latest['index']
        before=f.iloc[max(0,i-20):i]
        declined=not before.empty and float(before['high'].max())>latest['price']*(1+prominence)
        if declined and _held(f,latest) and len(f)-i>=3:
            routes.append('defended_base'); floors.append(latest['price'])
        if len(lows)>=2 and latest['price']>lows[-2]['price'] and _held(f,latest):
            routes.append('intact_uptrend'); floors.append(latest['price'])
    # Recovery must already have a completed reclaim and subsequent daily hold.
    for p in reversed(highs[-8:]):
        after=f.iloc[p['index']+3:]
        c=after['close'].to_numpy(dtype=float)
        if len(c)>=3:
            reclaim=np.flatnonzero((c[:-1]<p['price'])&(c[1:]>p['price']))+1
            if len(reclaim):
                j=int(reclaim[-1])
                if j<len(c)-1 and bool((c[j+1:]>=p['price']).all()):
                    routes.append('daily_recovery'); floors.append(p['price']); break
    # Weekly context uses only fully completed Friday-labelled weeks.
    weekly=f.resample('W-FRI').agg({'open':'first','high':'max','low':'min','close':'last','volume':'sum'})
    weekly=weekly.loc[weekly.index<=f.index[-1]].dropna()
    if len(weekly)>=5:
        wp=confirmed_pivots(weekly,prominence)
        wl=wp['lows']
        weekly_up=len(wl)>=2 and wl[-1]['price']>wl[-2]['price'] and _held(weekly,wl[-1])
        result['weekly_context']='HIGHER_LOWS_HOLD' if weekly_up else 'NO_CONFIRMED_HIGHER_LOW_PAIR'
        if weekly_up and close>=wl[-1]['price']:
            routes.append('intact_uptrend'); floors.append(wl[-1]['price'])
    routes=list(dict.fromkeys(routes))
    result['routes']=routes; result['qualified']=bool(routes)
    result['floor']=max(floors) if floors else None
    result['route_floors']=floors
    result['chart_score']=50. if routes else 0.
    established=False
    if len(lows)>=2 and len(highs)>=2:
        established=(lows[-1]['price']>lows[-2]['price'] and highs[-1]['price']>highs[-2]['price']
                     and _held(f,lows[-1]) and bool((f['close'].iloc[highs[-2]['index']+1:]>highs[-2]['price']).any()))
    if established and routes:
        result['trend']='ESTABLISHED_UPTREND'; result['trend_bonus']=5
        result['established_floor']=lows[-1]['price']
    elif routes and declined and result['resistance'] is not None and lows:
        if close>float(f['close'].iloc[min(lows[-1]['index']+1,len(f)-1)]):
            result['trend']='EARLY_REVERSAL'; result['trend_bonus']=2
    if len(f)>=63:
        e9=f['close'].ewm(span=9,adjust=False).mean(); e21=f['close'].ewm(span=21,adjust=False).mean()
        result['ema']='ABOVE' if e9.iloc[-1]>e21.iloc[-1] else 'BELOW' if e9.iloc[-1]<e21.iloc[-1] else 'EQUAL'
        result['cross_bonus']=ema_cross_bonus(float(e9.iloc[-2]),float(e21.iloc[-2]),float(e9.iloc[-1]),float(e21.iloc[-1]),bool(routes))
    return result
