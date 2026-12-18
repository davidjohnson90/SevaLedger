# SevaLedger

Indian citizens and small businesses often have to piece together scheme criteria, document requirements and compliance dates from separate notices. A family may struggle to tell which requirement applies to them. A business owner may need to distinguish a confirmed deadline from an estimate.

SevaLedger aims to explain each decision in English and Tamil, show the supporting rule and official source, and identify what still needs clarification. Hindi and Malayalam are planned extensions.

## Planned architecture

```mermaid
flowchart LR
    A[01 Understand] --> B[02 Extract] --> C[03 Match] --> D[04 Evaluate]
    D --> E[05 Explain] --> F[06 Prepare] --> G[07 Track] --> H[08 Automate]
```

The pipeline turns a request into structured facts, matches schemes and checks rules before preparing next steps. Each verdict carries a `rule_id` and `source_url` from `data/schemes/`. Missing facts stop processing with `NEEDS_INFO`. Ambiguous or conflicting rules trigger `ESCALATE_HUMAN`. Automation requires explicit authorization.

The module contract lives in [AGENTS.md](AGENTS.md). Shared logic belongs in `src/core/`, pipeline modules in `src/stages/` and the FastAPI interface in `src/app/`. Use `data/fixtures/` for synthetic examples.

## Quickstart

From the repository root with Python 3.11 or newer, run these commands in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest
```

On macOS or Linux, use `python3` to create the environment and `.venv/bin/python` for the remaining commands.

## Offline rule screening

Run from the repository root after installation. The engine validates the YAML
catalogue on import. Restart after editing records.

```python
import json
from pathlib import Path
from core.rule_engine import evaluate
from core.schemas import UserProfile

case = json.loads(Path("data/fixtures/scenarios.json").read_text(encoding="utf-8"))[0]
result = evaluate(case["scheme_id"], UserProfile(**case["profile"]))
print(result.status)
```

Use structured facts, rupee amounts and document names only. Omit unknown facts.
An empty document list confirms that none are available. The engine ignores the
query text. SUCCESS covers the listed checks only. Official verification and
additional category-specific requirements can still apply.

| Route | Scope |
| --- | --- |
| pm_kisan | Landholding family, exclusion flags, self-registration SOP and eKYC readiness |
| udyam_micro, udyam_small_ceiling, udyam_medium_ceiling | Investment and turnover ceilings. Check in ascending order for the lowest matching size. |
| pmegp_new | Individual new projects, education thresholds and core uploads |
| cmchis | Tamil Nadu income route. The two cited portal pages disagree for some incomes. |
| pmjay_senior | Senior enrolment only |
| post_matric_sc_mh | Maharashtra SC and Navbouddha scholarship |
| pm_surya_ghar | Household installation through the post-commissioning claim |
| mudra_shishu, mudra_kishore | Loan bands and Bank of Baroda document readiness |
| fssai_basic | Turnover screen from April 2026 and registration documents |
| ngo_provisional_registration, ngo_provisional_donation_approval | Form 104 for trusts before activities begin under the Income-tax Act, 2025. Legacy 12A and 80G renewals are outside these routes. |

## Run the pipeline

From the repository root with the environment activated, try the synthetic examples.

```powershell
python -m src.core.pipeline --sample tamil-msme --dry-run
python -m src.core.pipeline --sample farmer-pm-kisan --dry-run
python -m src.core.pipeline --sample ngo-12a-80g --dry-run
```

For a custom run use `--query -` to read standard input and `--facts-file` for a
JSON object of confirmed facts using the field names from the catalogue. Supply
document names only. Keep personal identifiers out of command lines and files.
Use a new opaque `--run-id` for each new application. The default is random.

Each stage writes a snapshot to `evidence/stage_runs/<run_id>.json`. The trace
omits free text. A failed or unresolved audit stops the run. Review the cited
steps and individual route outcomes under the verify result. One passing route
does not override another route's failure. For a comparison without advancing a
stopped run, call `import_module("stages.06_refine").review(context, corrections)`
from Python using `importlib.import_module`. Start a fresh run when corrections
change which rules apply.

After successful rechecking, the run directory contains `audit_trail.json` and
the English and Tamil Markdown checklists. Dry runs preview the final automation
in the trace. Use `--execute` to write local `reminders.json`, `screening.csv` and
`webhook.json`. The CSV screens the ten synthetic fixtures independently.
No messages or HTTP requests are sent. Set `--remind-at` to an ISO timestamp with
a UTC offset. The default personal follow-up is at 09:00 UTC seven calendar
days later. This is unrelated to government deadlines.

## Codex Evidence Pack

| Location | Contents |
| --- | --- |
| `evidence/prompts/` | Redacted prompts and template versions |
| `evidence/stage_runs/` | Per-run stage results, explanations, citations and statuses |
| `evidence/model_usage.jsonl` | One JSON line per model call, including model, effort and outcome |

Use the same run ID across related records. Redact Aadhaar, PAN and bank account numbers before writing any evidence. The usage log starts empty.
