"""Real stdio MCP reuse of upstream read-only metadata; never dispatches training/simulation."""
import argparse
import asyncio
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import site
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
TARGET=ROOT.parent/'tools/mcp_py312'
if not (TARGET/'mcp').is_dir():
    raise RuntimeError('Install requirements/mcp-reference-py312.txt into sibling tools/mcp_py312 first')
sys.path.insert(0,str(TARGET))
site.addsitedir(str(TARGET))
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

PINNED='10093e3496ef2c7d06494d91d131b0cc5de6c25b'


async def query(circuits,errlog):
    upstream=ROOT.parent/'upstream/AnalogGym-Opt'
    server=upstream/'tools/mcp_server.py'
    def git(*args):
        return subprocess.check_output(['git','-c',f'safe.directory={upstream.as_posix()}',
                                        '-C',str(upstream),*args],text=True).strip()
    if git('rev-parse','HEAD')!=PINNED or git('status','--porcelain'):
        raise RuntimeError('Upstream must be the clean pinned baseline')
    bootstrap=f"import sys,site,runpy;sys.path.insert(0,{str(TARGET)!r});site.addsitedir({str(TARGET)!r});runpy.run_path({str(server)!r},run_name='__main__')"
    parameters=StdioServerParameters(command=sys.executable,args=['-c',bootstrap],
        env={'PYTHONUTF8':'1','PYTHONDONTWRITEBYTECODE':'1','PYTHONIOENCODING':'utf-8'})
    started=time.perf_counter()
    results=[]
    async with stdio_client(parameters,errlog=errlog) as (read,write):
        async with ClientSession(read,write) as session:
            initialization=await session.initialize()
            catalog=await session.list_tools()
            for name,arguments in [('list_circuits',{})]+[('describe_circuit',{'circuit':c}) for c in circuits]:
                # Closed allowlist, independent of model text and upstream's other registered tools.
                if name not in ('list_circuits','describe_circuit'): raise ValueError('Non-read-only tool')
                result=await session.call_tool(name,arguments)
                blocks=[c.text for c in result.content if c.type=='text']
                if result.isError or len(blocks)!=1: raise RuntimeError('Upstream metadata call failed')
                value=json.loads(blocks[0])
                results.append({'tool':name,'arguments':arguments,'result':value,
                                'raw_mcp_result':result.model_dump(mode='json')})
    after=git('status','--porcelain')
    if after: raise RuntimeError('Read-only query changed upstream worktree')
    return {'upstream_sha':PINNED,'server_sha256':hashlib.sha256(server.read_bytes()).hexdigest(),
            'client_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'mcp_sdk':version('mcp'),'transport':'real stdio MCP',
            'initialization':initialization.model_dump(mode='json'),
            'registered_tools':catalog.model_dump(mode='json'),'calls':results,
            'upstream_worktree_clean_after':not bool(after),'elapsed_s':time.perf_counter()-started,
            'spice_calls':0,'training_started':False,
            'scope':'Original MCP metadata reused; not a claim that every upstream circuit is audited or that legacy reward/measurement matches AnalogPilot.'}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--circuit',nargs='+',choices=['amp_smc','amp_cfcc'],default=['amp_smc'])
    ap.add_argument('--output',default='experiments/upstream_mcp_reference_v1')
    args=ap.parse_args()
    out=(ROOT/args.output).resolve()
    if not out.is_relative_to(ROOT): raise ValueError('Output must stay inside AnalogPilot')
    out.mkdir(parents=True,exist_ok=False)
    with (out/'server_stderr.txt').open('w',encoding='utf-8') as log:
        result=asyncio.run(asyncio.wait_for(query(args.circuit,log),timeout=45))
    (out/'reference.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'mcp_sdk':result['mcp_sdk'],'transport':result['transport'],
                      'calls':[r['tool'] for r in result['calls']],
                      'upstream_clean':result['upstream_worktree_clean_after']},indent=2))


if __name__=='__main__': main()
