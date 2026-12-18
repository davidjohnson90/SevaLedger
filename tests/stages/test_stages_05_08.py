import csv
import hashlib
import json
from importlib import import_module

import pytest

from core import artifacts, model_router
from core.pipeline import run_pipeline, samples
from core.rule_engine import RULES
from stages import prepare_application

verify, refine, package, automate = [import_module("stages." + name) for name in
                                    ("05_verify", "06_refine", "07_package", "08_automate")]


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(artifacts, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(model_router, "LOG", tmp_path / "calls.jsonl")
    monkeypatch.setenv("SEVALEDGER_OFFLINE", "1")


def sample(**options):
    query, facts = samples()["tamil-msme"]
    return run_pipeline(query, run_id="sample", facts=facts, **options)


def test_verification_covers_every_lock():
    ctx = sample()
    assert ctx.status == "SUCCESS"
    assert [v.rule_id for v in ctx.verify.verdicts] == [s.rule_id for s in ctx.plan.steps]
    assert {(v.rule_id, v.source_url) for v in ctx.verify.verdicts} == {
        (c.rule_id, c.source_url) for c in ctx.citations}
    assert [m.reasoning_effort for m in ctx.telemetry] == ["low", "medium", "high", "high"]
    assert ctx.refine.before == ctx.refine.after == ctx.verify


def test_tampered_lock():
    ctx = prepare_application(run_id="test", raw_query="PM Kisan")
    ctx.specify.locked_rule_ids.pop()
    assert verify.run(ctx).status == "ESCALATE_HUMAN"
    assert ctx.verify is None


def test_disjoint_purposes():
    ctx = run_pipeline("Mudra and 12A trust")
    assert ctx.status == "ESCALATE_HUMAN"
    assert len([v for v in ctx.verify.verdicts if v.verdict == "CONFLICT"]) == 3
    assert ctx.refine is None


def test_alternative_band_is_not_a_conflict():
    docs = next(r.required_docs for r in RULES["mudra_shishu"] if r.required_docs)
    ctx = run_pipeline("Mudra loan 50000", facts=dict(micro_enterprise=True,
                       purpose="non_agricultural", documents=docs))
    assert ctx.verify.route_statuses == {"mudra_shishu": "SUCCESS", "mudra_kishore": "FAILURE"}
    assert ctx.verify.passing_routes == ["mudra_shishu"]
    review = refine.review(ctx)
    assert {r.scheme_id for r in review.alternative_eligible_schemes} == {"mudra_shishu"}
    assert review.re_verification_status == "FAIL"
    assert "udyam" not in str(review.remediation_steps).lower()


def test_missing_document_and_corrected_inventory():
    ctx = run_pipeline("Ayushman", facts={"aadhaar_age_years": 70, "documents": []})
    assert ctx.status == "NEEDS_INFO"
    assert ctx.verify.verdicts[-1].verdict == "MISSING_DOC"
    assert "Aadhaar" in ctx.verify.remediation_steps[0]
    assert refine.review(ctx).re_verification_status == "NEEDS_INFO"
    review = refine.review(ctx, {"documents": ["aadhaar"]})
    assert review.before.status == "NEEDS_INFO" and review.after.status == "SUCCESS"
    assert ctx.understand.profile.extracted_fields["documents"] == []
    assert ctx.refine is ctx.package is None


def test_missing_facts():
    ctx = run_pipeline("Ayushman", facts={"documents": ["aadhaar"]})
    assert len(ctx.verify.remediation_steps) == 1
    assert "aadhaar age years" in ctx.verify.remediation_steps[0]
    assert package.run(ctx).package is None


def test_package_hash_and_sources():
    ctx = sample()
    folder = artifacts.folder(ctx)
    audit = (folder / "audit_trail.json").read_bytes()
    assert hashlib.sha256(audit).hexdigest() == ctx.package.audit_trail_hash
    assert json.loads(audit) == ctx.package.action_bundle
    for lang in ("en", "ta"):
        text = (folder / f"checklist.{lang}.md").read_text(encoding="utf-8")
        for citation in ctx.citations:
            assert citation.rule_id in text and citation.source_url in text
    assert "புகைப்படம்" in ctx.package.markdown_summary.ta


def test_package_rejects_changed_recheck():
    ctx = sample().model_copy(update={"package": None, "automate": None})
    ctx.refine.after.verdicts[0].explanation = "changed"
    assert package.run(ctx).status == "ESCALATE_HUMAN"


def test_dry_run_default():
    ctx = sample()
    assert ctx.automate.dry_run and len(ctx.automate.batch_rows) == 10
    for name in ["reminders.json", "screening.csv", "webhook.json"]:
        assert not (artifacts.folder(ctx) / name).exists()


def test_unauthorized():
    ctx = sample(dry_run=False)
    assert ctx.status == "NEEDS_INFO" and ctx.automate is None


def test_exports_repeatable():
    options = dict(dry_run=False, authorize_exports=True, remind_at="2030-06-01T14:30:00+05:30")
    first = sample(**options)
    folder = artifacts.folder(first)
    files = {p.name: p.read_bytes() for p in folder.iterdir()}
    second = sample(**options)
    assert first.automate == second.automate
    assert files == {p.name: p.read_bytes() for p in folder.iterdir()}
    reminder, = json.loads(files["reminders.json"])
    assert reminder["scheduled_at"] == "2030-06-01T09:00:00+00:00"
    assert reminder["idempotency_key"] == json.loads(files["webhook.json"])["idempotency_key"]
    rows = list(csv.DictReader(files["screening.csv"].decode().splitlines()))
    assert len(rows) == 10
    assert json.loads(rows[0]["verdicts"])[0]["source_url"]


def test_invalid_time():
    assert sample(remind_at="tomorrow").status == "NEEDS_INFO"
