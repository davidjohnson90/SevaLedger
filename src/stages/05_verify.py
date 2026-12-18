"""Screen every locked route. Model routing never changes a rule decision."""
from itertools import combinations

from core.model_router import call_model
from core.rule_engine import evaluate, summarize
from core.schemas import AuditReport, RunContext
from ._pipeline import Stop, locked, stage
from ._checklist import FIELD_TA, LABELS


def conflicting_fields(rules):
    # One flat profile cannot represent two disjoint meanings of e.g. purpose.
    # Different loan bands and size ceilings are independent alternatives.
    conflicts = set()
    for a, b in combinations(rules, 2):
        if a.scheme_id == b.scheme_id or a.field != b.field:
            continue
        if a.operator == b.operator == "in" and set(a.value).isdisjoint(b.value):
            conflicts.update((a.rule_id, b.rule_id))
        if a.operator == b.operator == "eq" and a.value != b.value:
            conflicts.update((a.rule_id, b.rule_id))
    return conflicts


def guidance(verdict, rule):
    if verdict.verdict == "MISSING_DOC":
        missing = verdict.explanation.removeprefix("Missing documents: ").split(", ")
        names = [LABELS.get(doc, ("", doc, doc)) for doc in missing]
        text = ("Obtain the missing documents and update the inventory — "
                + ", ".join(name[1] for name in names)
                + ". பட்டியலில் சேர்க்க வேண்டிய ஆவணங்கள் — " + ", ".join(name[2] for name in names))
    elif verdict.verdict == "NEEDS_INFO":
        field = verdict.explanation.removeprefix("Provide ").rstrip(".")
        label = FIELD_TA.get(field, field)
        if field == "the document inventory":
            label = "கைவசமுள்ள ஆவணங்களின் பட்டியல்"
        text = f"Provide {field.replace('_', ' ')}. உறுதிப்படுத்த வேண்டிய விவரம் — {label}."
    elif verdict.verdict == "FAIL":
        if rule.field == "family_paid_income_tax_last_assessment_year":
            text = ("Check the family's last assessment-year tax records. If the payment is confirmed, "
                    "this exclusion applies. கடந்த மதிப்பீட்டு ஆண்டின் குடும்ப வருமான வரிப் பதிவுகளைச் "
                    "சரிபார்க்கவும். வரி செலுத்தியது உறுதியானால் இந்த விலக்கு பொருந்தும்.")
        elif rule.field == "registered_npo":
            text = ("Confirm NPO registration before seeking provisional donation approval. "
                    "நன்கொடைக்கான தற்காலிக ஒப்புதலைக் கோரும் முன் தொண்டு நிறுவனப் பதிவை உறுதிப்படுத்தவும்.")
        else:
            symbol = {"lt": "<", "lte": "≤", "gte": "≥", "gt": ">", "in": "∈"}.get(rule.operator, "=")
            text = (f"Verify {rule.field.replace('_', ' ')} {symbol} {rule.value} against the original record. "
                    "Correct only inaccurate facts. அசல் பதிவில் சரிபார்த்து பிழைகளை மட்டும் திருத்தவும்.")
    elif verdict.verdict == "CONFLICT":
        text = f"Ask a reviewer to resolve {rule.field} before proceeding."
    else:
        return None
    return f"{text} [{rule.rule_id}]({rule.source_url})"


def audit(context: RunContext) -> AuditReport:
    rules = {r.rule_id: r for r in locked(context)}
    order = [step.rule_id for step in context.plan.steps]
    if len(order) != len(rules) or set(order) != rules.keys():
        raise Stop("ESCALATE_HUMAN", "Verification plan differs from locked evidence.")
    profile = context.understand.profile
    reports = {key: evaluate(key, profile)
               for key in dict.fromkeys(r.scheme_id for r in rules.values())}
    results = {v.rule_id: v for report in reports.values() for v in report.verdicts}
    if results.keys() != rules.keys() or any(results[k].source_url != r.source_url
                                              for k, r in rules.items()):
        raise Stop("ESCALATE_HUMAN", "Rule evidence changed. Rebuild the application.")
    conflicts = call_model(context, stage="05", task="edge_case_audit",
                           local=lambda: conflicting_fields(rules.values()))
    for key in conflicts:
        results[key].verdict = "CONFLICT"
        results[key].explanation = f"Separate route-specific facts needed for {rules[key].field}."
    report = summarize([results[key] for key in order])
    report.route_statuses = {key: summarize(item.verdicts).status for key, item in reports.items()}
    report.passing_routes = [key for key, status in report.route_statuses.items() if status == "SUCCESS"]
    report.remediation_steps = [step for v in report.verdicts
                                if (step := guidance(v, rules[v.rule_id]))]
    return report


@stage("verify")
def run(context: RunContext):
    report = audit(context)
    return report, report.explanation
