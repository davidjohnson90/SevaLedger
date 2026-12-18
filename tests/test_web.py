import asyncio
import csv
from hashlib import sha256
import json

import pytest

from app import main
from core import artifacts, model_router


@pytest.fixture(autouse=True)
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(artifacts, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(model_router, "LOG", tmp_path / "usage.jsonl")
    main.pending.clear()
    yield
    main.pending.clear()


def request(path, data=None, status=200):
    """Exercise the ASGI app without a network port or optional client packages."""
    messages = []
    body = json.dumps(data).encode() if data is not None else b""

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        messages.append(message)

    scope = dict(type="http", asgi={"version": "3.0", "spec_version": "2.4"},
                 method="POST" if data is not None else "GET", scheme="http", path=path,
                 query_string=b"", headers=[(b"content-type", b"application/json")],
                 http_version="1.1", server=("localhost", 80))
    asyncio.run(main.app(scope, receive, send))
    assert messages[0]["status"] == status
    assert (b"cache-control", b"no-store") in messages[0]["headers"]
    text = b"".join(m.get("body", b"") for m in messages).decode()
    return json.loads(text) if path.startswith("/api/") else text


def test_index():
    assert "SevaLedger" in request("/")
    assert "Run remaining" in request("/static/app.js")
    assert "#stages" in request("/static/style.css")
    scenarios = request("/api/scenarios")
    assert len(scenarios["stages"]) == 8
    assert len(scenarios["examples"]) == 4


def test_step_and_bundle():
    response = request("/api/runs", {"sample": "tamil-msme"})
    first = response["next"]
    path = artifacts.RUNS / (response["run_id"] + ".json")
    assert len(json.loads(path.read_text(encoding="utf-8"))["stages"]) == 1
    completed = []
    while True:
        stage = response["stage"]
        completed.append(stage["stage"])
        assert stage["status"] == "SUCCESS"
        if stage["stage"] == "package":
            bundle = response["bundle"]
            assert sha256(bundle.encode()).hexdigest() == stage["result"]["audit_trail_hash"]
            assert "புகைப்படம்" in json.loads(bundle)["markdown"]["ta"]
        if not response["next"]:
            break
        response = request("/api/next", {"token": response["next"]})
    assert completed == list(main.ORDER)
    assert stage["result"]["dry_run"]
    assert not (path.with_suffix("") / "webhook.json").exists()
    request("/api/next", {"token": first}, 410)
    assert len(model_router.LOG.read_text().splitlines()) == 4


def test_custom_privacy_and_stop():
    secret = "Z"*5 + "0"*4 + "Z"
    result = request("/api/runs", {"query": "உதவி வேண்டும் " + secret})
    assert result["stage"]["status"] == "NEEDS_INFO"
    assert not result["next"]
    assert secret not in str(result)
    assert secret not in str(request("/api/runs", {"query": secret, "dry_run": False}, 422))
    request("/api/runs", {"query": " "}, 422)
    request("/api/runs", {"query": "Udyam", "sample": "senior"}, 422)


def test_batch():
    result = request("/api/batch", {})
    rows = list(csv.DictReader(result["csv"].splitlines()))
    assert len(rows) == len(result["rows"]) == 10
    for row, item in zip(rows, result["rows"]):
        assert json.loads(row["verdicts"]) == item["verdicts"]
    assert "raw_query" not in result["csv"]
