"""Recheck only supplied evidence. Proposed steps never become applicant facts."""
from importlib import import_module

from core.schemas import RefineOutput, RunContext
from ._pipeline import stage

verify = import_module(".05_verify", __package__)


def review(context: RunContext, corrections: dict | None = None) -> RefineOutput:
    """Standalone comparison for a stopped run. A changed lock requires a new run."""
    before = context.verify
    if before is None:
        raise ValueError("An audit is required")
    candidate = context.model_copy(deep=True)
    if corrections:
        profile = candidate.understand.profile
        profile.extracted_fields = {**profile.extracted_fields, **corrections}
    try:
        after = verify.audit(candidate)
    finally:
        context.telemetry.extend(candidate.telemetry[len(context.telemetry):])
    alternatives = [r for r in context.specify.candidate_schemes
                    if r.scheme_id in after.passing_routes and after.status == "FAILURE"]
    return RefineOutput(before=before, after=after, remediation_steps=before.remediation_steps,
                        alternative_eligible_schemes=alternatives,
                        re_verification_status={"SUCCESS": "PASS", "FAILURE": "FAIL"}.get(
                            after.status, after.status))


@stage("refine")
def run(context: RunContext):
    result = review(context)
    return result, f"Rechecked locked evidence. {result.before.status} to {result.after.status}."
