"""Plan only. Thresholds and applicability come from the locked catalogue."""
from core.rule_engine import COMPARISONS
from core.schemas import PlanStep, RunContext, VerificationPlan
from ._pipeline import Stop, locked, stage


def priority(rule):
    if rule.operator in COMPARISONS:
        return 0
    return 2 if rule.operator == "has_doc" else 1


@stage("plan")
def run(context: RunContext):
    rules = sorted(locked(context), key=priority)
    facts = context.understand.profile.extracted_fields
    steps, edges, checkpoints = [], [], []
    limits = {}
    for index, rule in enumerate(rules, 1):
        check = f"{rule.field} {rule.operator} {rule.value}"
        if rule.when:
            conditions = " and ".join(f"{c.field} {c.operator} {c.value}" for c in rule.when)
            edges.append(f"{rule.rule_id} applies if {conditions}")
        if rule.operator in COMPARISONS:
            key = (rule.scheme_id, rule.field, rule.operator)
            previous = limits.setdefault(key, rule)
            if previous.value != rule.value:
                edges.append(f"Compare {previous.rule_id} and {rule.rule_id}")
                if previous.matches(facts) != rule.matches(facts):
                    raise Stop("ESCALATE_HUMAN", "Income sources disagree. வருமான விதிகள் முரண்படுகின்றன.")
        if rule.required_docs:
            check = "has_doc " + ", ".join(rule.required_docs)
            checkpoints.append(f"{rule.rule_id} — Verify applicable documents against originals or portal records.")
        elif rule.field == "ekyc_complete":
            checkpoints.append(f"{rule.rule_id} — Confirm eKYC on the official portal.")
        steps.append(PlanStep(order=index, rule_id=rule.rule_id, check=check))
    return VerificationPlan(steps=steps, edge_case_checks=edges,
                            human_checkpoints=checkpoints), "Verification checks ordered."
