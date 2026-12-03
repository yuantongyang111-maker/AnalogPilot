# AnalogPilot verified design report

Status: verified_feasible
Result state: VERIFIED_FEASIBLE
Circuit: amp_smc
Condition: {'process': 'tt', 'voltage': 1.8, 'temperature_c': 27.0}
Measurement protocol: single_condition_v3_400ppd
AC points per decade: 400
Real calls this workflow: 10
Design origin: fresh_numerical_optimizer

All 1 predeclared conditions checked; finite corner verification only, no yield claim

| Metric | SPICE value |
|---|---:|
| gain_db | 108.845 |
| ugbw_hz | 1338450 |
| phase_margin_deg | 89.1727 |
| power_mw | 0.490397031 |
| offset_v | -0.00123208112 |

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
- W_M8: 1.7000000000000002
- L_M8: 1.0
- M_M8: 4
- W_M10: 1.0
- L_M10: 1.0
- M_M10: 8
- W_M11: 1.0
- L_M11: 1.0
- M_M11: 29
- W_M17: 1.0
- L_M17: 1.0
- M_M17: 4
- W_M21: 1.0
- L_M21: 1.0
- M_M21: 4
- W_M23: 1.0
- L_M23: 1.0
- M_M23: 20
- I_Ib: 1.986115808133036e-05
- M_C0: 6

## Sources

- docs/circuit_basics.md:1

## Actual verification conditions

- {'process': 'tt', 'voltage': 1.8, 'temperature_c': 27.0}: VERIFIED_FEASIBLE; run 1c213662fb20_9d822ed3