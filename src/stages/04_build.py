"""Build draft guidance only. Never attach identity numbers or submit forms."""
from collections import defaultdict

from core.schemas import ApplicationPacket, BilingualText, BuildOutput, RunContext
from ._checklist import HEADINGS, LABELS
from ._pipeline import Stop, citation, locked, stage


def packet(scheme, rules, facts):
    heading = HEADINGS.get(scheme, (scheme, scheme))
    en = [heading[0], "Prepare the following documents."]
    ta = [heading[1], "பின்வரும் ஆவணங்களைத் தயார் செய்யவும்."]
    mappings = {}
    for rule in rules:
        if not rule.required_docs:
            continue
        pending = any(c.matches(facts) is None for c in rule.when)
        if pending:
            if [c.field for c in rule.when] != ["address_differs_from_photo_id"]:
                raise Stop("ESCALATE_HUMAN", "The conditional checklist needs review.")
            en.append("Only if the business address differs from the photo ID address")
            ta.append("தொழில் முகவரி புகைப்பட அடையாள அட்டையில் உள்ள முகவரியிலிருந்து மாறுபட்டால் மட்டும்")
        for doc in rule.required_docs:
            if doc not in LABELS:
                raise Stop("ESCALATE_HUMAN", "Document translation needs review.")
            field, english, tamil = LABELS[doc]
            if not pending:
                mappings[field] = doc
            en.append(f"- [ ] {english}")
            ta.append(f"- [ ] {tamil}")
        reference = f"[{rule.rule_id}]({rule.source_url})"
        en.append(reference)
        ta.append(reference)
    if not mappings:
        en[1] = "No checklist is recorded here. Confirm documents on the portal."
        ta[1] = "இங்கு ஆவணப் பட்டியல் இல்லை. இணையதளத்தில் சரிபார்க்கவும்."
    return ApplicationPacket(scheme_id=scheme, field_mappings=mappings,
                             document_checklist=list(mappings.values()),
                             checklist_text=BilingualText(en="\n".join(en), ta="\n".join(ta)),
                             citations=[citation(r) for r in rules])


@stage("build")
def run(context: RunContext):
    rules = {r.rule_id: r for r in locked(context)}
    steps = context.plan.steps
    if len(steps) != len(rules) or {s.rule_id for s in steps} != rules.keys():
        raise Stop("ESCALATE_HUMAN", "The plan does not cover the locked evidence.")
    groups = defaultdict(list)
    for step in steps:
        rule = rules[step.rule_id]
        groups[rule.scheme_id].append(rule)
    facts = context.understand.profile.extracted_fields
    packets = [packet(key, group, facts) for key, group in groups.items()]
    return BuildOutput(packets=packets), "Draft checklists prepared. Eligibility has not been verified."
