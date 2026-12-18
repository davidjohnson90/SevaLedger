"""Shared stage sequencing and evidence checks."""
from functools import wraps

from pydantic import ValidationError

from core.rule_engine import RULES
from core.schemas import Citation, RunContext, SchemeRule

ORDER = ("understand", "specify", "plan", "build", "verify", "refine", "package", "automate")


def stage(name):
    def decorate(fn):
        @wraps(fn)
        def run(context: RunContext) -> RunContext:
            if context.status not in (None, "SUCCESS"):
                return context
            index = ORDER.index(name)
            if any(getattr(context, key) is None for key in ORDER[:index]) or getattr(context, name):
                raise ValueError("Stages must run once in sequence")
            if context.understand and context.understand.ambiguities:
                context.status = "NEEDS_INFO"
                context.explanation = " ".join(context.understand.ambiguities)
                return context
            try:
                context.stage = name
            except ValidationError:
                return context.model_copy(update={"stage": name, "status": "ESCALATE_HUMAN",
                                                  "explanation": "Inconsistent prior evidence."})
            try:
                output, explanation = fn(context)
                if output is not None:
                    setattr(context, name, output)
                context.status = "SUCCESS"
                context.explanation = explanation
                if name == "understand" and output.ambiguities:
                    context.status = "NEEDS_INFO"
                if name == "specify":
                    context.citations = [citation(r) for r in output.candidate_schemes]
                if name == "verify":
                    context.status = output.status
                if name == "refine":
                    context.status = output.after.status
            except Stop as stop:
                context.status, context.explanation = stop.args
            except (RuntimeError, OSError):
                context.status = "FAILURE"
                context.explanation = "Stage could not complete. Check the router and evidence log."
            return context
        return run
    return decorate


class Stop(Exception):
    """A safe status and explanation with no raw applicant text."""


def citation(rule):
    return Citation(rule_id=rule.rule_id, source_url=rule.source_url)


def snapshot(rule):
    return SchemeRule(**rule.model_dump(include=set(SchemeRule.model_fields)))


def applicable(rule, facts):
    return all(condition.matches(facts) is not False for condition in rule.when)


def locked(context):
    """Reject altered or stale locks, including after a JSON round trip."""
    spec = context.specify
    facts = context.understand.profile.extracted_fields
    schemes = {r.scheme_id for r in spec.candidate_schemes}
    rules = [r for key, group in RULES.items() if key in schemes for r in group
             if r.jurisdiction in spec.jurisdictions and applicable(r, facts)]
    if (not rules or [snapshot(r) for r in rules] != spec.candidate_schemes
            or [r.rule_id for r in rules] != spec.locked_rule_ids
            or [citation(r) for r in rules] != context.citations):
        raise Stop("ESCALATE_HUMAN", "The locked scheme evidence needs review.")
    return rules
