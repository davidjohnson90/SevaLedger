"""Generate local exports only. This module never contacts a webhook or portal."""
import csv
import io
import json
from datetime import datetime, timedelta, timezone

from core import artifacts
from core.rule_engine import SCHEMES, evaluate
from core.schemas import AutomateOutput, FollowUpTask, RunContext, UserProfile
from ._pipeline import Stop, locked, stage


def batch():
    cases = json.loads((SCHEMES.parent / "fixtures/scenarios.json").read_text(encoding="utf-8"))
    rows = []
    for index, case in enumerate(cases, 1):
        report = evaluate(case["scheme_id"], UserProfile.model_validate(case["profile"]))
        rows.append(dict(case=index, route=case["scheme_id"], status=report.status,
                         verdicts=[v.model_dump() for v in report.verdicts]))
    return rows


def csv_text(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=["case", "route", "status", "verdicts"])
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, "verdicts": json.dumps(row["verdicts"], ensure_ascii=False)})
    return stream.getvalue()


@stage("automate")
def run(context: RunContext):
    if not context.dry_run and not context.authorize_exports:
        raise Stop("NEEDS_INFO", "Authorize local exports or select dry-run mode.")
    locked(context)
    package = context.package
    directory = artifacts.folder(context)
    checksum = artifacts.digest(artifacts.encode(package.action_bundle))
    if checksum != package.audit_trail_hash:
        raise Stop("ESCALATE_HUMAN", "Audit digest mismatch.")
    if context.remind_at:
        try:
            when = datetime.fromisoformat(context.remind_at)
            if when.tzinfo is None:
                raise ValueError
        except ValueError:
            raise Stop("NEEDS_INFO", "Provide an ISO reminder time with a UTC offset.") from None
    else:
        when = (datetime.now(timezone.utc) + timedelta(days=7)).replace(hour=9, minute=0, second=0, microsecond=0)
    scheduled = when.astimezone(timezone.utc).isoformat()
    key = artifacts.digest(f"{context.run_id}:{checksum}:{scheduled}")
    task = FollowUpTask(idempotency_key=key, description="Review application progress. This is a personal reminder.")
    reminders = [{**task.model_dump(), "scheduled_at": scheduled}]
    payload = dict(event="screening.completed", idempotency_key=key, audit_sha256=checksum,
                   run_id=context.run_id, routes=context.verify.route_statuses,
                   citations=[c.model_dump() for c in context.citations])
    rows = batch()
    path = directory / "screening.csv"
    if not context.dry_run:
        artifacts.write(directory / "reminders.json", artifacts.encode(reminders))
        artifacts.write(path, csv_text(rows))
        artifacts.write(directory / "webhook.json", artifacts.encode(payload))
    result = AutomateOutput(follow_up_tasks=[task], reminders=[scheduled], payload=payload,
                            batch_rows=rows, dry_run=context.dry_run,
                            batch_csv_export_path=None if context.dry_run else str(path))
    return result, "Preview only." if context.dry_run else "Local exports written. No messages sent."
