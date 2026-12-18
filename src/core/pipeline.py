"""Run with python -m src.core.pipeline from a source checkout."""
import argparse
from importlib import import_module
import json
from pathlib import Path
import secrets
import string
import sys

if __package__ == "src.core":
    # The application packages are rooted at src, including in editable installs.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import artifacts
from core.rule_engine import RULES, SCHEMES
from core.schemas import RunContext
from stages._pipeline import ORDER


def samples():
    cases = json.loads((SCHEMES.parent / "fixtures/scenarios.json").read_text(encoding="utf-8"))
    by_route = {case["scheme_id"]: case["profile"] for case in cases}
    return {
        "tamil-msme": ("என் உணவுக் கடைக்கு FSSAI பதிவு மற்றும் MSME வகைப்பாடு வேண்டும்.",
                       {"annual_turnover_inr": 800000, "classification_turnover_inr": 800000,
                        "plant_equipment_investment_inr": 200000,
                        "address_differs_from_photo_id": False,
                        "documents": ["photo", "government_photo_id"]}),
        "farmer-pm-kisan": (by_route["pm_kisan"]["raw_query"], by_route["pm_kisan"]["extracted_fields"]),
        "ngo-12a-80g": ("Our charitable trust needs 12A and 80G readiness checks.",
                        {**by_route["ngo_provisional_registration"]["extracted_fields"],
                         "registered_npo": False}),
    }


def merge_facts(output, supplied):
    fields = output.profile.extracted_fields
    allowed = {field for group in RULES.values() for rule in group
               for field in [rule.field, *(guard.field for guard in rule.when)]}
    for key, value in supplied.items():
        if key not in allowed:
            continue
        if key in fields and (type(fields[key]) is not type(value) or fields[key] != value):
            output.ambiguities.append(f"Confirm {key}.")
        else:
            fields[key] = value


def snapshot(context):
    result = context.result
    if context.stage == "understand" and result:
        # Only persist normalized facts. Omit free text and arbitrary supplied strings.
        output = result.redacted_dump()
        profile = output["profile"]
        profile.pop("raw_query")
        fields = profile["extracted_fields"]
        for key, value in context.understand.profile.extracted_fields.items():
            if key == "documents":
                known = {d for group in RULES.values() for r in group for d in r.required_docs}
                fields[key] = [d for d in value if isinstance(d, str) and d in known] if isinstance(value, list) else None
            elif isinstance(value, (dict, str, list)) and key not in ("topics", "mentioned_documents"):
                fields[key] = "[omitted]"
    else:
        # Subsequent outputs contain only catalogue data or generated metadata.
        # Regex filtering here would corrupt official URLs and audit digests.
        output = result.model_dump(mode="json") if result else None
    return dict(stage=context.stage, status=context.status, explanation=context.explanation,
                result=output, citations=[c.model_dump() for c in context.citations])


def iter_pipeline(raw_query: str, *, run_id=None, facts=None, dry_run=True,
                  authorize_exports=False, remind_at=None):
    """Yield the live context and a detached evidence snapshot after each stage."""
    run_id = artifacts.validate_id(run_id or "run-" + "".join(
        secrets.choice(string.ascii_lowercase) for _ in range(20)))
    path = artifacts.RUNS / f"{run_id}.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if previous and previous["stages"][-1]["stage"] == "automate":
        prior = previous["stages"][-1]["result"]
        if prior and not remind_at:
            remind_at = prior["reminders"][0]
    context = RunContext(run_id=run_id, raw_query=raw_query, dry_run=dry_run,
                         authorize_exports=authorize_exports, remind_at=remind_at)
    trace = dict(run_id=run_id, dry_run=dry_run, stages=[])
    for number, name in enumerate(ORDER, 1):
        calls = len(context.telemetry)
        module = import_module(f"stages.{number:02d}_{name}")
        try:
            context = module.run(context)
            if name == "understand" and context.understand and facts:
                merge_facts(context.understand, facts)
                if context.understand.ambiguities:
                    context.status = "NEEDS_INFO"
                    context.explanation = " ".join(context.understand.ambiguities)
        except (ValueError, OSError, TypeError):
            context.status = "FAILURE"
            context.explanation = "Stage failed validation or could not write evidence."
        trace["stages"].append(snapshot(context))
        trace["stages"][-1]["calls"] = [t.model_dump() for t in context.telemetry[calls:]]
        if previous and number == 1:
            original = previous["stages"][0]
            if any(original[k] != trace["stages"][0][k] for k in ("status", "result")):
                raise ValueError("Use a new run ID for changed inputs.")
        trace.update(status=context.status, telemetry=[t.model_dump() for t in context.telemetry])
        artifacts.write(path, artifacts.encode(trace))
        yield context, trace["stages"][-1]
        if context.status != "SUCCESS":
            break


def run_pipeline(raw_query: str, *, run_id=None, facts=None, dry_run=True,
                 authorize_exports=False, remind_at=None) -> RunContext:
    for context, _ in iter_pipeline(raw_query, run_id=run_id, facts=facts, dry_run=dry_run,
                                    authorize_exports=authorize_exports, remind_at=remind_at):
        pass
    return context


def main():
    parser = argparse.ArgumentParser(description="Screen stated facts against local scheme records.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--query", help="Query without identifiers, or - to read standard input")
    source.add_argument("--sample", choices=tuple(samples()))
    parser.add_argument("--facts-file", type=Path, help="JSON object of confirmed facts and document names")
    parser.add_argument("--run-id")
    parser.add_argument("--remind-at", help="ISO timestamp with UTC offset")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Preview automation (default)")
    mode.add_argument("--execute", action="store_true", help="Authorize local reminder, CSV and webhook files only")
    args = parser.parse_args()
    try:
        if args.sample:
            query, facts = samples()[args.sample]
        else:
            query, facts = (sys.stdin.read() if args.query == "-" else args.query), {}
        if args.facts_file:
            supplied = json.loads(args.facts_file.read_text(encoding="utf-8"))
            if not isinstance(supplied, dict):
                raise ValueError
            facts.update(supplied)
        result = run_pipeline(query, run_id=args.run_id, facts=facts, dry_run=not args.execute,
                              authorize_exports=args.execute, remind_at=args.remind_at)
    except (ValueError, OSError):
        parser.error("Check run ID, facts file and permissions.")
    print(result.run_id, result.stage, result.status)
    return int(result.status == "FAILURE" and result.verify is None)


if __name__ == "__main__":
    raise SystemExit(main())
