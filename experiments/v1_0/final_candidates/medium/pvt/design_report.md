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
| gain_db | 127.496 |
| ugbw_hz | 1712210 |
| phase_margin_deg | 86.9854 |
| power_mw | 0.137473093 |
| offset_v | -0.000286582819 |

## Constraint checks

- gain_db: False
- ugbw_hz: False
- phase_margin_deg: False
- offset_v: False
- power_mw: False

## Parameters

- W_M0: 1.0
- L_M0: 1.0
- M_M0: 16
- W_M8: 1.3
- L_M8: 1.0
- M_M8: 4
- W_M10: 1.0
- L_M10: 1.0
- M_M10: 8
- W_M11: 1.0
- L_M11: 1.0
- M_M11: 34
- W_M17: 1.0
- L_M17: 1.0
- M_M17: 4
- W_M21: 1.0
- L_M21: 1.0
- M_M21: 4
- W_M23: 1.0
- L_M23: 1.0
- M_M23: 10
- I_Ib: 5.147230653092265e-06
- M_C0: 3

## Sources


## Actual verification conditions

- {'process': 'tt', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 50fb0557408a_39895c28
- {'process': 'tt', 'voltage': 1.62, 'temperature_c': 27.0}: INVALID_OR_AMBIGUOUS; run af93226816d1_aee91a21
- {'process': 'tt', 'voltage': 1.95, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 5f7a9fead4e2_0650b8ae
- {'process': 'tt', 'voltage': 1.8, 'temperature_c': 85.0}: VERIFIED_FEASIBLE; run 0490d7249f20_acfddd9d
- {'process': 'ss', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 3ac8dd0aaa93_9103eb0d
- {'process': 'ff', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 8dfae2623bb9_294dd250
- {'process': 'ss', 'voltage': 1.62, 'temperature_c': 85.0}: VERIFIED_INFEASIBLE; run ce3c692830ca_389cacc4
- {'process': 'ff', 'voltage': 1.95, 'temperature_c': -40.0}: VERIFIED_FEASIBLE; run d49b9809a302_4f2afc72