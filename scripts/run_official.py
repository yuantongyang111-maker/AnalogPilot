"""Run the unchanged upstream evaluator only inside a disposable copy."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--python', required=True)
    parser.add_argument('--circuit', default='amp_smc')
    parser.add_argument('--label', default='official_default')
    parser.add_argument('--vars', nargs='*', default=[])
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    workspace = project.parent
    baseline = workspace / 'upstream' / 'AnalogGym-Opt'
    output = project / 'experiments' / 'phase1' / args.label
    runtime = output / 'upstream_runtime'
    if output.exists():
        raise RuntimeError('Refusing to overwrite a prior experiment')
    runtime.mkdir(parents=True)
    for source in baseline.glob('*.py'):
        shutil.copy2(source, runtime / source.name)
    shutil.copytree(baseline / 'tools', runtime / 'tools')
    shutil.copytree(baseline / 'circuit_configs', runtime / 'circuit_configs')
    shutil.copytree(baseline / 'simulation_files', runtime / 'simulation_files')
    env = os.environ.copy()
    env['PATH'] = str(workspace / 'tools' / 'ngspice-cli') + os.pathsep + env['PATH']
    env['PYTHONPATH'] = str(workspace / 'tools' / 'upstream_py39_deps')
    env['PYTHONIOENCODING'] = 'utf-8'
    env['SPICE_LIB_DIR'] = str(workspace / 'tools' / 'Spice64' / 'share' / 'ngspice')
    cmd = [args.python, 'tools/evaluate_design.py', '--circuit', args.circuit, '--json']
    if args.vars:
        cmd += ['--vars', *args.vars]
    start = time.perf_counter()
    try:
        result = subprocess.run(cmd, cwd=runtime, env=env, capture_output=True,
                                timeout=180, encoding='utf-8', errors='replace')
        metadata = {'command': cmd, 'returncode': result.returncode,
                    'elapsed_s': time.perf_counter() - start, 'status': 'executed'}
        (output / 'stdout.txt').write_text(result.stdout, encoding='utf-8')
        (output / 'stderr.txt').write_text(result.stderr, encoding='utf-8')
        evidence = runtime / 'simulation_output' / 'evaluate'
        if evidence.is_dir():
            shutil.copytree(evidence, output / 'produced')
    except subprocess.TimeoutExpired as exc:
        metadata = {'command': cmd, 'status': 'timeout', 'elapsed_s': time.perf_counter()-start}
        (output / 'stdout.txt').write_bytes(exc.stdout or b'')
        (output / 'stderr.txt').write_bytes(exc.stderr or b'')
    (output / 'execution.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print(json.dumps(metadata, indent=2))


if __name__ == '__main__':
    main()
