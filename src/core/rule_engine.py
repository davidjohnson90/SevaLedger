"""Offline screening of selected requirements, never an award or loan decision."""
import operator
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import Field, model_validator

from .schemas import Contract, RuleVerdict, SchemeRule, Text, UserProfile, VerifyOutput

SCHEMES = Path(__file__).resolve().parents[2] / "data" / "schemes"
COMPARISONS = {"lt": operator.lt, "lte": operator.le, "gt": operator.gt, "gte": operator.ge}
Operand = bool | int | Text | list[Text]


class Condition(Contract):
    field: Text
    operator: Literal["lt", "lte", "gt", "gte", "eq", "in", "not_excluded", "has_doc"]
    value: Operand | None = None

    @model_validator(mode="after")
    def validate_operand(self) -> Self:
        op, value = self.operator, self.value
        if op in COMPARISONS:
            valid = type(value) is int and value >= 0
        elif op == "in":
            valid = isinstance(value, list) and bool(value)
        elif op == "not_excluded":
            valid = value is False
        elif op == "has_doc":
            valid = self.field == "documents" and value is None
        else:
            valid = isinstance(value, (str, bool, int))
        if not valid:
            raise ValueError("Invalid operand for rule operator")
        return self

    def matches(self, facts: dict) -> bool | None:
        actual = facts.get(self.field)
        if self.operator in COMPARISONS:
            if type(actual) not in (float, int) or actual < 0:
                return None
            return COMPARISONS[self.operator](actual, self.value)
        if isinstance(actual, str) and not actual.strip():
            return None
        if self.operator == "in":
            return actual in self.value if isinstance(actual, str) else None
        return actual == self.value if type(actual) is type(self.value) else None


class ExecutableRule(SchemeRule, Condition):
    when: list[Condition] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_documents(self) -> Self:
        if (self.operator == "has_doc") != bool(self.required_docs):
            raise ValueError("Only document checks require a nonempty checklist")
        if any(c.operator == "has_doc" for c in self.when):
            raise ValueError("Document checks cannot be guards")
        return self


class _Loader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep)
        if len(mapping) != len(node.value):
            raise ValueError("Duplicate YAML key")
        return mapping


def load_rules(directory: Path = SCHEMES) -> dict[str, tuple[ExecutableRule, ...]]:
    grouped = {}
    seen = set()
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in {".yaml", ".yml"}:
            continue
        try:
            rows = yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)
            if not isinstance(rows, list) or not rows:
                raise ValueError
            for row in rows:
                rule = ExecutableRule.model_validate(row)
                if rule.rule_id in seen:
                    raise ValueError
                seen.add(rule.rule_id)
                grouped.setdefault(rule.scheme_id, []).append(rule)
        except (ValueError, yaml.YAMLError):
            raise ValueError(f"Invalid or duplicate rule in {path.name}") from None
    if not grouped:
        raise ValueError("No scheme records")
    return {key: tuple(rules) for key, rules in grouped.items()}


RULES = load_rules()


def _check(rule: ExecutableRule, facts: dict) -> RuleVerdict | None:
    def result(code, message):
        return RuleVerdict(rule_id=rule.rule_id, source_url=rule.source_url,
                           verdict=code, explanation=message)

    for guard in rule.when:
        applies = guard.matches(facts)
        if applies is None:
            return result("NEEDS_INFO", f"Provide {guard.field}.")
        if not applies:
            return None
    if rule.operator == "has_doc":
        docs = facts.get("documents")
        if not isinstance(docs, list) or any(not isinstance(d, str) or not d.strip() for d in docs):
            return result("NEEDS_INFO", "Provide the document inventory.")
        missing = [d for d in rule.required_docs if d not in docs]
        if missing:
            return result("MISSING_DOC", "Missing documents: " + ", ".join(missing))
        return result("PASS", "Listed documents reported present.")
    matched = rule.matches(facts)
    if matched is None:
        return result("NEEDS_INFO", f"Provide {rule.field}.")
    return result("PASS" if matched else "FAIL",
                  f"Checked {rule.field} {rule.operator} {rule.value}.")


def evaluate(scheme_id: str, profile: UserProfile) -> VerifyOutput:
    """Use extracted facts only. Alternative routes must be requested separately."""
    verdicts = []
    # Independent sources can give different answers to the same threshold check.
    groups = {}
    for rule in RULES.get(scheme_id, ()):
        verdict = _check(rule, profile.extracted_fields)
        if verdict is None:
            continue
        verdicts.append(verdict)
        if verdict.verdict in ("PASS", "FAIL"):
            groups.setdefault((rule.field, rule.operator), []).append(verdict)
    for group in groups.values():
        if len({v.verdict for v in group}) > 1:
            for v in group:
                v.verdict = "CONFLICT"
                v.explanation = "Sources disagree. " + v.explanation
    return summarize(verdicts)


def summarize(verdicts: list[RuleVerdict]) -> VerifyOutput:
    if not verdicts:
        return VerifyOutput(status="ESCALATE_HUMAN", explanation="No applicable evidence.")
    decisions = {v.verdict for v in verdicts}
    if "CONFLICT" in decisions:
        status, message = "ESCALATE_HUMAN", "Conflicting sources require review."
    elif decisions & {"MISSING_DOC", "NEEDS_INFO"}:
        status = "NEEDS_INFO"
        message = " ".join(dict.fromkeys(v.explanation for v in verdicts
                                         if v.verdict in ("MISSING_DOC", "NEEDS_INFO")))
    elif "FAIL" in decisions:
        status, message = "FAILURE", "One or more screened requirements failed."
    else:
        status, message = "SUCCESS", "Listed checks passed. This does not establish eligibility."
    return VerifyOutput(status=status, explanation=message, verdicts=verdicts)
