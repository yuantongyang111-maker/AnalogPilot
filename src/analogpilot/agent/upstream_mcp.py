"""Optional read-only reference bridge; isolates the upstream SDK from the main runtime."""
import json
import os
from pathlib import Path
import subprocess
import sys


def query_upstream_reference(output,circuits=('amp_smc',)):
    if not circuits or any(c not in ('amp_smc','amp_cfcc') for c in circuits):
        raise ValueError('Only audited amplifier metadata may be queried')
    from analogpilot.circuits.registry import PROJECT_ROOT
    root=PROJECT_ROOT
    path=Path(output)
    target=(path if path.is_absolute() else root/path).resolve()
    if not target.is_relative_to(root): raise ValueError('Reference output must stay in project workspace')
    if target.exists(): raise FileExistsError('Refusing to overwrite a reference query')
    env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    completed=subprocess.run([sys.executable,str(root/'scripts/query_upstream_mcp.py'),
                    '--output',str(target),'--circuit',*circuits],timeout=60,env=env,
                    capture_output=True,text=True,encoding='utf-8')
    target.mkdir(parents=True,exist_ok=True)
    (target/'bridge_stdout.txt').write_text(completed.stdout,encoding='utf-8')
    (target/'bridge_stderr.txt').write_text(completed.stderr,encoding='utf-8')
    completed.check_returncode()
    return json.loads((target/'reference.json').read_text(encoding='utf-8'))
