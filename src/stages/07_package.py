"""Produce a bilingual, cited screening record without copying applicant inputs."""
from core import artifacts
from core.schemas import ActionBundle, BilingualText, RunContext
from ._pipeline import Stop, locked, stage
from ._checklist import FIELD_TA


def render(context, rules, tamil):
    title = "விண்ணப்பப் பட்டியல்" if tamil else "Application checklist"
    note = ("பட்டியலிட்ட சோதனைகள் நிறைவேறின. இறுதி ஒப்புதல் அதிகாரிகளிடம் உள்ளது."
            if tamil else "Listed checks passed. The authority makes the final decision.")
    headers = "திட்டம் | சோதனை | முடிவு | ஆதாரம்" if tamil else "Route | Check | Result | Source"
    lines = [f"# {title}", "", note, ""]
    for packet in context.build.packets:
        checklist = packet.checklist_text.ta if tamil else packet.checklist_text.en
        heading, _, body = checklist.partition("\n")
        lines.extend([f"## {heading}", "", body, ""])
    lines.extend([f"| {headers} |", "|---|---|---|---|"])
    for verdict in context.refine.after.verdicts:
        rule = rules[verdict.rule_id]
        result = "நிறைவேறியது" if tamil else verdict.verdict
        if rule.required_docs:
            check = "ஆவணங்கள் உள்ளன" if tamil else "Listed documents present"
        else:
            symbol = {"lt": "<", "lte": "≤", "gte": "≥", "gt": ">", "in": "∈"}.get(rule.operator, "=")
            label = FIELD_TA.get(rule.field, rule.field) if tamil else rule.field.replace("_", " ")
            value = rule.value
            if type(value) is bool:
                value = ("ஆம்" if value else "இல்லை") if tamil else ("yes" if value else "no")
            elif rule.field.endswith("_inr"):
                value = f"₹{value:,}"
            elif isinstance(value, list):
                value = ", ".join(value)
            check = f"{label} {symbol} {value}"
        lines.append(f"| {rule.scheme_id} | {check} | {result} | [{rule.rule_id}]({rule.source_url}) |")
    return "\n".join(lines) + "\n"


@stage("package")
def run(context: RunContext):
    rules = {r.rule_id: r for r in locked(context)}
    refined = context.refine
    if (not refined.after or refined.after.status != "SUCCESS" or refined.before != context.verify
            or refined.after != context.verify or refined.re_verification_status != "PASS"):
        raise Stop("ESCALATE_HUMAN", "Re-verification needs review.")
    summary = BilingualText(en=render(context, rules, False), ta=render(context, rules, True))
    bundle = dict(run_id=context.run_id, audit=refined.model_dump(mode="json"),
                  markdown=summary.model_dump(),
                  packets=context.build.model_dump(mode="json")["packets"],
                  human_checkpoints=context.plan.human_checkpoints,
                  citations=[c.model_dump() for c in context.citations])
    audit = artifacts.encode(bundle)
    directory = artifacts.folder(context)
    artifacts.write(directory / "audit_trail.json", audit)
    artifacts.write(directory / "checklist.en.md", summary.en)
    artifacts.write(directory / "checklist.ta.md", summary.ta)
    return ActionBundle(markdown_summary=summary, action_bundle=bundle,
                        audit_trail_hash=artifacts.digest(audit), citations=context.citations), "Local audit and checklists ready."
