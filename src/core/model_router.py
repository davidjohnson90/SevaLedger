"""Provider-neutral routing. Callbacks capture inputs so logs never need them."""
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter_ns
from typing import Generic, TypeVar

from .schemas import Count, Effort, ModelTelemetry, RunContext, redact_pii

T = TypeVar("T")
LOG = Path(__file__).resolve().parents[2] / "evidence" / "model_usage.jsonl"
TIERS: dict[str, Effort] = {
    "scheme_matching": "medium",
    "extraction": "low", "formatting": "low",
    "multilingual_synthesis": "medium", "translation": "medium",
    "rule_conflict_analysis": "high", "edge_case_audit": "high", "architecture": "high",
}


@dataclass(frozen=True)
class ModelResult(Generic[T]):
    value: T
    tokens_in: Count = 0
    tokens_out: Count = 0


def call_model(
    context: RunContext, *, stage: str, task: str,
    local: Callable[[], T],
    provider: Callable[[str, Effort], ModelResult[T]] | None = None,
    log_path: Path | None = None, retries: int = 0,
) -> T:
    """Use SEVALEDGER_MODEL_LOW/MEDIUM/HIGH with an injected, authenticated provider."""
    if retries < 0 or task not in TIERS or not stage.strip():
        raise ValueError("Invalid retry count, task or stage")
    effort = TIERS[task]
    configured = os.getenv(f"SEVALEDGER_MODEL_{effort.upper()}", "").strip()
    offline = os.getenv("SEVALEDGER_OFFLINE") == "1" or not configured or provider is None
    model = f"local-{effort}" if offline else configured
    log_path = log_path or LOG
    log_path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(retries + 1):
        start = perf_counter_ns()
        outcome = "failure"
        tokens_in = tokens_out = 0
        try:
            if offline:
                value = local()
            else:
                assert provider is not None
                response = provider(model, effort)
                value = response.value
                counts = (response.tokens_in, response.tokens_out)
                if any(type(n) is not int or n < 0 for n in counts):
                    raise ValueError("Invalid token counts")
                tokens_in, tokens_out = counts
            outcome = "success"
            return value
        except Exception:
            if attempt == retries:
                raise RuntimeError("Model call failed") from None
        finally:
            usage = ModelTelemetry(
                stage=redact_pii(stage), model_name=redact_pii(model),
                reasoning_effort=effort, rationale=f"{task} uses {effort} effort",
                latency_ms=(perf_counter_ns() - start) // 1_000_000,
                tokens_in=tokens_in, tokens_out=tokens_out,
            )
            context.telemetry.append(usage)
            record = dict(
                timestamp=datetime.now(timezone.utc).isoformat(),
                run_id=redact_pii(context.run_id), stage=usage.stage, task=task,
                model=usage.model_name, effort=effort, outcome=outcome,
                attempt=attempt + 1, latency_ms=usage.latency_ms,
                tokens_in=tokens_in, tokens_out=tokens_out,
            )
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record) + "\n")
    raise AssertionError("Unreachable")
