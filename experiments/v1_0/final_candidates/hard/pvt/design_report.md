# AnalogPilot verified design report

Status: verification_failed
Result state: VERIFIED_INFEASIBLE
Circuit: amp_smc
Condition: {'process': 'tt', 'voltage': 1.8, 'temperature_c': 27.0}
Measurement protocol: single_condition_v3_400ppd
AC points per decade: 400
Real calls this workflow: 8
Design origin: verified_manual_candidate_not_optimized

All 8 predeclared conditions checked; finite corner verification only, no yield claim

| Metric | SPICE value |
|---|---:|
| gain_db | 125.296 |
| ugbw_hz | 2048100 |
| phase_margin_deg | 86.6494 |
| power_mw | 0.150792555 |
| offset_v | -0.000385647442 |

## Constraint checks

- gain_db: True
- ugbw_hz: False
- phase_margin_deg: True
- offset_v: True
- power_mw: True

## Parameters

- W_M0: 1.0
- L_M0: 1.0
- M_M0: 16
- W_M8: 0.8
- L_M8: 1.0
- M_M8: 4
- W_M10: 1.0
- L_M10: 1.0
- M_M10: 8
- W_M11: 1.0
- L_M11: 1.0
- M_M11: 43
- W_M17: 1.0
- L_M17: 1.0
- M_M17: 4
- W_M21: 1.0
- L_M21: 1.0
- M_M21: 4
- W_M23: 1.0
- L_M23: 1.0
- M_M23: 20
- I_Ib: 5.247027561999858e-06
- M_C0: 2

## Sources


## Actual verification conditions

- {'process': 'tt', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 3f7ddefeb82e_ec22b43f
- {'process': 'tt', 'voltage': 1.62, 'temperature_c': 27.0}: VERIFIED_INFEASIBLE; run 77bfcb16dbeb_d14b200a
- {'process': 'tt', 'voltage': 1.95, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run efe8b34a002c_769cd244
- {'process': 'tt', 'voltage': 1.8, 'temperature_c': 85.0}: VERIFIED_INFEASIBLE; run 98ef056c7c63_5bd449f7
- {'process': 'ss', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_INFEASIBLE; run ad2939ef9733_3c05e940
- {'process': 'ff', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 10c7a9a9e9ed_faa0f2b9
- {'process': 'ss', 'voltage': 1.62, 'temperature_c': 85.0}: VERIFIED_INFEASIBLE; run 5cea522f5524_539df93a
- {'process': 'ff', 'voltage': 1.95, 'temperature_c': -40.0}: VERIFIED_FEASIBLE; run fe00d44c1af2_16334d0c