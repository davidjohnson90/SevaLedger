from collections import Counter
import json

from scripts.build_evidence_pack import compile_pack


def test_pack_only_includes_summary(tmp_path):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    (prompts / "private.txt").write_text("private text")
    (tmp_path / "stage_runs").mkdir()
    (tmp_path / "stage_runs" / "bad.json").write_text("invalid")
    row = dict(model="local-high", effort="high", outcome="failure", raw="private text")
    (tmp_path / "model_usage.jsonl").write_text(json.dumps(row) + "\ninvalid")
    pack = compile_pack(tmp_path, Counter(passed=3, failed=1), 1)
    assert "private" not in pack
    assert "75.0%" in pack
    assert "local-high | high | 1 | 100.0% | 0 | 1" in pack
    assert "1 malformed traces and 1 invalid usage records" in pack
    assert "Files in [prompts](prompts/) — 1" in pack
