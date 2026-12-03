"""Read-only in-process/API timing; never fit, select, or submit SPICE."""
import hashlib,json,pickle,time
from pathlib import Path
import numpy as np
from analogpilot.circuits.registry import PROJECT_ROOT as ROOT
from analogpilot.optimization.search import SizingDomain
from analogpilot.surrogate.profiles import predict_profile

def main():
    manifest=json.loads((ROOT/'configs/surrogate_profiles_v2.json').read_text(encoding='utf-8'));domain=SizingDomain()
    x=domain.encode(domain.initial);output={}
    for key,entry in manifest['profiles'].items():
        path=ROOT/entry['artifact'];assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['sha256']
        with path.open('rb') as stream:model=pickle.load(stream)['model']
        model.predict([x]);samples=[]
        for _ in range(30):
            start=time.perf_counter();model.predict([x]);samples.append(time.perf_counter()-start)
        api=[]
        for _ in range(5):
            start=time.perf_counter();predict_profile(domain.initial,key);api.append(time.perf_counter()-start)
        output[key]={'warm_model_point_prediction_median_s':float(np.median(samples)),'warm_model_point_prediction_p95_s':float(np.quantile(samples,.95)),
          'api_including_hash_domain_load_interval_median_s':float(np.median(api)),'samples':30,'api_samples':5,'model_sha256':entry['sha256']}
    records=json.loads((ROOT/'experiments/model_search_v2/budget_report.json').read_text(encoding='utf-8'))['attempts']
    median=float(np.median([r['elapsed_s'] for r in records]));
    for row in output.values():row['spice_elapsed_to_warm_point_latency_ratio']=median/row['warm_model_point_prediction_median_s'];row['spice_elapsed_to_api_latency_ratio']=median/row['api_including_hash_domain_load_interval_median_s']
    report={'profiles':output,'spice_record_elapsed_median_s':median,'scope':'Same desktop warm point timing; model-only excludes loading/validation/intervals, API includes them. No end-to-end optimization acceleration claim, no new fitting/SPICE.'}
    (ROOT/'experiments/model_search_v2/prediction_timing.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))

if __name__=='__main__':main()
