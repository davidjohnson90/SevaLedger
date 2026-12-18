import json
import subprocess
import sys
from pathlib import Path

import pytest

from core import artifacts, model_router
from core.pipeline import run_pipeline, samples
from stages._pipeline import ORDER


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(artifacts, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(model_router, "LOG", tmp_path / "usage.jsonl")


@pytest.mark.parametrize("name,status,count", [
    ("tamil-msme", "SUCCESS", 8), ("farmer-pm-kisan", "FAILURE", 5),
    ("ngo-12a-80g", "FAILURE", 5),
])
def test_synthetic_runs(name, status, count):
    query, facts = samples()[name]
    ctx = run_pipeline(query, facts=facts, run_id=name)
    trace = json.loads((artifacts.RUNS / f"{name}.json").read_text(encoding="utf-8"))
    assert ctx.status == trace["status"] == status
    assert [s["stage"] for s in trace["stages"]] == list(ORDER[:count])
    assert trace["stages"][4]["result"]["verdicts"]
    if count < 8:
        assert ctx.verify.remediation_steps
        assert not artifacts.folder(ctx).exists()


def test_privacy_and_early_stop():
    secret = "Z" * 5 + "0" * 4 + "Z"
    account = "9" * 13
    ctx = run_pipeline("Ayushman " + secret, facts={"documents": [account], "bank": account})
    assert ctx.stage == "verify"
    run_pipeline("என்ன செய்யலாம்?", run_id="unknown")
    trace = json.loads((artifacts.RUNS / "unknown.json").read_text(encoding="utf-8"))
    assert len(trace["stages"]) == 1 and trace["status"] == "NEEDS_INFO"
    for path in artifacts.RUNS.parent.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert secret not in text and account not in text


def test_reject_invalid_id():
    with pytest.raises(ValueError):
        run_pipeline("FSSAI", run_id="../outside")


def test_reuse_with_different_facts_does_not_replace_evidence():
    query, facts = samples()["tamil-msme"]
    run_pipeline(query, facts=facts, run_id="repeat")
    path = artifacts.RUNS / "repeat.json"
    original = path.read_bytes()
    with pytest.raises(ValueError):
        run_pipeline(query, facts={**facts, "documents": []}, run_id="repeat")
    assert path.read_bytes() == original


def test_cli_importable():
    result = subprocess.run([sys.executable, "-m", "src.core.pipeline", "--help"],
                            cwd=Path(__file__).resolve().parents[1], capture_output=True)
    assert result.returncode == 0
    assert b"--dry-run" in result.stdout
