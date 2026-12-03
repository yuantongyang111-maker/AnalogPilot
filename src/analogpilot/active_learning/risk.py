"""Presimulation measurement-risk models. Parameters only, never measured targets."""
from pathlib import Path
import json
import pickle
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from analogpilot.circuits.registry import PROJECT_ROOT

RISK_ROOT=PROJECT_ROOT/'experiments/final_product_v1/failure_risk'


class MeasurementRisk:
    def __init__(self,kind):
        if kind not in ('legal_only','logistic','random_forest','gp_uncertainty'): raise ValueError('Unknown risk baseline')
        self.kind=kind

    def fit(self,x,invalid):
        x=np.asarray(x,dtype=float)
        y=np.asarray(invalid,dtype=int)
        if len(np.unique(y))!=2: raise ValueError('Both measurement-valid and invalid training outcomes required')
        if self.kind=='logistic':
            self.model=make_pipeline(StandardScaler(),LogisticRegression(C=1.,class_weight='balanced',max_iter=1000,random_state=810))
            self.model.fit(x,y)
        elif self.kind=='random_forest':
            self.model=RandomForestClassifier(n_estimators=200,max_depth=6,min_samples_leaf=3,
                      class_weight='balanced',random_state=810,n_jobs=1)
            self.model.fit(x,y)
        elif self.kind=='gp_uncertainty':
            with (PROJECT_ROOT/'experiments/surrogate_v3/gp_seed0/model.pkl').open('rb') as stream:
                self.gp=pickle.load(stream)['model']
            self.reference=np.sort(self._uncertainty(x))
        return self

    def _uncertainty(self,x):
        return np.max(np.column_stack([gp.predict(x,return_std=True)[1] for gp in self.gp.models]),axis=1)

    def predict_risk(self,x):
        x=np.atleast_2d(x).astype(float)
        if not np.isfinite(x).all() or x.shape[1]!=5 or (x<0).any() or (x>1).any(): raise ValueError('Risk model requires five normalized in-domain parameters')
        if self.kind=='legal_only': return np.zeros(len(x))
        if self.kind=='gp_uncertainty': return np.searchsorted(self.reference,self._uncertainty(x),side='right')/len(self.reference)
        return self.model.predict_proba(x)[:,1]


def load_risk():
    selection=json.loads((RISK_ROOT/'selection.json').read_text(encoding='utf-8'))
    path=RISK_ROOT/selection['selected']/ 'model.pkl'
    import hashlib
    if hashlib.sha256(path.read_bytes()).hexdigest()!=selection['artifact_sha256'][selection['selected']]:
        raise ValueError('Risk model hash mismatch')
    with path.open('rb') as stream: model=pickle.load(stream)
    return model,selection
