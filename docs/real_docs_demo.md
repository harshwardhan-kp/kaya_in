# Real PDFs through `foreman.ingest` + `spec_compliance` (switchgear vocabulary, dev pairs)

Spec: Northwestern University Section 26 2413 Switchboards (public PDF). Hand labels: `evals/data/gold.json`. Only labelled items are shown; the system also reports other lines.

## ds_siemens_rapidsbx

| Requirement | System | Label | Match |
|---|---|---|---|
| voltage 480Y/277 or 208Y/120 | comply | comply | yes |
| indoor enclosure Type 1 | deviate | deviate | yes |
| bus material copper | deviate | deviate | yes |
| bus plating silver | unclear | deviate | no |
| warranty six years | unclear | missing | no |
| mimic bus | missing | missing | yes |
| comply with NEMA PB 2 | missing | missing | yes |
| factory certified 30 cycle rating | not found | missing | no |
| communications Modbus/SCADA | missing | missing | yes |

## ds_noark_mxs

| Requirement | System | Label | Match |
|---|---|---|---|
| voltage 480Y/277 or 208Y/120 | comply | comply | yes |
| indoor enclosure Type 1 | comply | comply | yes |
| bus material copper | comply | comply | yes |
| bus plating silver | unclear | deviate | no |
| warranty six years | missing | missing | yes |
| mimic bus | missing | missing | yes |
| comply with NEMA PB 2 | comply | comply | yes |
| factory certified 30 cycle rating | not found | missing | no |
| communications Modbus/SCADA | unclear | unclear | yes |

## ds_modular_ul891

| Requirement | System | Label | Match |
|---|---|---|---|
| voltage 480Y/277 or 208Y/120 | unclear | unclear | yes |
| indoor enclosure Type 1 | comply | comply | yes |
| bus material copper | comply | comply | yes |
| bus plating silver | comply | comply | yes |
| warranty six years | missing | missing | yes |
| mimic bus | missing | missing | yes |
| comply with NEMA PB 2 | missing | comply | no |
| factory certified 30 cycle rating | not found | missing | no |
| communications Modbus/SCADA | missing | unclear | no |

**19 of 27 labelled items agree with the hand label.** Dev pairs, tuned: not a held-out result.
