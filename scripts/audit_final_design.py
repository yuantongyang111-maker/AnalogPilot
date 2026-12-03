"""Independent grid refinement and original transient check of selected designs."""
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.simulator import NgspiceSimulator


def main():
    out=PROJECT_ROOT/'experiments/final_audit_v1'
    out.mkdir(exist_ok=False)
    simulator=NgspiceSimulator(output_root=out/'runs',ac_points_per_decade=200)
    best=json.loads((PROJECT_ROOT/'experiments/optimization/cold_v1/bo_seed101/final_verification.json').read_text( encoding='utf-8'))
    results=[]
    for label,params in [('reference_ib30',{'I_Ib':3e-5}),('best_nominal',best['params'])]:
        refined=simulator.simulate(params,use_cache=False)
        directory=Path(refined['run_dir'])
        cfg=simulator.spec.config['file_paths']
        source=(simulator.spec.source_dir/cfg['Tran_cir_path']).read_text( encoding='utf-8')
        for file_key in ('netlist_path','dev_params_path'):
            filename=cfg[file_key]
            source=source.replace('./'+filename,'"'+(simulator.spec.source_dir/filename).as_posix()+'"')
        source=source.replace('./'+cfg['vars_path'],'"'+(directory/'design.spice').as_posix()+'"')
        source=source.replace('../sky130_pdk/',simulator.spec.pdk_dir.as_posix()+'/')
        (directory/'audit_transient.cir').write_text(source, encoding='utf-8')
        started=time.perf_counter()
        command=[simulator.executable,'-b','-o','transient.log','audit_transient.cir']
        run=subprocess.run(command,cwd=directory,capture_output=True,timeout=45)
        transient={'returncode':run.returncode,'elapsed_s':time.perf_counter()-started,'command':command}
        raw=(directory/cfg['tran_dat_path']).read_text( encoding='utf-8').split('Values:\n',1)[1]
        values=[float(line.split()[-1]) for line in raw.splitlines() if line.strip()]
        curve=np.array(values).reshape(-1,3)
        np.savetxt(directory/'transient_curve.csv',curve,delimiter=',',header='time_s,vout_v,vin_v',comments='')
        high=curve[(curve[:,0]>50e-6)&(curve[:,0]<190e-6)]
        low=curve[(curve[:,0]>250e-6)&(curve[:,0]<390e-6)]
        transient.update(high_plateau_max_error_v=float(np.max(np.abs(high[:,1]-high[:,2]))),
                         low_plateau_max_error_v=float(np.max(np.abs(low[:,1]-low[:,2]))),
                         finite=bool(np.isfinite(curve).all()))
        results.append({'design':label,'refined_ac':refined,'transient':transient})
    report={'ac_points_per_decade':200,'real_spice_processes':4,'results':results,
            'scope':'selected designs only; plateau tracking and grid check, not general stability signoff'}
    (out/'audit.json').write_text(json.dumps(report,indent=2), encoding='utf-8')
    print(json.dumps({'results':[{'design':r['design'],'ac_status':r['refined_ac']['status'],
                        'metrics':r['refined_ac']['metrics'],'transient':r['transient']} for r in results]},indent=2))


if __name__=='__main__': main()
