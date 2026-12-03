"""Canonical product states, while keeping historical lowercase API aliases."""
def result_state(record,specification):
    if record.get('status')=='predicted': return 'PREDICTED_FEASIBLE' if all(specification.check_metrics(record.get('metrics',{})).values()) else 'PREDICTED_INFEASIBLE'
    assessment=record.get('reliability',{})
    if record.get('status') in ('timeout','failed') or assessment.get('category')=='D': return 'SIMULATION_FAILED'
    if record.get('status')!='ok' or assessment.get('category') in ('C','E'): return 'INVALID_OR_AMBIGUOUS'
    return 'VERIFIED_FEASIBLE' if specification.is_feasible(record) else 'VERIFIED_INFEASIBLE'
