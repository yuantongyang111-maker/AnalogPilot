def render_design_markdown(report):
    lines=['# AnalogPilot verified design report','',f'Status: {report["status"]}',
           f'Result state: {report.get("result_state", "historical_record")}',
           f'Circuit: {report["circuit"]}',f'Condition: {report["conditions"]}',
           f'Measurement protocol: {report["measurement_protocol"]}',
           f'AC points per decade: {report["ac_points_per_decade"]}',
           f'Real calls this workflow: {report["real_calls_this_workflow"]}',
           f'Design origin: {report["optimization_source"]}',
           '',report['pvt_scope'],'','| Metric | SPICE value |','|---|---:|']
    lines += [f'| {key} | {value:.9g} |' for key,value in report['metrics'].items()]
    lines += ['','## Constraint checks','']+[f'- {key}: {value}' for key,value in report['constraint_checks'].items()]
    lines += ['','## Parameters','']+[f'- {key}: {value}' for key,value in report['params'].items()]
    lines += ['','## Sources','']+[f'- {citation}' for citation in report['citations']]
    if report.get('pvt_verifications'):
        lines+=['','## Actual verification conditions','']
        lines += [f'- {row["conditions"]}: {row["result_state"]}; run {row["verification_id"]}' for row in report['pvt_verifications']]
    return '\n'.join(lines)
