import json
from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from core.model_router import ModelResult, call_model
from core.schemas import (
    AutomateOutput, ModelTelemetry, PlanOutput, RuleVerdict, RunContext, VerifyOutput,
)


def example():
    citation = dict(rule_id="synthetic", source_url="https://example.invalid")
    bilingual = dict(en="Test", ta="சோதனை")
    return dict(
        run_id="test",
        understand=dict(profile=dict(raw_query="Test", detected_locale="ta-IN")),
        specify=dict(candidate_schemes=[dict(**citation, scheme_id="test",
                                             jurisdiction="test", required_docs=[])],
                     locked_rule_ids=["synthetic"]),
        plan=dict(steps=[dict(order=1, rule_id="synthetic", check="test")],
                  edge_case_checks=[], human_checkpoints=[]),
        build=dict(packets=[dict(scheme_id="test", document_checklist=[],
                                 field_mappings={}, checklist_text=bilingual)]),
        verify=dict(status="SUCCESS", explanation="Test",
                    verdicts=[dict(**citation, verdict="PASS", explanation="Test")]),
        refine=dict(remediation_steps=[], alternative_eligible_schemes=[],
                    re_verification_status="PASS"),
        package=dict(markdown_summary=bilingual, action_bundle={"test": [True]},
                     audit_trail_hash="a" * 64, citations=[citation]),
        automate=dict(follow_up_tasks=[], reminders=[]),
    )


def test_round_trip():
    context = RunContext(**example())
    assert RunContext.model_validate_json(context.model_dump_json()) == context
    assert context.automate.dry_run
    assert context.verify.verdicts[0].source_url == "https://example.invalid"


@pytest.mark.parametrize("case", ["locale", "skip", "source", "locked", "package", "extra"])
def test_invalid_context(case):
    data = example()
    if case == "locale":
        data["understand"]["profile"]["detected_locale"] = "en"
    elif case == "skip":
        del data["plan"]
    elif case == "source":
        data["verify"]["verdicts"][0]["source_url"] += "/"
    elif case == "locked":
        data["specify"]["locked_rule_ids"] = []
    elif case == "package":
        data["package"]["citations"] = []
    else:
        data["unknown"] = True
    with pytest.raises(ValidationError):
        RunContext(**data)


def test_strict_contracts():
    with pytest.raises(ValidationError):
        ModelTelemetry(stage="01", model_name="test", reasoning_effort="low",
                       rationale="test", latency_ms="1", tokens_in=0, tokens_out=0)
    with pytest.raises(ValidationError):
        RuleVerdict(rule_id="test", verdict="PASS", explanation="test")
    with pytest.raises(ValidationError):
        VerifyOutput(status="SUCCESS", explanation="test")
    assert VerifyOutput(status="ESCALATE_HUMAN", explanation="No evidence").verdicts == []
    step = example()["plan"]["steps"][0]
    with pytest.raises(ValidationError):
        PlanOutput(steps=[step, step], edge_case_checks=[], human_checkpoints=[])
    task = dict(idempotency_key="a", description="Test")
    with pytest.raises(ValidationError):
        AutomateOutput(follow_up_tasks=[task, task], reminders=[])


def test_redacted_evidence():
    data = example()
    profile = data["understand"]["profile"]
    profile["raw_query"] = " ".join(["0" * 4] * 3) + " / " + "Z" * 5 + "0" * 4 + "Z"
    profile["extracted_fields"] = {"bank_account": "private", "nested": [int("1" * 14)]}
    context = RunContext(**data)
    safe = context.redacted_dump()["understand"]["profile"]
    assert safe["raw_query"] == "[REDACTED] / [REDACTED]"
    assert safe["extracted_fields"] == {"bank_account": "[REDACTED]", "nested": ["[REDACTED]"]}
    assert context.understand.profile.raw_query == profile["raw_query"]


@pytest.mark.parametrize("task,tier", [("extraction", "low"), ("translation", "medium"),
                                       ("edge_case_audit", "high")])
def test_offline(tmp_path, monkeypatch, task, tier):
    monkeypatch.setenv("SEVALEDGER_OFFLINE", "1")
    monkeypatch.setenv("SEVALEDGER_MODEL_" + tier.upper(), "remote")
    path = tmp_path / "usage.jsonl"
    context = RunContext(run_id="0" * 12)
    assert call_model(context, stage="01", task=task, local=lambda: "private",
                      provider=lambda *_: pytest.fail(), log_path=path) == "private"
    record = json.loads(path.read_text())
    assert record["run_id"] == "[REDACTED]"
    assert record["effort"] == tier == context.telemetry[0].reasoning_effort
    assert datetime.fromisoformat(record["timestamp"]).utcoffset() == timedelta()
    assert "private" not in path.read_text()


def test_retry_and_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("SEVALEDGER_OFFLINE", "0")
    monkeypatch.setenv("SEVALEDGER_MODEL_HIGH", "configured")
    path = tmp_path / "usage.jsonl"
    context = RunContext(run_id="test")

    def provider(model, effort):
        if not context.telemetry:
            raise ValueError("private")
        return ModelResult((model, effort), 2, 3)

    args = dict(stage="05", task="rule_conflict_analysis", log_path=path)
    assert call_model(context, **args, provider=provider, retries=1,
                      local=lambda: None) == ("configured", "high")
    with pytest.raises(RuntimeError, match="Model call failed"):
        call_model(context, **args, local=lambda: int("private"))
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert [r["outcome"] for r in records] == ["failure", "success", "failure"]
    assert context.telemetry[1].tokens_out == 3
    assert "private" not in path.read_text()
