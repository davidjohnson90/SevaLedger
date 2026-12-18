"""Per-run local evidence. No user-supplied paths or applicant identifiers."""
import hashlib
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from .schemas import redact_pii

RUNS = Path(__file__).resolve().parents[2] / "evidence" / "stage_runs"


def validate_id(value):
    if (not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value) or redact_pii(value) != value
            or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", value)):
        raise ValueError("Use an opaque run ID without personal identifiers")
    return value


def folder(context):
    path = RUNS / validate_id(context.run_id)
    if path.resolve().parent != RUNS.resolve():
        raise ValueError("Invalid output directory")
    return path


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", delete=False,
                            encoding="utf-8", newline="") as stream:
        stream.write(text)
    temp = Path(stream.name)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
