import json
from importlib import import_module

import pytest

from core import model_router
from core.rule_engine import RULES
from core.schemas import RunContext, VerificationPlan
from stages import prepare_application

STAGES = [import_module("stages." + name).run for name in
          ("01_understand", "02_specify", "03_plan", "04_build")]


@pytest.fixture(autouse=True)
def offline(tmp_path, monkeypatch):
    monkeypatch.setenv("SEVALEDGER_OFFLINE", "1")
    monkeypatch.setattr(model_router, "LOG", tmp_path / "calls.jsonl")


def pipeline(query, count=4):
    context = RunContext(run_id="synthetic", raw_query=query)
    for run in STAGES[:count]:
        context = run(context)
    return context


def test_understand_private_fields():
    secrets = [" ".join(["0" * 4] * 3), "Z" * 5 + "0" * 4 + "Z", "1" * 15]
    context = pipeline("PM Kisan farmer age 42. " + " / ".join(secrets), 1)
    profile = context.result.profile
    assert profile.detected_locale == "en-IN"
    assert profile.extracted_fields["age_years"] == 42
    assert profile.raw_query.count("[REDACTED]") == 3
    assert all(secret not in context.model_dump_json() for secret in secrets)
    assert "farmer" not in model_router.LOG.read_text()


def test_understand_tamil():
    output = pipeline("எனக்கு பட்டா இருக்கு. ரேஷன் கார்டு இல்லை. குடும்ப ஆண்டு வருமானம் ரூ. 65,000", 1)
    profile = output.understand.profile
    assert profile.detected_locale == "ta-IN"
    assert profile.extracted_fields["annual_family_income_inr"] == 65000
    assert "land_record_details" in profile.extracted_fields["mentioned_documents"]
    assert profile.extracted_fields["has_land_record_details"] is True
    assert profile.extracted_fields["has_family_card"] is False
    assert "documents" not in profile.extracted_fields
    assert "landholding_farmer_family" not in profile.extracted_fields


@pytest.mark.parametrize("query", ["கடை இருக்கு உதவி வேணும்", "சோலார் வருமானம் 20000", "என்ன செய்யலாம்?"])
def test_ambiguous_tamil_stops_every_stage(query):
    context = pipeline(query)
    assert context.stage == "understand" and context.status == "NEEDS_INFO"
    assert context.understand.ambiguities
    assert context.specify is context.plan is context.build is None
    assert len(context.telemetry) == 1


def test_specify_scope_and_router():
    context = pipeline("Tamil Nadu CMCHIS and PM Kisan", 2)
    assert context.status == "SUCCESS"
    assert {r.jurisdiction for r in context.specify.candidate_schemes} == {"IN", "IN-TN"}
    assert set(context.specify.locked_rule_ids) == {c.rule_id for c in context.citations}
    assert [t.reasoning_effort for t in context.telemetry] == ["low", "medium"]
    assert [json.loads(line)["effort"] for line in model_router.LOG.read_text().splitlines()] == ["low", "medium"]


@pytest.mark.parametrize("query", ["தமிழ்நாடு கல்வி உதவித்தொகை", "Kerala CMCHIS"])
def test_specify_no_local_record(query):
    context = pipeline(query)
    assert context.stage == "specify" and context.status == "ESCALATE_HUMAN"
    assert context.specify is context.plan is context.build is None


def test_plan_order_and_checkpoints():
    context = pipeline("முத்ரா கடன் 2 லட்சம்", 3)
    assert context.understand.profile.extracted_fields["loan_amount_inr"] == 200000
    assert isinstance(context.plan, VerificationPlan)
    steps = context.plan.steps
    assert steps[0].check.startswith("loan_amount_inr")
    assert steps[-1].check.startswith("has_doc")
    assert context.plan.human_checkpoints
    assert {s.rule_id for s in steps} == set(context.specify.locked_rule_ids)


def test_plan_conflict_preserves_both_sources():
    context = pipeline("காப்பீடு குடும்ப ஆண்டு வருமானம் 90,000")
    assert context.status == "ESCALATE_HUMAN" and context.stage == "plan"
    assert len({c.source_url for c in context.citations}) == 2
    assert context.build is None


def test_build_bilingual_and_roundtrip():
    context = pipeline("என் உணவுக் கடை ஆண்டு விற்பனை 5 லட்சம். அடையாள அட்டையில் முகவரி வேறு", 3)
    assert context.understand.profile.extracted_fields["annual_turnover_inr"] == 500000
    context = STAGES[3](RunContext.model_validate_json(context.model_dump_json()))
    assert context.status == "SUCCESS"
    packet, = context.build.packets
    assert packet.field_mappings["business_address"] == "business_address_proof"
    assert "photo" in packet.document_checklist
    assert "புகைப்படம்" in packet.checklist_text.ta
    assert "Photograph" in packet.checklist_text.en
    for rule in RULES["fssai_basic"]:
        if rule.required_docs:
            for version in (packet.checklist_text.ta, packet.checklist_text.en):
                assert rule.source_url in version and rule.rule_id in version


def test_build_conditional_document():
    packet, = pipeline("FSSAI food shop").build.packets
    assert "business_address_proof" not in packet.document_checklist
    assert "Only if" in packet.checklist_text.en
    context = pipeline("FSSAI address matches my photo ID")
    assert "Only if" not in context.build.packets[0].checklist_text.en
    assert all("different_address" not in key for key in context.specify.locked_rule_ids)


def test_build_rejects_incomplete_plan():
    context = pipeline("சோலார் மானியம்", 3)
    context.plan.steps.pop()
    assert STAGES[3](context).status == "ESCALATE_HUMAN"
    assert context.build is None


@pytest.mark.parametrize("query", ["அறக்கட்டளை", "சோலார்", "பட்டா", "Ayushman", "Udyam", "PMEGP", "Mudra"])
def test_all_supported_packets(query):
    context = pipeline(query)
    assert context.status == "SUCCESS"
    for packet in context.build.packets:
        assert packet.citations
        assert packet.document_checklist == list(packet.field_mappings.values())


def test_no_skipping():
    with pytest.raises(ValueError):
        STAGES[2](RunContext(run_id="test"))


def test_entry_point_keeps_amounts_separate():
    context = prepare_application(run_id="demo", raw_query=(
        "FSSAI food stall. Monthly income Rs. 5000 and annual turnover ₹2.5 lakh."
    ))
    facts = context.understand.profile.extracted_fields
    assert facts["monthly_income_inr"] == 5000
    assert facts["annual_turnover_inr"] == 250000
    assert context.result == context.build and context.stage == "build"


def test_entry_point_stops_at_ambiguity():
    context = prepare_application(run_id="demo", raw_query="எனக்கு கடை இருக்கு")
    assert context.status == "NEEDS_INFO"
    assert len(context.telemetry) == 1
    assert context.specify is None


def test_stale_citation_stops_plan():
    context = pipeline("PM Kisan", 2)
    context.specify.candidate_schemes[0].source_url = "https://example.invalid"
    assert STAGES[2](context).status == "ESCALATE_HUMAN"
    assert context.plan is None
