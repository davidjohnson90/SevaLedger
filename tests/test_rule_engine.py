import json

import pytest
import yaml

from core.rule_engine import RULES, SCHEMES, evaluate, load_rules
from core.schemas import RuleVerdict, SchemeRule, UserProfile

CASES = json.loads((SCHEMES.parent / "fixtures/scenarios.json").read_text(encoding="utf-8"))


def screen(index, route=None, **changes):
    case = CASES[index]
    profile = UserProfile(**case["profile"])
    profile.extracted_fields.update(changes)
    return evaluate(route or case["scheme_id"], profile)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["scheme_id"])
def test_scenario(case):
    route = case["scheme_id"]
    output = evaluate(route, UserProfile(**case["profile"]))
    assert output.status == case["expected_status"]
    rules = {r.rule_id: r for r in RULES[route]}
    assert output.verdicts
    for verdict in output.verdicts:
        assert isinstance(verdict, RuleVerdict)
        assert isinstance(rules[verdict.rule_id], SchemeRule)
        assert verdict.source_url == rules[verdict.rule_id].source_url


def test_conflicting_income_evidence():
    conflicts = [v for v in screen(3).verdicts if v.verdict == "CONFLICT"]
    assert len({v.source_url for v in conflicts}) == 2
    assert screen(3, annual_family_income_inr=71999).status == "SUCCESS"
    assert screen(3, annual_family_income_inr=72000).status == "ESCALATE_HUMAN"
    assert screen(3, annual_family_income_inr=120000).status == "FAILURE"


@pytest.mark.parametrize("route,limit", [
    ("udyam_small_ceiling", 1000000000), ("udyam_medium_ceiling", 5000000000),
])
def test_udyam_limits(route, limit):
    assert screen(1, route, classification_turnover_inr=limit).status == "SUCCESS"
    assert screen(1, route, classification_turnover_inr=limit + 1).status == "FAILURE"


def test_limits_and_exclusions():
    assert screen(0, family_paid_income_tax_last_assessment_year=False).status == "SUCCESS"
    assert screen(1, classification_turnover_inr=100000001).status == "FAILURE"
    assert screen(4, aadhaar_age_years=69).status == "FAILURE"
    assert screen(5, annual_family_income_inr=250001).status == "FAILURE"
    assert screen(5, category="other").status == "FAILURE"
    assert screen(6, other_solar_panel_subsidy=False).status == "SUCCESS"
    assert screen(9, "ngo_provisional_donation_approval", registered_npo=True).status == "SUCCESS"
    assert screen(9, activities_started=True).status == "FAILURE"


@pytest.mark.parametrize("amount,shishu,kishore", [
    (50000, "SUCCESS", "FAILURE"), (50001, "FAILURE", "SUCCESS"),
    (500000, "FAILURE", "SUCCESS"), (500001, "FAILURE", "FAILURE"),
])
def test_loan_bands(amount, shishu, kishore):
    assert screen(7, loan_amount_inr=amount).status == shishu
    assert screen(7, "mudra_kishore", loan_amount_inr=amount).status == kishore


@pytest.mark.parametrize("sector,limit", [("manufacturing", 1000000), ("service", 500000)])
def test_education(sector, limit):
    facts = dict(sector=sector, passed_class_viii=False, documents=["photo", "project_report"])
    assert screen(2, project_cost_inr=limit, **facts).status == "SUCCESS"
    assert screen(2, project_cost_inr=limit + 1, **facts).status == "FAILURE"


def test_documents():
    assert screen(8).explanation == "Missing documents: business_address_proof"
    assert screen(8, address_differs_from_photo_id=False).status == "SUCCESS"
    assert screen(8, address_differs_from_photo_id=False, annual_turnover_inr=15000001).status == "FAILURE"
    assert screen(4, documents=None).verdicts[-1].verdict == "NEEDS_INFO"
    assert screen(4, documents=[]).verdicts[-1].verdict == "MISSING_DOC"


@pytest.mark.parametrize("value", [None, True, "70", -1, {}])
def test_invalid_facts(value):
    assert screen(4, aadhaar_age_years=value).status == "NEEDS_INFO"


def test_unknown():
    output = screen(4, "unknown")
    assert output.status == "ESCALATE_HUMAN" and not output.verdicts


@pytest.mark.parametrize("bad", [{"operator": "eval"}, {"value": True}, {"source_url": "bad"},
                                 {"unknown": 1}, {"required_docs": ["unexpected"]}])
def test_bad_record(tmp_path, bad):
    row = RULES["udyam_micro"][0].model_dump()
    (tmp_path / "bad.yaml").write_text(yaml.safe_dump([row | bad]), encoding="utf-8")
    with pytest.raises(ValueError):
        load_rules(tmp_path)


def test_duplicate_ids(tmp_path):
    row = RULES["pm_kisan"][0].model_dump()
    for name in ("a.yaml", "b.yml"):
        (tmp_path / name).write_text(yaml.safe_dump([row]), encoding="utf-8")
    with pytest.raises(ValueError):
        load_rules(tmp_path)
