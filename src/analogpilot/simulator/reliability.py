"""Post-SPICE evidence checks. Never confuse performance limits with execution failure.

The upstream injected transfer's phase-at-unity convention is retained; it is not
a general closed-loop stability proof. Existing experiment files are never edited.
"""
import math
from pathlib import Path
import re
import numpy as np

VERSION='evidence_checks_v1'


def read_operating_point(path):
    text=Path(path).read_text(encoding='utf-8',errors='strict')
    n=int(re.search(r'No\. Variables:\s*(\d+)',text).group(1))
    points=int(re.search(r'No\. Points:\s*(\d+)',text).group(1))
    if points!=1 or 'Flags: real' not in text: raise ValueError('Expected one real OP solution')
    variable_text,value_text=text.split('\nVariables:',1)[1].split('\nValues:',1)
    variables=[line.split()[1].lower() for line in variable_text.splitlines() if line.strip()]
    lines=[line.split() for line in value_text.splitlines() if line.strip()]
    values=[float(lines[0][-1])]+[float(line[0]) for line in lines[1:]]
    if len(variables)!=n or len(values)!=n or len(set(variables))!=n or not np.isfinite(values).all():
        raise ValueError('OP variable count, duplicate names or nonfinite values')
    return dict(zip(variables,values))


def assess_evidence(record,specification=None):
    """Classify A/B/C/D/E using actual output, separately from presimulation risk."""
    run=Path(record['run_dir'])
    result={'version':VERSION,'category':None,'measurement_valid':False,'reasons':[],
            'phase_convention':'upstream injected transfer phase at unity, degrees; not full stability signoff',
            'evidence':{}}
    def done(category,reason):
        result['category']=category
        result['reasons'].append(reason)
        return result
    if record.get('status')=='timeout': return done('D','timeout')
    if record.get('returncode') not in (0,): return done('D','process_failed_or_missing_returncode')
    try:
        log=(run/'ngspice.log').read_text(encoding='utf-8',errors='replace')
    except OSError: return done('D','missing_simulator_log')
    # Recovery aids/warnings alone are not failed convergence.
    fatal_patterns=[r'Timestep too small',r'run simulation\(s\) aborted',r'\b(?:doAnalyses|op):.*(?:failed|no convergence)',
                    r'fatal error',r'no such (?:file|vector)',r'unknown (?:subckt|device)']
    if any(re.search(p,log,re.I) for p in fatal_patterns): return done('D','fatal_or_aborted_simulator_analysis')
    if 'ngspice-' not in log or 'done' not in log.lower(): return done('D','missing_normal_completion_marker')
    temperatures=[float(v) for v in re.findall(r'\bTEMP\s*=\s*([-+\d.eE]+)',log)]
    if not temperatures or any(not math.isclose(t,float(record['conditions']['temperature_c']),abs_tol=1e-6) for t in temperatures):
        return done('C','logged_temperature_differs_from_requested_condition')
    try: op=read_operating_point(run/'operating_point.raw')
    except (OSError,ValueError,AttributeError,IndexError): return done('C','missing_or_invalid_operating_point')
    vdd=float(record['conditions']['voltage'])
    required=['v(vout6)','v(vdddc)','i(vvdddc)']
    if any(k not in op for k in required): return done('C','missing_required_op_variables')
    result['evidence']['op_supply_v']=op['v(vdddc)']
    result['evidence']['op_output_v']=op['v(vout6)']
    if not math.isclose(op['v(vdddc)'],vdd,rel_tol=1e-7,abs_tol=1e-7): return done('C','op_supply_differs_from_requested_condition')
    if not -.05<=op['v(vout6)']<=vdd+.05: return done('E','dc_output_outside_supply_rails_with_50mV_tolerance')
    try:
        curve=np.loadtxt(run/'ac_curve.dat',skiprows=1,ndmin=2)
        if curve.ndim!=2 or curve.shape[1]!=3 or len(curve)<3 or not np.isfinite(curve).all():
            return done('C','invalid_ac_shape_or_nonfinite')
        f,gain,phase=curve.T
        if not (f>0).all() or not (np.diff(f)>0).all(): return done('C','nonpositive_or_nonmonotonic_frequency')
        # Count transitions into/out of exact-zero plateaus only once.
        signs=np.sign(gain)
        nonzero=signs[signs!=0]
        crossings=int(np.sum(nonzero[1:]!=nonzero[:-1]))
        result['evidence']['unity_crossing_count']=crossings
        result['evidence']['phase_wrap_jumps']=int(np.sum(np.abs(np.diff(phase))>180))
        if crossings==0: return done('C','no_unity_gain_crossing_in_swept_range')
        if crossings!=1: return done('C','multiple_unity_crossings_first_phase_not_accepted')
        metrics=record.get('metrics',{})
        needed=['gain_db','ugbw_hz','phase_margin_deg','power_mw','offset_v']
        if any(k not in metrics or not math.isfinite(metrics[k]) for k in needed): return done('C','missing_or_nonfinite_metrics')
        if metrics['power_mw']<=0 or metrics['ugbw_hz']<=0: return done('C','nonpositive_power_or_bandwidth')
        # Independently reproduce ngspice's first-crossing interpolation in frequency.
        exact=np.flatnonzero(gain==0)
        if len(exact):
            crossing_f=float(f[exact[0]]); crossing_phase=float(phase[exact[0]])
        else:
            index=int(np.flatnonzero(np.signbit(gain[1:])!=np.signbit(gain[:-1]))[0])
            ratio=-gain[index]/(gain[index+1]-gain[index])
            crossing_f=float(f[index]+ratio*(f[index+1]-f[index]))
            unwrapped=np.rad2deg(np.unwrap(np.deg2rad(phase)))
            crossing_phase=float(unwrapped[index]+ratio*(unwrapped[index+1]-unwrapped[index]))
        # Phase interpolation is compared modulo360 to avoid +/-180 wrap artifacts.
        phase_error=abs((metrics['phase_margin_deg']-crossing_phase+180)%360-180)
        tests={'gain_matches_ac':abs(metrics['gain_db']-gain[0])<=.01,
          'bandwidth_matches_ac':math.isclose(metrics['ugbw_hz'],crossing_f,rel_tol=5e-4,abs_tol=1.),
          'phase_matches_ac':phase_error<=.05,
          'power_matches_op':math.isclose(metrics['power_mw'],-op['i(vvdddc)']*vdd*1000,rel_tol=1e-6,abs_tol=1e-9),
          'offset_matches_op':math.isclose(metrics['offset_v'],op['v(vout6)']-vdd*.25,rel_tol=1e-6,abs_tol=1e-9)}
        tests={k:bool(v) for k,v in tests.items()}
        result['evidence']['metric_checks']=tests
        result['evidence']['curve_crossing_hz']=crossing_f
        result['evidence']['unwrapped_phase_at_crossing_deg']=crossing_phase
        if not all(tests.values()): return done('C','log_metrics_disagree_with_raw_op_or_ac')
    except (OSError,ValueError,IndexError,KeyError): return done('C','raw_measurement_parse_error')
    result['measurement_valid']=True
    if specification is not None:
        result['constraint_checks']=specification.check_metrics(metrics)
        return done('A' if all(result['constraint_checks'].values()) else 'B','valid_measurements_with_spec_checked')
    return done('VALID_UNASSESSED','valid_measurements_spec_not_assessed')
