# SevaLedger · Codex evidence pack

Generated 2026-12-18 18:12 UTC.

**4 traces** · **2 completed runs** · **24 model attempts** · **94 tests passed**

## Lifecycle coverage

Each row counts traces that reached the stage. A screening failure is a recorded rule outcome, separate from a test failure. Runs stop at the first unsuccessful stage.

| Stage | Reached | Success | Needs info | Human review | Failure |
| --- | ---: | ---: | ---: | ---: | ---: |
| 01 Understand | 4 | 4 | 0 | 0 | 0 |
| 02 Specify | 4 | 4 | 0 | 0 | 0 |
| 03 Plan | 4 | 4 | 0 | 0 | 0 |
| 04 Build | 4 | 4 | 0 | 0 | 0 |
| 05 Verify | 4 | 2 | 0 | 0 | 2 |
| 06 Refine | 2 | 2 | 0 | 0 | 0 |
| 07 Package | 2 | 2 | 0 | 0 | 0 |
| 08 Automate | 2 | 2 | 0 | 0 | 0 |

## Run evidence

| Trace | Last stage | Status | Distinct citations | Audit file |
| --- | --- | --- | ---: | --- |
| [farmer-pm-kisan](stage_runs/farmer-pm-kisan.json) | Verify | FAILURE | 10 | — |
| [ngo-12a-80g](stage_runs/ngo-12a-80g.json) | Verify | FAILURE | 8 | — |
| [run-rbdkkqeovowvwkrjpsyr](stage_runs/run-rbdkkqeovowvwkrjpsyr.json) | Automate | SUCCESS | 8 | [SHA-256 verified](stage_runs/run-rbdkkqeovowvwkrjpsyr/audit_trail.json) · [EN](stage_runs/run-rbdkkqeovowvwkrjpsyr/checklist.en.md) · [தமிழ்](stage_runs/run-rbdkkqeovowvwkrjpsyr/checklist.ta.md) |
| [tamil-msme](stage_runs/tamil-msme.json) | Automate | SUCCESS | 8 | [SHA-256 verified](stage_runs/tamil-msme/audit_trail.json) · [EN](stage_runs/tamil-msme/checklist.en.md) · [தமிழ்](stage_runs/tamil-msme/checklist.ta.md) |

## Model and reasoning effort

The append-only [usage log](model_usage.jsonl) includes retries and repeated runs. A trace retains the latest run for each ID. Local entries represent offline callbacks.

| Model | Effort | Attempts | Share | Successful | Failed |
| --- | --- | ---: | ---: | ---: | ---: |
| local-low | low | 7 | 29.2% | 7 | 0 |
| local-medium | medium | 7 | 29.2% | 7 | 0 |
| local-high | high | 10 | 41.7% | 10 | 0 |

## Test results

Full suite via `python -m pytest` with exit code 0. The pass rate uses passes, failures and errors. Skips and expected outcomes are separate.

| Passed | Failed | Errors | Skipped | Xfailed | Xpassed | Pass rate |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 94 | 0 | 0 | 0 | 0 | 0 | 100.0% |

## Prompt inventory

Files in [prompts](prompts/) — 0. Only file sizes and SHA-256 fingerprints are included to keep raw prompt text and personal data out of this report.

Excluded 0 malformed traces and 0 invalid usage records.
