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

This scaffold contains no scheme records, stage implementations or API entry point yet. Pytest will report no tests collected (exit code 5) until tests are added under `tests/stages/`.

## Codex Evidence Pack

| Location | Contents |
| --- | --- |
| `evidence/prompts/` | Redacted prompts and template versions |
| `evidence/stage_runs/` | Per-run stage results, explanations, citations and statuses |
| `evidence/model_usage.jsonl` | One JSON line per model call, including model, effort and outcome |

Use the same run ID across related records. Redact Aadhaar, PAN and bank account numbers before writing any evidence. The usage log starts empty.
