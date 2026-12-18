"""Shared contracts. Keep raw context in memory and use redacted_dump for evidence."""
import re
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel, ConfigDict, Field, HttpUrl, JsonValue, StringConstraints,
    TypeAdapter, field_validator, model_validator,
)

Text = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
Count = Annotated[int, Field(ge=0)]
Effort = Literal["low", "medium", "high"]
Locale = Literal["en-IN", "ta-IN"]
Decision = Literal["PASS", "FAIL", "MISSING_DOC", "CONFLICT", "NEEDS_INFO"]
_URL = TypeAdapter(HttpUrl)
_SENSITIVE = re.compile(
    r"(?i)[a-z]{5}\d{4}[a-z]|\b[a-z]{5}[\s-]*\d{4}[\s-]*[a-z]\b|"
    r"\b(?:[a-z][\s-]+){4}[a-z][\s-]*(?:\d[\s-]*){4}[a-z]\b|"
    r"\d(?:(?:[\s-]*|\.)\d){7,}"
)
_PRIVATE_KEY = re.compile(r"(?i)aadha?a?r|pan(?:card|number|no)?$|bank|account|a/c|கணக்கு|ஆதார்")


def redact_pii(text: str) -> str:
    return _SENSITIVE.sub("[REDACTED]", text)


def _sanitize(value):
    if isinstance(value, dict):
        return {
            redact_pii(key): "[REDACTED]" if _PRIVATE_KEY.search(key) else _sanitize(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, (str, int, float)) and _SENSITIVE.search(str(value)):
        return redact_pii(value) if isinstance(value, str) else "[REDACTED]"
    return value


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True,
                              allow_inf_nan=False, validate_assignment=True)

    def redacted_dump(self) -> dict:
        return _sanitize(self.model_dump(mode="json"))


class ModelTelemetry(Contract):
    stage: Text
    model_name: Text
    reasoning_effort: Effort
    rationale: Text
    latency_ms: Count
    tokens_in: Count
    tokens_out: Count


class UserProfile(Contract):
    raw_query: Text = Field(repr=False)
    detected_locale: Locale
    extracted_fields: dict[Text, JsonValue] = Field(default_factory=dict, repr=False)


class UnderstandOutput(Contract):
    profile: UserProfile
    ambiguities: list[Text] = Field(default_factory=list)


class Citation(Contract):
    rule_id: Text
    source_url: Text

    @field_validator("source_url")
    @classmethod
    def validate_source(cls, value: str) -> str:
        _URL.validate_python(value)
        return value  # Preserve the record's exact spelling.


class SchemeRule(Citation):
    scheme_id: Text
    jurisdiction: Text
    required_docs: list[Text]


class SpecifyOutput(Contract):
    jurisdictions: list[Literal["IN", "IN-TN"]] = Field(default_factory=lambda: ["IN", "IN-TN"])
    candidate_schemes: list[SchemeRule]
    locked_rule_ids: list[Text]

    @model_validator(mode="after")
    def check_locks(self) -> Self:
        ids = {rule.rule_id for rule in self.candidate_schemes}
        if len(ids) != len(self.candidate_schemes) or not ids.issuperset(self.locked_rule_ids):
            raise ValueError("Candidate rule IDs must be unique and cover all locks")
        return self


class PlanStep(Contract):
    order: Annotated[int, Field(gt=0)]
    rule_id: Text
    check: Text


class PlanOutput(Contract):
    steps: list[PlanStep]
    edge_case_checks: list[Text]
    human_checkpoints: list[Text]

    @field_validator("steps")
    @classmethod
    def ordered(cls, steps: list[PlanStep]) -> list[PlanStep]:
        if any(a.order >= b.order for a, b in zip(steps, steps[1:])):
            raise ValueError("Steps must be in strictly increasing order")
        return steps


VerificationPlan = PlanOutput


class BilingualText(Contract):
    en: Text
    ta: Text


class ApplicationPacket(Contract):
    scheme_id: Text
    document_checklist: list[Text]
    field_mappings: dict[Text, Text]
    checklist_text: BilingualText
    citations: list[Citation] = Field(default_factory=list)


class BuildOutput(Contract):
    packets: list[ApplicationPacket]


class RuleVerdict(Citation):
    verdict: Decision
    explanation: Text


class AuditReport(Contract):
    verdicts: list[RuleVerdict] = Field(default_factory=list)
    route_statuses: dict[Text, Text] = Field(default_factory=dict)
    remediation_steps: list[Text] = Field(default_factory=list)
    passing_routes: list[Text] = Field(default_factory=list)
    status: Literal["SUCCESS", "FAILURE", "NEEDS_INFO", "ESCALATE_HUMAN"]
    explanation: Text

    @model_validator(mode="after")
    def check_status(self) -> Self:
        decisions = {v.verdict for v in self.verdicts}
        if not decisions:
            if self.status not in ("NEEDS_INFO", "ESCALATE_HUMAN"):
                raise ValueError("A resolved status requires evidence")
        elif "CONFLICT" in decisions:
            if self.status != "ESCALATE_HUMAN":
                raise ValueError("Conflicts require human review")
        elif decisions & {"MISSING_DOC", "NEEDS_INFO"}:
            if self.status != "NEEDS_INFO":
                raise ValueError("Missing information blocks verification")
        elif self.status != ("FAILURE" if "FAIL" in decisions else "SUCCESS"):
            raise ValueError("Status disagrees with verdicts")
        return self


VerifyOutput = AuditReport


class RefineOutput(Contract):
    before: AuditReport | None = None
    after: AuditReport | None = None
    remediation_steps: list[Text]
    alternative_eligible_schemes: list[SchemeRule]
    re_verification_status: Literal["PENDING", "PASS", "FAIL", "NEEDS_INFO", "ESCALATE_HUMAN"]


class ActionBundle(Contract):
    markdown_summary: BilingualText
    action_bundle: dict[Text, JsonValue]
    audit_trail_hash: Text
    citations: list[Citation]


PackageOutput = ActionBundle


class FollowUpTask(Contract):
    idempotency_key: Text
    description: Text


class AutomateOutput(Contract):
    payload: dict[Text, JsonValue] = Field(default_factory=dict)
    batch_rows: list[dict[Text, JsonValue]] = Field(default_factory=list)
    follow_up_tasks: list[FollowUpTask]
    reminders: list[Text]
    batch_csv_export_path: Text | None = None
    dry_run: bool = True

    @field_validator("follow_up_tasks")
    @classmethod
    def unique_tasks(cls, tasks: list[FollowUpTask]) -> list[FollowUpTask]:
        if len({task.idempotency_key for task in tasks}) != len(tasks):
            raise ValueError("Duplicate idempotency key")
        return tasks


class RunContext(Contract):
    run_id: Text
    dry_run: bool = True
    authorize_exports: bool = False
    remind_at: Text | None = None
    raw_query: str = Field(default="", repr=False)
    stage: str | None = None
    status: Literal["SUCCESS", "NEEDS_INFO", "ESCALATE_HUMAN", "FAILURE"] | None = None
    explanation: str = ""
    citations: list[Citation] = Field(default_factory=list)

    @field_validator("raw_query")
    @classmethod
    def sanitize_query(cls, query: str) -> str:
        return redact_pii(query)

    @property
    def result(self) -> Contract | None:
        if self.stage and self.stage in type(self).model_fields:
            value = getattr(self, self.stage)
            if isinstance(value, Contract):
                return value
        return None

    understand: UnderstandOutput | None = None
    specify: SpecifyOutput | None = None
    plan: PlanOutput | None = None
    build: BuildOutput | None = None
    verify: VerifyOutput | None = None
    refine: RefineOutput | None = None
    package: PackageOutput | None = None
    automate: AutomateOutput | None = None
    telemetry: list[ModelTelemetry] = Field(default_factory=list)

    redact_pii = staticmethod(redact_pii)

    @model_validator(mode="after")
    def check_evidence(self) -> Self:
        outputs = (self.understand, self.specify, self.plan, self.build,
                   self.verify, self.refine, self.package, self.automate)
        if any(a is None and b is not None for a, b in zip(outputs, outputs[1:])):
            raise ValueError("Cannot skip stages")
        if self.specify:
            locked = {r.rule_id: r.source_url for r in self.specify.candidate_schemes
                      if r.rule_id in self.specify.locked_rule_ids}
            if self.plan and any(s.rule_id not in locked for s in self.plan.steps):
                raise ValueError("Plan references an unlocked rule")
            if self.verify:
                for v in self.verify.verdicts:
                    if locked.get(v.rule_id) != v.source_url:
                        raise ValueError("Verdict does not match locked evidence")
                if self.refine and self.verify.status != "SUCCESS":
                    raise ValueError("Verification did not succeed")
                if self.package and self.refine.re_verification_status != "PASS":
                    raise ValueError("Re-verification did not succeed")
                if self.package:
                    cited = {(c.rule_id, c.source_url) for c in self.package.citations}
                    if any((v.rule_id, v.source_url) not in cited for v in self.verify.verdicts):
                        raise ValueError("Package dropped verification evidence")
        return self
