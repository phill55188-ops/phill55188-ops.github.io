"""Run preserved-old and new refill engines against frozen market inputs.

No network requests, live-account reads, orders or credentials are used here.
The primary paired arms deliberately share neutral non-chart assumptions.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
from datetime import datetime, timezone
import numpy as np
import pandas as pd

PARENT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PARENT))
import backtest as legacy
from refill_dual.engine import monthly_inputs, run_new


def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path,obj):
    Path(path).write_text(json.dumps(obj,indent=2,allow_nan=False,default=str)+'\n')


def _repo_path(path):
    path=Path(path).resolve()
    try: return str(path.relative_to(PARENT.parent))
    except ValueError: return 'external/'+path.name


def _identity():
    source=[PARENT/'backtest.py',PARENT/'performance_metrics.py',*sorted((PARENT/'refill_dual').glob('*.py'))]
    try:
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=PARENT,stderr=subprocess.DEVNULL,text=True).strip()
    except (subprocess.CalledProcessError,FileNotFoundError): commit=None
    return {'commit':commit,'files':[{'path':_repo_path(p),'sha256':digest(p)} for p in source]}


def bind_actual_observation_dates(performance, observations):
    """Keep original return/wealth arithmetic, bind CAGR to actual market dates."""
    result=copy.deepcopy(performance)
    start=observations.get(result['inception_date'],result['inception_date'])
    end=observations.get(result['final_observation_date'],result['final_observation_date'])
    elapsed=(pd.Timestamp(end)-pd.Timestamp(start)).days
    if elapsed<=0: raise ValueError('invalid actual observation duration')
    result.update(inception_date=start,final_observation_date=end,elapsed_days=elapsed,
                  first_period_partial=pd.Timestamp(start)!=pd.Timestamp(start)+pd.offsets.MonthEnd(0))
    result['metrics']['ann_return']=(1+result['total_return'])**(365.25/elapsed)-1
    return result


def run_comparison(input_dir,output_dir,config=None):
    args=dict(config or {});src=Path(input_dir).resolve();out=Path(output_dir).resolve();out.mkdir(parents=True,exist_ok=True)
    data_path=src/'daily.csv.gz' if (src/'daily.csv.gz').exists() else src/'daily.csv'
    earnings_path=src/'earnings.csv';targets_path=PARENT/'refill_dual/current22.json'
    input_files=sorted(p for p in src.iterdir() if p.is_file())+[targets_path]
    inputs=[{'path':_repo_path(p),'sha256':digest(p),'size_bytes':p.stat().st_size,
             'role':'daily_prices' if p==data_path else 'reported_earnings_reference' if p==earnings_path else 'targets' if p==targets_path else 'provenance'} for p in input_files]
    before={str(p):digest(p) for p in input_files};code=_identity();old_hash=digest(PARENT/'backtest.py')
    architecture=json.loads(targets_path.read_text());targets=architecture['targets'];growth=[t for t in targets if t not in ('SGOV','TPYP','GLD')]
    raw=pd.read_csv(data_path,float_precision='round_trip',parse_dates=['date'])
    daily={t:f.drop(columns='ticker').set_index('date').sort_index() for t,f in raw.groupby('ticker',sort=False)}
    cfg={'requested_start':args.get('requested_start',args.get('start','2024-01-01')),
         'as_of':args.get('as_of',datetime.now(timezone.utc).isoformat()),
         'initial':float(args.get('initial',500)),'monthly':float(args.get('monthly',200)),
         'fee':float(args.get('fee',.0005)),'drift':float(args.get('drift',.10)),
         'cash_target':architecture['cash_target'],'broker_minimum':float(args.get('broker_minimum',1.)),
         'quantity_step':float(args.get('quantity_step',0.)),
         'prominence':.01,'source_aging':'RETAIN_FRESH_UNTIL_SPENT',
         'reserve_authorizations':{},'test_type':'COMMON_WINDOW_ARCHITECTURE',
         'bias_classification':'RETROSPECTIVE_SELECTION_SURVIVORSHIP',
         'price_convention':'Provider forward-adjusted daily closes; distributions not separately credited.',
         'execution_convention':'Monthly adjusted close; new chart signal from preceding completed session; no authenticated bid/ask claim.',
         'chart_strength_model':'50 for any qualifying route; optional trend/cross bonuses assessed separately.',
         'nonchart_model':'All seats assumed financially/strategically eligible, acceptable valuation (50), flat/mixed revisions (50), equal risk; old matched arm uses no reported earnings data.',
         'missing_evidence_policy':'Strict mode withholds all unsupported decisions; neutral assumptions are allowed only in explicitly modeled research.'}
    prices,observations=monthly_inputs(raw,list(targets),cfg['as_of'],cfg['requested_start'])
    if args.get('end'): prices=prices.loc[:args['end']];observations={k:v for k,v in observations.items() if pd.Timestamp(k)<=prices.index[-1]}
    cfg['observation_dates']=observations
    cfg['month_label_start']=str(prices.index[0].date());cfg['month_label_end']=str(prices.index[-1].date())
    cfg['actual_start']=observations[cfg['month_label_start']];cfg['actual_end']=observations[cfg['month_label_end']]
    prices.to_csv(out/'monthly_prices_used.csv',float_format='%.17g',index_label='date')
    write_json(out/'input_manifest.json',{'inputs':inputs,'code':code,'runtime':{'python':platform.python_version(),'pandas':pd.__version__,'numpy':np.__version__}})
    earnings={}
    if earnings_path.exists():
        e=pd.read_csv(earnings_path,parse_dates=['date'],float_precision='round_trip')
        earnings={t:f.drop(columns='ticker').set_index('date').sort_index() for t,f in e.groupby('ticker',sort=False)}
    scenarios=[]
    def save(name,result,scenario_cfg):
        directory=out/name;directory.mkdir(exist_ok=True)
        result.update(scenario_id=name,config=scenario_cfg,targets=targets,inputs=inputs,code_identity=code,
                      execution_status='EXECUTED',acceptance_status='MODELED_MECHANICS',faithful_policy_acceptance=False,
                      executed_at_utc=datetime.now(timezone.utc).isoformat())
        write_json(directory/'result.json',result)
        if 'ledger' in result:
            pd.DataFrame([{k:v for k,v in row.items() if k not in ('shares','positions','cash_sources')}|{'fresh_cash':row['cash_sources']['fresh'],'existing_cash':row['cash_sources']['existing'],'sgov_cash':row['cash_sources']['sgov']} for row in result['ledger']]).to_csv(directory/'ledger.csv',index=False,float_format='%.17g')
        if 'trades' in result: pd.DataFrame(result['trades']).to_csv(directory/'trades.csv',index=False,float_format='%.17g')
        if 'decisions' in result:
            pd.DataFrame([{k:v for k,v in row.items() if k not in ('record','chart','funded_sources')} for row in result['decisions']]).to_csv(directory/'decisions.csv',index=False)
        write_json(directory/'config.json',scenario_cfg)
        summary={k:v for k,v in result.items() if k not in ('ledger','trades','decisions')}
        summary['trade_count']=result.get('trade_count',len(result.get('trades',[])));summary['result_path']=f'{name}/result.json'
        scenarios.append(summary)
    # Control parameters are set and restored; source bytes and callable are intact.
    original_fee,original_drift=legacy.FEE,legacy.DRIFT
    try:
        legacy.FEE=cfg['fee'];legacy.DRIFT=cfg['drift']
        arms=[('OLD_RETAINED_FINANCIAL_INPUTS',earnings)] if earnings else []
        arms.append(('OLD_NEUTRAL_NONCHART',{}))
        for name,financial_inputs in arms:
            _,r,trades=legacy.run(name,prices,financial_inputs,targets,'smart',cfg['initial'],cfg['monthly'],cfg['cash_target'],growth)
            t=trades.copy();t['date']=t['date'].dt.strftime('%Y-%m-%d')
            old_cfg=cfg|{'engine_policy':'LEGACY_ENGINE_PROXY_50_30_20',
                         'financial_input_mode':'RETAINED_REPORTED_QUARTERS_WITH_UNVERIFIED_PUBLICATION_DATES' if financial_inputs else 'NEUTRAL_NONCHART',
                         'initialization':'Automatic original target allocation',
                         'broker_minimum':0.,'rounding':'Preserved original continuous fractional arithmetic'}
            save(name,dict(engine='LEGACY_ENGINE_PROXY_50_30_20',performance=bind_actual_observation_dates(r['performance'],observations),
                           raw_engine_performance=r['performance'],performance_adapter='ACTUAL_SESSION_ANNUALIZATION_V1',trades=t.to_dict(orient='records'),
                           trade_count=len(t)+len(targets),logged_trade_count=len(t),initialization_buy_count=len(targets),
                           trade_count_note='Includes original target initialization; preserved core trade CSV begins after initialization.',
                           contributions_total=cfg['initial']+cfg['monthly']*(len(prices)-1),
                           interpretation='PRESERVED_ENGINE_REFERENCE' if financial_inputs else 'MATCHED_NEUTRAL_MECHANICS_CONTROL'),old_cfg)
    finally:
        legacy.FEE=original_fee;legacy.DRIFT=original_drift
    save('NEW_V171_NEUTRAL_NONCHART',run_new(prices,daily,targets,{},'model',cfg),cfg|{'evidence_mode':'model'})
    strict=run_new(prices,daily,targets,{},'strict',cfg)
    strict['interpretation']='EVIDENCE_GUARD_DIAGNOSTIC_NOT_POLICY_PERFORMANCE'
    save('NEW_V171_STRICT_EVIDENCE',strict,cfg|{'evidence_mode':'strict'})
    if args.get('include_sensitivity',True):
        for value,suffix in ((.005,'005'),(.02,'020')):
            variant=cfg|{'prominence':value,'evidence_mode':'model'}
            save('NEW_V171_PIVOT_'+suffix,run_new(prices,daily,targets,{},'model',variant),variant)
    if before!={str(p):digest(p) for p in input_files}: raise ValueError('input mutation during run')
    if digest(PARENT/'backtest.py')!=old_hash or _identity()['files']!=code['files']: raise ValueError('source mutation during run')
    result={'execution_status':'EXECUTED','study_type':'MODELED_MECHANICS_COMPARISON',
            'full_policy_historical_acceptance':False,'old_core_sha256':old_hash,'inputs':inputs,'code_identity':code,
            'config':cfg,'scenarios':scenarios,
            'limitations':[
                'The new rule mechanics execute, but the long historical non-chart inputs are explicitly assumed, not reconstructed reviewer decisions.',
                'The strict missing-evidence diagnostic is not an investable cash strategy and cannot establish policy superiority.',
                'The legacy retained-earnings reference differs in inputs; the primary matched comparison uses OLD_NEUTRAL_NONCHART.',
                'Current securities are retrospectively selected; these results do not demonstrate historical stock-selection skill.',
                'Adjusted closes are a modeled execution/mark convention and omit authenticated spreads, taxes, impact and cash interest.',
                'The provider does not establish a full dividend-reinvestment total-return specification.',
                'Fresh cash is retained until spent by explicit research convention; fund room and pivot prominence are declared numerical proxies.',
                'Old and new initialization, chart qualification, funding priorities and rounding differ by design; outcome differences reflect the combined mechanics.']}
    write_json(out/'comparison.json',result)
    pd.DataFrame([{'scenario_id':r['scenario_id'],**r['performance']['metrics'],'trade_count':r['trade_count']} for r in scenarios]).to_csv(out/'summary.csv',index=False,float_format='%.17g')
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--data-dir',required=True);p.add_argument('--output',required=True)
    p.add_argument('--as-of',required=True);p.add_argument('--start',default='2024-01-01');p.add_argument('--end')
    p.add_argument('--no-sensitivity',action='store_true');a=p.parse_args()
    result=run_comparison(a.data_dir,a.output,{'as_of':a.as_of,'start':a.start,'end':a.end,'include_sensitivity':not a.no_sensitivity})
    print(json.dumps({'execution_status':result['execution_status'],'actual_start':result['config']['actual_start'],'actual_end':result['config']['actual_end'],
                      'scenarios':[{'scenario_id':r['scenario_id'],**r['performance']['metrics'],'trades':r['trade_count']} for r in result['scenarios']]},indent=2))


if __name__=='__main__': main()
