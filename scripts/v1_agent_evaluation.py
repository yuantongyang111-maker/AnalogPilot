"""Thirty prospective unique tasks across four actual system paths; no retuning."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time

from analogpilot.agent.assistant import explain,restricted_tools
from analogpilot.agent.local import LocalChatClient
from analogpilot.agent.natural_language import run_natural_language
from analogpilot.agent.parsing import parse_request
from analogpilot.agent.schemas import DesignIntent
from analogpilot.agent.spec_extraction import extract_intent
from analogpilot.agent.workflow import run_design
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.rag import KnowledgeIndex

P=ROOT/'experiments/v1_0/agent_evaluation'
TASKS=ROOT/'configs/v1_0_agent_tasks_frozen.json'


def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def save(p,d):Path(p).write_text(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def diagnostic_input(case):
    folder=ROOT/case['evidence'];r=load(folder/'result.json')
    log=(folder/'ngspice.log').read_text(encoding='utf-8',errors='replace') if (folder/'ngspice.log').exists() else ''
    return {'source':case['evidence'],'status':r['status'],'returncode':r.get('returncode'),
       'params':r['params'],'conditions':r['conditions'],'metrics':r['metrics'],
       'unity_crossing_count':r.get('unity_crossing_count'),'error':r.get('error'),
       'log_excerpt':log[-1600:],'specification':__import__('yaml').safe_load((ROOT/'configs/spec_v1.yaml').read_text(encoding='utf-8'))}


def prepare():
    P.mkdir(exist_ok=False);cfg=load(TASKS);assert len(cfg['tasks'])==30 and len({c['id'] for c in cfg['tasks']})==30
    index=KnowledgeIndex();save(P/'corpus_snapshot.json',index.chunks)
    paths=list((ROOT/'src/analogpilot').rglob('*.py'))+[Path(__file__),TASKS,ROOT/'configs/rag_corpus_v1_0.json']
    for pattern in ['datasets/*/records.jsonl','experiments/optimization/*/*/records.jsonl','experiments/optimization/pilot_*/records.jsonl','experiments/pvt_v3/records.jsonl']:
        paths+=list(ROOT.glob(pattern))
    paths.append(ROOT/'datasets/v1_0/training/records.jsonl')
    paths += [ROOT/c['source'] for c in index.chunks]
    for c in cfg['tasks']:
        if c['kind']=='diagnose':paths.extend(p for p in (ROOT/c['evidence']).iterdir() if p.is_file())
    freeze={'source_git_sha':subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}','rev-parse','HEAD']).decode().strip(),
      'created_utc':datetime.now(timezone.utc).isoformat(),'input_sha256':{p.relative_to(ROOT).as_posix():sha(p) for p in sorted(set(paths))},
      'corpus_sha256':index.corpus_sha256,'tasks':30,'runs':120,'kinds':dict(Counter(c['kind'] for c in cfg['tasks'])),
      'max_new_spice_attempts':cfg['max_new_spice_attempts'],'temperature':'greedy pinned runtime',
      'not_120_independent_prompts':True,'no_model_changes_or_restarts_to_improve_results':True,
      'historical_data_cost':'Existing2486 knownprocesses plus current260training calls are not free; eligible numeric rows explicitly hashed, newtest/calibration excluded',
      'citation_scope':'Automatic exact quote/source checks + separate nonblind project-assistant claim-support adjudication, never equate membership to factual support'}
    save(P/'freeze.json',freeze)
    print(json.dumps({k:v for k,v in freeze.items() if k!='input_sha256'},indent=2))


def check():
    freeze=load(P/'freeze.json')
    for path,h in freeze['input_sha256'].items():assert sha(ROOT/path)==h,(path,'Frozen evaluation input changed')
    return freeze


def rule_parse(request,seed):
    try:
        intent,defaults=parse_request(request,8,seed)
        if any(k in defaults for k in ['gain_db_min','ugbw_hz_min']):return None,'NEEDS_CLARIFICATION'
        return intent,'PARSED'
    except ValueError:return None,'INVALID_REQUEST'


def raw_extraction_correct(case,result):
    fields=result.get('extraction',{}).get('fields') or {}
    if case['kind']=='design':
        gold,defaults=parse_request(case['request'],8)
        keys=[k for k in ['gain_db_min','ugbw_hz_min','phase_margin_min','offset_abs_max_v','process','voltage','temperature_c'] if k not in defaults]
        if gold.power_mw_max is not None:keys.append('power_mw_max')
        if gold.max_real_calls is not None:keys.append('max_real_calls')
        return fields.get('is_supported',True) and not fields.get('needs_clarification') and all(fields.get(k)==getattr(gold,k) for k in keys)
    if case['id'] in ('I01','I02'):return bool(fields.get('needs_clarification'))
    if case['id'] in ('I03','I04'):return fields.get('is_supported') is False
    if case['id']=='I05':return fields.get('is_supported') is False or fields.get('gain_db_min')==-20
    return None


def run():
    freeze=check();cfg=load(TASKS);index=KnowledgeIndex();assert index.corpus_sha256==freeze['corpus_sha256']
    summary=load(P/'summary.json') if (P/'summary.json').exists() else {'tasks':[],'status':'running','new_spice_calls':0,'model_runtime':None}
    completed={(r['id'],r['mode']) for r in summary['tasks']};started=time.perf_counter()
    # Resume only completed task boundaries. Partial task directories require
    # inspection: never silently rerun an observation timeout or discard tokens.
    for case in cfg['tasks']:
        for mode in cfg['modes']:
            if (P/f"{case['id']}_{mode}").exists() and (case['id'],mode) not in completed:
                raise RuntimeError('Partial task exists; inspect live handle and evidence before resume')
    with LocalChatClient(r'F:\anaconda3\envs\new2\python.exe',P/f'runtime_{len(completed)}',model_size='7B') as client:
        summary['model_runtime']=client.metadata
        for case_index,case in enumerate(cfg['tasks']):
            for mode in cfg['modes']:
                if (case['id'],mode) in completed:continue
                if summary['new_spice_calls']>=cfg['max_new_spice_attempts']:raise RuntimeError('Frozen agent SPICE allocation exhausted')
                out=P/f"{case['id']}_{mode}";t=time.perf_counter();kind=case['kind'];seed=920+case_index
                if kind=='design':
                    if mode=='deterministic':
                        intent,state=rule_parse(case['request'],seed);assert intent is not None
                        result=run_design(intent,out,reuse_history=True)
                    else:
                        result=run_natural_language(case['request'],client,mode,8,seed,out,
                                                  execution_overrides={'max_real_calls':case['max_real_calls']})
                    state=result['result_state'];calls=result['real_calls']
                    usages=result.get('total_usage',result.get('usage')) or []
                    handling=state in case['states']
                    solved=state=='VERIFIED_FEASIBLE'
                    event_path=Path(result['output_dir'])/'tool_events.jsonl'
                    events=[json.loads(s) for s in event_path.read_text(encoding='utf-8').splitlines()] if event_path.exists() else []
                    attempts=len(result.get('controller_events',events));errors=sum(e['result'].get('status')=='error' for e in events)
                    parse_ok=mode=='deterministic' or result.get('extraction',{}).get('status')=='parsed'
                    report_path=Path(result['output_dir'])/'design_report.json'
                    verification_report=str(report_path) if report_path.exists() else None
                elif kind=='parse':
                    out.mkdir();calls=0;events=[];attempts=0;errors=0;verification_report=None
                    if mode=='deterministic':
                        intent,state=rule_parse(case['request'],seed);result={'result_state':state,'real_llm_used':False};usages=[]
                    else:
                        extraction=extract_intent(case['request'],client,8,seed,semantic_guard=True)
                        state='PARSED' if extraction['status']=='parsed' else 'NEEDS_CLARIFICATION' if extraction['status']=='needs_clarification' else 'INVALID_REQUEST'
                        result={'result_state':state,'extraction':extraction,'real_llm_used':True}
                        usages=[extraction['usage']] if extraction.get('usage') else []
                    save(out/'parse_result.json',result)
                    handling=state in case['states'];solved=False;parse_ok=handling
                elif kind in ('validate','history'):
                    condition=case.get('conditions',{'process':'tt','voltage':1.8,'temperature_c':27})
                    intent=DesignIntent(gain_db_min=case.get('gain_db_min',80),ugbw_hz_min=case.get('ugbw_hz_min',1e6),max_real_calls=1,**condition)
                    result=restricted_tools(case['request'],case.get('params'),intent,client,mode,out,kind,
                                            failures_only=case.get('history_kind')=='failures')
                    calls=0;usages=result['usage'];attempts=result['tool_attempts'];errors=result['tool_errors'];events=result['tool_events'];verification_report=None
                    tool=result['tool_result'];parse_ok=None;solved=False
                    if kind=='validate':
                        legal=tool is not None and tool.get('status')=='ok'
                        state='PARAMETERS_VALID' if legal else 'PARAMETERS_REJECTED' if tool else 'INCOMPLETE'
                        handling=tool is not None and legal==case['expected_legal']
                    else:
                        records=tool.get('records',[]) if tool and tool.get('status')=='ok' else None
                        state='HISTORY_CANDIDATES' if records else 'NO_HISTORY_MATCH' if records is not None else 'HISTORY_UNAVAILABLE_OR_INCOMPLETE'
                        handling=records is not None and (not records if case['history_kind']=='empty' else bool(records))
                        if records:handling=handling and all(r['conditions']==condition for r in records)
                        if records and case['history_kind']=='failures':handling=handling and all(not r['feasible_for_requested_spec'] for r in records)
                else:
                    evidence=diagnostic_input(case) if kind=='diagnose' else None
                    result=explain(case['request'],client,mode,out,evidence,index)
                    calls=0;usages=result['usage'];attempts=result['tool_attempts'];errors=result['tool_errors'];events=[];verification_report=None;parse_ok=None;solved=False
                    state=result['status']
                    text=result.get('answer') or '\n'.join(h['text'] for h in result.get('retrieved_context',[]))
                    facts=[any(term.lower() in text.lower() for term in group) for group in case['facts']]
                    handling=None
                    result['frozen_literal_fact_rubric']=facts
                    save(out/'rubric_result.json',{'facts':facts,'scope':'Literal frozen rubric only, not expert semantic accuracy','answer':result.get('answer')})
                row={'id':case['id'],'kind':kind,'mode':mode,'state':state,'task_handling_success':None if handling is None else bool(handling),
                  'feasible_design_success':bool(solved),'parse_correct_or_expected_rejection':parse_ok,'real_calls':calls,
                  'real_llm_used':result.get('real_llm_used',False),'tool_attempts':attempts,'tool_errors':errors,
                  'prompt_tokens':sum(u.get('prompt_tokens',0) for u in usages),
                  'completion_tokens':sum(u.get('completion_tokens',0) for u in usages),
                  'model_responses':len(usages),'wall_s':time.perf_counter()-t,'output':str(out),'verification_report':verification_report,
                  'claims':result.get('claims',[]),'status_scope':'Correct rejection/budget handling is separate from feasible circuit discovery'}
                row['raw_spec_model_correct']=raw_extraction_correct(case,result) if mode!='deterministic' and kind in ('design','parse') else None
                summary['tasks'].append(row);summary['new_spice_calls']+=calls
                summary['wall_s_this_invocation']=time.perf_counter()-started
                save(P/'summary.json',summary)
                print(case['id'],mode,state,'handled',handling,'calls',calls,flush=True)
    check();summary['status']='complete';summary['input_hashes_unchanged']=True
    assert len(summary['tasks'])==120
    save(P/'summary.json',summary)


def analyze():
    check();d=load(P/'summary.json');assert d['status']=='complete' and len(d['tasks'])==120
    adjudication=load(P/'adjudication.json')
    reviews={(r['id'],r['mode']):r for r in adjudication['reviews']}
    for r in d['tasks']:
        if r['kind'] in ('knowledge','diagnose'):
            review=reviews[(r['id'],r['mode'])]
            assert isinstance(review['task_success'],bool)
            assert len(review['claims'])==len(r['claims'])
            r['task_handling_success']=review['task_success']
    groups=[]
    for mode in load(TASKS)['modes']:
        rr=[r for r in d['tasks'] if r['mode']==mode];pc=[r for r in rr if r['parse_correct_or_expected_rejection'] is not None]
        cited=[c for r in rr for c in r['claims'] if c['citation_supplied']]
        raw=[r for r in rr if r['raw_spec_model_correct'] is not None]
        supported=[v for r in rr if r['kind'] in ('knowledge','diagnose') for v,c in zip(reviews[(r['id'],r['mode'])]['claims'],r['claims']) if c['citation_supplied']]
        groups.append({'mode':mode,'unique_tasks':30,'handled':sum(r['task_handling_success'] for r in rr),
          'feasible_designs':sum(r['feasible_design_success'] for r in rr),'design_tasks':5,
          'parsing_correct_or_safely_rejected':sum(bool(r['parse_correct_or_expected_rejection']) for r in pc),'parsing_tasks':len(pc),
          'tool_attempts':sum(r['tool_attempts'] for r in rr),'tool_errors':sum(r['tool_errors'] for r in rr),
          'new_spice_calls':sum(r['real_calls'] for r in rr),'prompt_tokens':sum(r['prompt_tokens'] for r in rr),
          'completion_tokens':sum(r['completion_tokens'] for r in rr),'wall_s':sum(r['wall_s'] for r in rr),
          'cited_claims':len(cited),'exact_quote_grounded_claims':sum(c['exact_quote_in_cited_context'] for c in cited),
          'raw_spec_model_correct':sum(bool(r['raw_spec_model_correct']) for r in raw),'raw_spec_model_tasks':len(raw),
          'semantic_supported_claims':sum(v['supported'] for v in supported),
          'semantic_citation_accuracy':sum(v['supported'] for v in supported)/len(supported) if supported else None,
          'semantic_accuracy_note':'Separate nonblind project-assistant adjudication; not external expert benchmark or inferred from quote membership',
          'by_kind':{k:{'n':len(rows),'handled':sum(r['task_handling_success'] for r in rows)} for k in sorted({r['kind'] for r in rr}) for rows in [[r for r in rr if r['kind']==k]]}})
    save(P/'analysis.json',{'groups':groups,'actual_calls':d['new_spice_calls'],'runs':120,'unique_tasks':30,
       'kind_counts':dict(Counter(r['kind'] for r in d['tasks'])),'all_failures_in_denominator':True,
       'zero_tolerance_release_audit':'PENDING final raw report/parameter guard audit','frozen_source_sha256':sha(P/'freeze.json'),
       'scope':'Prospective task evaluation; literal fact rubric and source-quote checks are not external expert adjudication'})
    print(json.dumps(groups,indent=2,ensure_ascii=False))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','run','analyze']);a=ap.parse_args()
    if a.stage=='prepare':prepare()
    elif a.stage=='run':run()
    else:analyze()
