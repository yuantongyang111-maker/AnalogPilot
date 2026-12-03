"""Per-target fixed representation selection; no test-time model selection."""
import time
import numpy as np
from .advanced import StructuredSurrogate


class TargetwiseSurrogate:
    def __init__(self,target_variants,seed=0,members=None):
        if len(target_variants)!=5 or any(v not in StructuredSurrogate.VARIANTS for v in target_variants):
            raise ValueError('Five supported, preselected target variants required')
        self.target_variants=list(target_variants);self.seed=seed;self.members=members or {};self.interval_radius=None

    def fit(self,x,y):
        start=time.perf_counter()
        self.members={v:StructuredSurrogate(v,self.seed).fit(x,y) for v in dict.fromkeys(self.target_variants)}
        self.x_train_unit_=np.asarray(x,dtype=float).copy();self.fit_s=time.perf_counter()-start
        self.fit_warnings=[f'{v}: {w}' for v,m in self.members.items() for w in m.fit_warnings]
        return self

    def predict(self,x,return_interval=False):
        pred={v:m.predict(x) for v,m in self.members.items()}
        mean=np.column_stack([pred[v][:,j] for j,v in enumerate(self.target_variants)])
        if not return_interval:return mean
        if self.interval_radius is not None:return mean,mean-self.interval_radius,mean+self.interval_radius
        interval={v:m.predict(x,True,use_calibration=False) for v,m in self.members.items()}
        lo=np.column_stack([interval[v][1][:,j] for j,v in enumerate(self.target_variants)])
        hi=np.column_stack([interval[v][2][:,j] for j,v in enumerate(self.target_variants)])
        return mean,lo,hi
