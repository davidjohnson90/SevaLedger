# SevaLedger agent guide

## Mission

Help Indian citizens and micro, small and medium enterprises (MSMEs) understand welfare schemes and navigate applications and compliance. Explain decisions in English and Tamil. Keep translations separate from rule logic so Hindi and Malayalam can be added without changing decisions.

## Zero-Hallucination Rule

Never invent scheme rules, income thresholds, deadlines or legal eligibility. Use only records in `data/schemes/`. Every verdict must cite the exact `rule_id` and `source_url` from each supporting record. Preserve citations in translations and downstream outputs.

Return `NEEDS_INFO` for missing inputs and ask only for the missing facts. Return `ESCALATE_HUMAN` for unclear, conflicting or unverifiable rules. If evidence is absent or incomplete, issue only a status and explanation. Never fabricate citations or issue an uncited verdict.

## Privacy Rule

Redact Aadhaar, PAN and bank account numbers before writing any logs or artifacts, including prompts, traces, exceptions, fixtures and test reports. If redaction cannot be assured, omit the content. Use synthetic test data.

## Strict pipeline contract

Implement these modules under `src/stages/` in order. Each exposes `run(context)` and returns updated context with stage, status, result, explanation and citations. Preserve prior evidence. Advance only on success. Stop on either unresolved status or failure. Never skip stages.

| Module | Responsibility |
| --- | --- |
| 01_understand.py | Identify the request and language |
| 02_extract.py | Capture supplied facts without guessing |
| 03_match.py | Retrieve candidate schemes and source records |
| 04_evaluate.py | Apply documented rules to facts deterministically |
| 05_explain.py | Explain the verdict with citations |
| 06_prepare.py | Prepare a sourced checklist and draft |
| 07_track.py | Track confirmed progress and sourced deadlines |
| 08_automate.py | Execute only explicitly authorized actions and record outcomes |

## Model & Reasoning-Effort Discipline

Route routine extraction and formatting to low-effort models, balanced tasks such as multilingual synthesis to medium-effort models, and rule conflict analysis, edge-case audits and architecture to high-effort models. Models cannot override rule evaluation.

Log every model call, including failures and retries, to `evidence/model_usage.jsonl`. Append one redacted JSON object per call with UTC timestamp, run ID, stage, task, model, effort and outcome. Exclude raw inputs and outputs.

## Testing

Every stage requires unit tests in `tests/stages/` covering a happy path and at least one edge or failure case. Run the full `pytest` suite and require a passing result before committing.
