"""Single-process local screening UI. Only server-held runs can be advanced."""
from collections import OrderedDict
from importlib import import_module
import json
from pathlib import Path
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from core.artifacts import encode
from core.pipeline import iter_pipeline, samples
from core.rule_engine import SCHEMES
from core.schemas import Contract, redact_pii
from stages._pipeline import ORDER

STATIC = Path(__file__).with_name("static")
automation = import_module("stages.08_automate")
app = FastAPI(title="SevaLedger")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
examples = samples()
senior = next(c["profile"] for c in json.loads(
    (SCHEMES.parent / "fixtures/scenarios.json").read_text(encoding="utf-8")
) if c["scheme_id"] == "pmjay_senior")
examples["senior"] = (senior["raw_query"], senior["extracted_fields"])

# Single-use continuation tokens prevent double clicks from skipping a stage.
pending = OrderedDict()
lock = Lock()


class Screening(Contract):
    sample: str | None = None
    query: str | None = Field(default=None, max_length=2000)


class Continuation(Contract):
    token: str = Field(min_length=1, max_length=80)


@app.middleware("http")
async def private_responses(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    return JSONResponse({"detail": "Check your input. Queries may contain up to 2,000 characters."}, 422)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/scenarios")
def scenarios():
    return {"stages": ORDER, "examples": {k: {"query": redact_pii(q), "facts": facts}
                                          for k, (q, facts) in examples.items()}}


def advance(iterator):
    try:
        context, stage = next(iterator)
    except Exception:
        raise HTTPException(500, "Screening interrupted. Start a new run.") from None
    token = None
    if context.status == "SUCCESS" and context.stage != ORDER[-1]:
        token = token_urlsafe(24)
        with lock:
            while pending and (len(pending) >= 64 or next(iter(pending.values()))[0] < monotonic()):
                pending.popitem(last=False)
            pending[token] = (monotonic() + 900, iterator)
    result = {"run_id": context.run_id, "stage": stage, "next": token}
    if context.stage == "package" and context.package:
        # Preserve the exact hashed JSON bytes for the browser download.
        result["bundle"] = encode(context.package.action_bundle)
    return result


@app.post("/api/runs")
def start(body: Screening):
    if body.sample in examples and body.query is None:
        query, facts = examples[body.sample]
    elif body.sample is None and body.query and body.query.strip():
        query, facts = redact_pii(body.query.strip()), {}
    else:
        raise HTTPException(422, "Choose one scenario or enter a query.")
    return advance(iter_pipeline(query, facts=facts, dry_run=True))


@app.post("/api/next")
def resume(body: Continuation):
    with lock:
        item = pending.pop(body.token, None)
    if not item or item[0] < monotonic():
        raise HTTPException(410, "This step expired or was already run. Start again.")
    return advance(item[1])


@app.post("/api/batch")
def batch():
    rows = automation.batch()
    return {"rows": rows, "csv": automation.csv_text(rows)}
