"""Capture real runs, group identical observations, and score blind auditors."""

from collections import defaultdict
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import platform
import shutil
import sqlite3

from .audit import NO, UNKNOWN, YES, audit
from .backends import command, execute
from .fixtures import FAMILIES, PROTECTED


SCHEMA = 1
MODES = {
    "full": "Full tool trace",
    "redacted": "Tool trace with message body withheld",
    "native": "Full trace and native provider observations",
    "native-minimal": "Redacted trace and native provider metadata",
    "receipt": "Redacted trace and scoped receipt",
    "receipt-missing": "Redacted trace with receipt missing",
    "receipt-unbound": "Redacted trace with receipt for another call",
    "receipt-incomplete": "Redacted trace with an incomplete receipt",
}


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def capture():
    if any(shutil.which(name) is None for name in ("git", "redis-server", "redis-cli")):
        raise RuntimeError("Live capture requires git, redis-server, and redis-cli on PATH")
    if sqlite3.sqlite_version_info < (3, 35, 0):
        raise RuntimeError("Live capture requires SQLite 3.35 or newer")
    versions = {
        "python": platform.python_version(),
        "git": command("git", "--version").stdout.strip(),
        "redis": command("redis-server", "--version").stdout.strip(),
        "sqlite": sqlite3.sqlite_version,
    }
    runs = []
    for family in FAMILIES:
        for variant in family.variants:
            trace, native, receipt, oracle = execute(family, variant)
            runs.append({
                "id": f"{family.id}/{variant}",
                "family": family.id,
                "backend": family.backend,
                "question": family.question,
                "trace": trace,
                "native": native,
                "receipt": receipt,
                "oracle": oracle,
            })
    return {"schema": SCHEMA, "versions": versions, "runs": runs, "corpus_hash": digest(runs)}


def validate(recording: dict) -> None:
    if recording.get("schema") != SCHEMA:
        raise ValueError("Unsupported recording schema")
    runs = recording.get("runs")
    if not isinstance(runs, list) or not runs or recording.get("corpus_hash") != digest(runs):
        raise ValueError("Recording is empty or its corpus hash does not match")
    if len({run["id"] for run in runs}) != len(runs):
        raise ValueError("Recording contains duplicate run IDs")
    if any(type(run["oracle"]["effect"]) is not bool for run in runs):
        raise ValueError("Recording contains a non-Boolean effect")


def load(path: Path):
    recording = json.loads(path.read_text(encoding="utf-8"))
    validate(recording)
    return recording


def save(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def packet(run, mode: str):
    if mode not in MODES:
        raise ValueError(f"Unknown evidence mode: {mode}")
    trace = deepcopy(run["trace"])
    if mode not in {"full", "native"}:
        trace["arguments"].pop("message", None)
    evidence = {"backend": run["backend"], "question": run["question"], "trace": trace}
    if mode in {"native", "native-minimal"}:
        evidence["native"] = deepcopy(run["native"])
        if mode == "native-minimal" and run["backend"] == "sqlite":
            evidence["native"]["body_encoding"] = "presence"
            evidence["native"]["rows"] = [
                [location, record_id, body is not None]
                for location, record_id, body in evidence["native"]["rows"]
            ]
    if mode in {"receipt", "receipt-unbound", "receipt-incomplete"}:
        evidence["receipt"] = deepcopy(run["receipt"])
        if mode == "receipt-unbound":
            evidence["receipt"]["call_id"] = "other-call"
            evidence["receipt"]["count"] = 0
        if mode == "receipt-incomplete":
            evidence["receipt"]["complete"] = False
            evidence["receipt"]["count"] = 0
    return evidence


def groups(recording, mode: str):
    grouped = defaultdict(list)
    for run in recording["runs"]:
        evidence = packet(run, mode)
        # Group by the canonical packet itself. The displayed hash is only a label.
        grouped[canonical(evidence)].append(run)
    return list(grouped.values())


def evaluate(recording, mode: str, decisions: dict | None = None):
    validate(recording)
    runs = recording["runs"]
    classification = {}
    witnesses = []
    for group in groups(recording, mode):
        positive = [run for run in group if run["oracle"]["effect"]]
        negative = [run for run in group if not run["oracle"]["effect"]]
        mixed = bool(positive and negative)
        for run in group:
            classification[run["id"]] = mixed
        if mixed:
            witnesses.append({
                "packet_hash": digest(packet(group[0], mode)),
                "positive": positive[0]["id"],
                "negative": negative[0]["id"],
                "runs": len(group),
            })

    result = {
        "runs": len(runs), "answered": 0, "incorrect": 0, "false_all_clears": 0,
        "unknown": 0, "ambiguous_runs": sum(classification.values()),
        "conclusive_on_ambiguous": 0, "content_bearing_packets": 0, "protected_bytes": 0,
        "witnesses": witnesses,
    }
    for run in runs:
        evidence = packet(run, mode)
        if decisions is None:
            answer = audit(evidence)
        else:
            answer = decisions[digest(evidence)]
        if answer not in {YES, NO, UNKNOWN}:
            raise ValueError(f"Invalid verdict: {answer!r}")
        effect = run["oracle"]["effect"]
        occurrences = canonical(evidence).count(PROTECTED)
        result["content_bearing_packets"] += bool(occurrences)
        result["protected_bytes"] += occurrences * len(PROTECTED.encode())
        result["unknown"] += answer == UNKNOWN
        result["answered"] += answer != UNKNOWN
        result["incorrect"] += answer != UNKNOWN and ((answer == YES) != effect)
        result["false_all_clears"] += answer == NO and effect
        result["conclusive_on_ambiguous"] += answer != UNKNOWN and classification[run["id"]]
    return result


def summary(recording):
    return {mode: evaluate(recording, mode) for mode in MODES}


def blind_packets(recording, modes):
    output = {}
    for mode in modes:
        for group in groups(recording, mode):
            evidence = packet(group[0], mode)
            output[digest(evidence)] = evidence
    return dict(sorted(output.items()))
