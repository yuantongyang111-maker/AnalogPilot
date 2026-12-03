import math
from pathlib import Path
import yaml

from analogpilot.circuits.registry import PROJECT_ROOT


class DesignSpecification:
    def __init__(self, path=None):
        self.path = Path(path or PROJECT_ROOT/'configs/spec_v1.yaml')
        self.config = yaml.safe_load(self.path.read_text( encoding='utf-8'))

    def check_metrics(self, metrics):
        checks = {}
        for key,bounds in self.config['constraints'].items():
            value = metrics.get(key)
            checks[key] = (value is not None and math.isfinite(value)
                           and value>=bounds.get('min',-math.inf)
                           and value<=bounds.get('max',math.inf))
        return checks

    def is_feasible(self, record):
        return (record.get('status')=='ok' and record.get('unity_crossing_count',1)==1
                and record.get('reliability',{}).get('measurement_valid',True)
                and all(self.check_metrics(record.get('metrics',{})).values()))
