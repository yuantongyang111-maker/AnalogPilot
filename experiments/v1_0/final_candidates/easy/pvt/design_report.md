# AnalogPilot verified design report

Status: verification_failed
Result state: INVALID_OR_AMBIGUOUS
Circuit: amp_smc
Condition: {'process': 'tt', 'voltage': 1.8, 'temperature_c': 27.0}
Measurement protocol: single_condition_v3_400ppd
AC points per decade: 400
Real calls this workflow: 8
Design origin: verified_manual_candidate_not_optimized

All 8 predeclared conditions checked; finite corner verification only, no yield claim

| Metric | SPICE value |
|---|---:|
| gain_db | 130.294 |
| ugbw_hz | 1036100 |
| phase_margin_deg | 88.005 |
| power_mw | 0.125728255 |
| offset_v | -0.000234460498 |

## Constraint checks

- gain_db: False
- ugbw_hz: False
- phase_margin_deg: False
- offset_v: False

## Parameters

- W_M0: 1.0
- L_M0: 1.0
- M_M0: 16
- W_M8: 2.1
- L_M8: 1.0
- M_M8: 4
- W_M10: 1.0
- L_M10: 1.0
- M_M10: 8
- W_M11: 1.0
- L_M11: 1.0
- M_M11: 24
- W_M17: 1.0
- L_M17: 1.0
- M_M17: 4
- W_M21: 1.0
- L_M21: 1.0
- M_M21: 4
- W_M23: 1.0
- L_M23: 1.0
- M_M23: 22
- I_Ib: 5.1193125685676935e-06
- M_C0: 6

## Sources


## Actual verification conditions

- {'process': 'tt', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run c02390eb954d_e1395eb8
- {'process': 'tt', 'voltage': 1.62, 'temperature_c': 27.0}: INVALID_OR_AMBIGUOUS; run a1f2319cdcab_eed67bde
- {'process': 'tt', 'voltage': 1.95, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 97d225faa7af_53735fea
- {'process': 'tt', 'voltage': 1.8, 'temperature_c': 85.0}: VERIFIED_INFEASIBLE; run a27f441be661_226524f8
- {'process': 'ss', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_INFEASIBLE; run 9275e842a410_f1f0e24e
- {'process': 'ff', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 17a34c875d26_51151009
- {'process': 'ss', 'voltage': 1.62, 'temperature_c': 85.0}: INVALID_OR_AMBIGUOUS; run 53580252da3c_56bf2d6b
- {'process': 'ff', 'voltage': 1.95, 'temperature_c': -40.0}: VERIFIED_FEASIBLE; run 2b222189940e_63e04761