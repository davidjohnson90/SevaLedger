"""Compile a Markdown index of local evidence, never raw prompts or test logs."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from core.artifacts import validate_id, write
from core.schemas import redact_pii
from stages._pipeline import ORDER

STATUSES = ("SUCCESS", "NEEDS_INFO", "ESCALATE_HUMAN", "FAILURE")


def pytest_summary():
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=no", "--no-header", "--disable-warnings",
         "--color=no", "-rN"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace",
    )
    summary = result.stdout.strip().splitlines()[-1:] or [""]
    counts = Counter({key.rstrip("s") if key.startswith("error") else key: int(n)
                      for n, key in re.findall(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)\b",
                                               summary[0])})
    return counts, result.returncode or int(not counts)


def traces(root):
    for path in sorted((root / "stage_runs").glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            key = validate_id(data["run_id"])
            steps = data["stages"]
            if (path.stem != key or not steps or not isinstance(steps, list)
                    or tuple(s["stage"] for s in steps) != ORDER[:len(steps)]
                    or any(s["status"] != "SUCCESS" for s in steps[:-1])
                    or steps[-1]["status"] != data["status"] or data["status"] not in STATUSES):
                raise ValueError
        except (KeyError, ValueError, TypeError, OSError):
            yield None
            continue
        yield data


def usage(root):
    counts = Counter()
    ignored = 0
    path = root / "model_usage.jsonl"
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                model, effort, outcome = row["model"], row["effort"], row["outcome"]
                if (not re.fullmatch(r"[a-zA-Z0-9_.:/-]{1,100}", model)
                        or effort not in ("low", "medium", "high")
                        or outcome not in ("success", "failure")):
                    raise ValueError
                counts[redact_pii(model), effort, outcome] += 1
            except (ValueError, KeyError, TypeError):
                ignored += 1
    return counts, ignored


def compile_pack(root, tests, code):
    calls, skipped_calls = usage(root)
    total_calls = sum(calls.values())
    records = list(traces(root))
    runs = [r for r in records if r]
    prompts = sorted(p for p in (root / "prompts").rglob("*")
                     if p.is_file() and not p.is_symlink() and p.name != ".gitkeep")
    stages = Counter((s["stage"], s["status"]) for r in runs for s in r["stages"])
    complete = stages["automate", "SUCCESS"]
    executed = sum(tests[k] for k in ("passed", "failed", "error"))
    rate = f"{100 * tests['passed'] / executed:.1f}%" if executed else "N/A"
    lines = [
        "# SevaLedger · Codex evidence pack", "",
        f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}.",
        "", f"**{len(runs)} traces** · **{complete} completed runs** · **{total_calls} model attempts** · "
        f"**{tests['passed']} tests passed**", "",
        "## Lifecycle coverage", "",
        "Each row counts traces that reached the stage. A screening failure is a recorded rule outcome, "
        "separate from a test failure. Runs stop at the first unsuccessful stage.", "",
        "| Stage | Reached | Success | Needs info | Human review | Failure |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for i, name in enumerate(ORDER, 1):
        values = [stages[name, key] for key in STATUSES]
        lines.append(f"| {i:02} {name.title()} | {sum(values)} | " + " | ".join(map(str, values)) + " |")
    lines += ["", "## Run evidence", "",
              "| Trace | Last stage | Status | Distinct citations | Audit file |",
              "| --- | --- | --- | ---: | --- |"]
    for run in runs:
        key = run["run_id"]
        last = run["stages"][-1]
        citations = {(c["rule_id"], c["source_url"]) for c in last.get("citations", [])}
        audit = "—"
        if len(run["stages"]) >= 7 and run["stages"][6]["status"] == "SUCCESS":
            file = root / "stage_runs" / key / "audit_trail.json"
            expected = run["stages"][6]["result"]["audit_trail_hash"]
            if file.is_file() and sha256(file.read_bytes()).hexdigest() == expected:
                audit = (f"[SHA-256 verified](stage_runs/{key}/audit_trail.json) · "
                         f"[EN](stage_runs/{key}/checklist.en.md) · [தமிழ்](stage_runs/{key}/checklist.ta.md)")
            else:
                audit = "**Missing or mismatched**"
        lines.append(f"| [{key}](stage_runs/{key}.json) | {last['stage'].title()} | "
                     f"{last['status']} | {len(citations)} | {audit} |")
    lines += ["", "## Model and reasoning effort", "",
              "The append-only [usage log](model_usage.jsonl) includes retries and repeated runs. "
              "A trace retains the latest run for each ID. Local entries represent offline callbacks.", "",
              "| Model | Effort | Attempts | Share | Successful | Failed |",
              "| --- | --- | ---: | ---: | ---: | ---: |"]
    for effort in ("low", "medium", "high"):
        for model in sorted({m for m, e, _ in calls if e == effort}):
            ok = calls[model, effort, "success"]
            failed = calls[model, effort, "failure"]
            lines.append(f"| {model} | {effort} | {ok + failed} | {(ok+failed)/total_calls:.1%} | {ok} | {failed} |")
    lines += ["", "## Test results", "",
              f"Full suite via `python -m pytest` with exit code {code}. "
              "The pass rate uses passes, failures and errors. Skips and expected outcomes are separate.", "",
              "| Passed | Failed | Errors | Skipped | Xfailed | Xpassed | Pass rate |",
              "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
              f"| {tests['passed']} | {tests['failed']} | {tests['error']} | {tests['skipped']} | "
              f"{tests['xfailed']} | {tests['xpassed']} | {rate} |", "",
              "## Prompt inventory", "",
              f"Files in [prompts](prompts/) — {len(prompts)}. Only file sizes and SHA-256 fingerprints are "
              "included to keep raw prompt text and personal data out of this report."]
    if prompts:
        lines += ["", "| Prompt | Bytes | SHA-256 |", "| --- | ---: | --- |"]
        for i, path in enumerate(prompts, 1):
            data = path.read_bytes()
            lines.append(f"| {i} | {len(data)} | {sha256(data).hexdigest()} |")
    lines += ["", f"Excluded {len(records)-len(runs)} malformed traces and {skipped_calls} invalid usage records.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    counts, exit_code = pytest_summary()
    directory = ROOT / "evidence"
    write(directory / "CODEX_EVIDENCE_PACK.md", compile_pack(directory, counts, exit_code))
    print(f"evidence/CODEX_EVIDENCE_PACK.md written. {counts['passed']} passed, pytest exit {exit_code}.")
    sys.exit(exit_code)
