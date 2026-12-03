"""Versioned, evidence-gated prediction profiles; never issue real verification."""
import hashlib
import json
from pathlib import Path
import pickle
import numpy as np
from analogpilot.circuits.registry import PROJECT_ROOT
from analogpilot.optimization.search import SizingDomain
from analogpilot.verification import DesignSpecification
from .models import TARGETS


def predict_profile(params=None,profile='recommended',conditions=None):
    conditions=conditions or {'process':'tt','voltage':1.8,'temperature_c':27}
    if conditions!={'process':'tt','voltage':1.8,'temperature_c':27}:
        raise ValueError('Prediction profile is limited to TT/1.8V/27C')
    manifest=json.loads((PROJECT_ROOT/'configs/surrogate_profiles_v2.json').read_text(encoding='utf-8'))
    profile=manifest['recommended'] if profile=='recommended' else profile
    if profile not in manifest['profiles']:raise ValueError('Unknown saved prediction profile')
    metadata=manifest['profiles'][profile];path=(PROJECT_ROOT/metadata['artifact']).resolve()
    if not path.is_relative_to(PROJECT_ROOT):raise ValueError('Profile artifact outside asset checkout')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=metadata['sha256']:raise ValueError('Prediction artifact hash mismatch')
    if profile=='targetwise_v2':
        evidence=PROJECT_ROOT/metadata['evidence']
        if hashlib.sha256(evidence.read_bytes()).hexdigest()!=metadata['evidence_sha256']:raise ValueError('Prediction approval evidence hash mismatch')
        if not json.loads(evidence.read_text(encoding='utf-8'))['promotion_eligible']:raise ValueError('Profile has not passed frozen prospective gates')
    domain=SizingDomain();params=domain.spec.validate(params or {})
    if any(params[k]!=v for k,v in domain.initial.items() if k not in domain.names):raise ValueError('Fixed training-domain parameter changed')
    x=domain.encode(params)
    if (x<-1e-10).any() or (x>1+1e-10).any():raise ValueError('Outside saved model design domain')
    with path.open('rb') as stream:artifact=pickle.load(stream)
    if (artifact.get('measurement_protocol')!='single_condition_v3_400ppd'
        or artifact.get('features')!=domain.names or artifact.get('domain')!=domain.bounds):
        raise ValueError('Profile topology/domain/measurement metadata mismatch')
    model=artifact['model'];point,lo,hi=model.predict([np.clip(x,0,1)],True)
    if not all(np.isfinite(a).all() for a in (point,lo,hi)):raise ValueError('Nonfinite model prediction')
    metrics=dict(zip(TARGETS,map(float,point[0])));checks=DesignSpecification().check_metrics(metrics)
    return {'status':'predicted','profile':profile,'source':'surrogate','verified_by_spice':False,'requires_spice':True,
      'measurement_validity_known':False,'params':params,'conditions':conditions,'metrics':metrics,
      'interval_low':dict(zip(TARGETS,map(float,lo[0]))),'interval_high':dict(zip(TARGETS,map(float,hi[0]))),
      'interval_scope':metadata['interval_scope'],'point_numeric_constraint_checks':checks,
      'constraint_scope':'Numeric prediction only, not actual feasibility or measurement acceptance',
      'model_sha256':metadata['sha256'],'model_metadata':metadata}
