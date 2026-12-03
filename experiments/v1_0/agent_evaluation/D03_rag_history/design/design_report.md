# AnalogPilot verified design report

Status: verified_feasible
Result state: VERIFIED_FEASIBLE
Circuit: amp_smc
Condition: {'process': 'tt', 'voltage': 1.8, 'temperature_c': 27.0}
Measurement protocol: single_condition_v3_400ppd
AC points per decade: 400
Real calls this workflow: 1
Design origin: retrieved_real_design_history

All 1 predeclared conditions checked; finite corner verification only, no yield claim

| Metric | SPICE value |
|---|---:|
| gain_db | 128.804 |
| ugbw_hz | 2169970 |
| phase_margin_deg | 87.1001 |
| power_mw | 0.209480143 |
| offset_v | -0.000258052371 |

## Constraint checks

- gain_db: True
- ugbw_hz: True
- phase_margin_deg: True
- offset_v: True
- power_mw: True

## Parameters

- W_M0: 1.0
- L_M0: 1.0
- M_M0: 16
- W_M8: 2.9000000000000004
- L_M8: 1.0
- M_M8: 4
- W_M10: 1.0
- L_M10: 1.0
- M_M10: 8
- W_M11: 1.0
- L_M11: 1.0
- M_M11: 42
- W_M17: 1.0
- L_M17: 1.0
- M_M17: 4
- W_M21: 1.0
- L_M21: 1.0
- M_M21: 4
- W_M23: 1.0
- L_M23: 1.0
- M_M23: 19
- I_Ib: 7.3370447568595415e-06
- M_C0: 4

## Sources

- docs/circuit_basics.md:17
- docs/algorithm_design.md:1
- docs/circuit_basics.md:1
- knowledge/eda_reference_v1.md:1

## Actual verification conditions

- {'process': 'tt', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 94cf2838d5c5_10237118