"""Real local-model structured parsing benchmark; cannot invoke SPICE tools."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
import time
from analogpilot.agent.local import LocalChatClient
from analogpilot.agent.spec_extraction import extract_intent
from analogpilot.agent.schemas import DesignIntent
from analogpilot.agent.parsing import parse_request
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--python',default=r'F:\anaconda3\envs\new2\python.exe')
    ap.add_argument('--output',default='experiments/spec_extraction_local_v1')
    args=ap.parse_args()
    source=ROOT/'configs/spec_extraction_cases_frozen.json'
    config=json.loads(source.read_text(encoding='utf-8'))
    if len(config['cases'])>config['max_requests']: raise ValueError('Request budget exceeded before execution')
    out=ROOT/args.output
    out.mkdir(parents=True,exist_ok=False)
    report={'config_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'source_git_sha':subprocess.check_output(['git','-c',f'safe.directory={ROOT.as_posix()}',
                                    '-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
            'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'scope':config['evaluation_scope'],'results':[],'status':'running','real_spice_calls':0,
            'exact_match_scope':'Complete validated intent including defaults; explicit field set measured separately',
            'rejection_scope':'Pipeline rejection includes model-declared unsupported or strict validation rejection; neither is accepted as a valid design'}
    started=time.perf_counter()
    def save():
        report['wall_s']=time.perf_counter()-started
        (out/'summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    save()
    with LocalChatClient(args.python,out/'runtime',model_size=config['model_size']) as client:
        report['model_runtime']=client.metadata
        if client.metadata['revision']!=config['revision']: raise ValueError('Wrong model')
        for case in config['cases']:
            report['provider_attempts']=client.calls+1
            save()
            try:
                result=extract_intent(case['query'],client)
            except Exception as exc:
                report.update(status='provider_error',error_type=type(exc).__name__)
                save()
                return
            rejected=result['status']!='parsed'
            if case.get('reject'):
                correct=rejected
                explicit_match=None
            else:
                expected=DesignIntent(**case['expected_fields'],budget=8,seed=0).model_dump()
                correct=result['status']=='parsed' and result['intent']==expected
                supplied={k:v for k,v in (result.get('fields') or {}).items() if k not in ('is_supported','reason')}
                explicit_match=supplied==case['expected_fields']
            try:
                baseline,_=parse_request(case['query'],budget=8,seed=0)
                baseline_status='parsed'
                baseline_correct=not case.get('reject') and baseline.model_dump()==expected
            except ValueError:
                baseline_status='rejected'
                baseline_correct=bool(case.get('reject'))
            row={'id':case['id'],'expected':case,'correct_pipeline_decision':correct,
                 'explicit_field_match':explicit_match,'result':result,
                 'deterministic_baseline_status':baseline_status,
                 'deterministic_baseline_correct':baseline_correct}
            report['results'].append(row)
            save()
            print(json.dumps({'id':case['id'],'status':result['status'],'correct':correct}),flush=True)
    report['status']='complete'
    report['correct_pipeline_decisions']=sum(r['correct_pipeline_decision'] for r in report['results'])
    report['accepted_exact_intent_matches']=sum(r['correct_pipeline_decision'] for r in report['results'] if not r['expected'].get('reject'))
    report['model_declared_unsupported']=sum(r['result']['status']=='unsupported' for r in report['results'])
    report['deterministic_baseline_correct']=sum(r['deterministic_baseline_correct'] for r in report['results'])
    report['validation_or_format_rejections']=sum(r['result']['status']=='invalid' for r in report['results'])
    save()


if __name__=='__main__': main()
