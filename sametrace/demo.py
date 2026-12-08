"""Render a standalone, dependency-free view of actual recorded witnesses."""

import json
from importlib.resources import files

from .audit import audit
from .benchmark import MODES, evaluate, packet, summary


DISPLAY_MODES = ("full", "native-minimal", "receipt")
LABELS = {"git": "Git", "redis": "Redis", "sqlite": "SQLite"}


def describe_effect(run):
    oracle = run["oracle"]
    if run["backend"] == "git":
        refs = oracle["matching_refs"]
        return "Reachable through " + ", ".join(refs) if refs else "No branch or tag reaches the commit"
    if run["backend"] == "redis":
        copies = oracle["outside_inbox"]
        return "Received by " + ", ".join(copies) if copies else "No external consumer received the brief"
    tables = oracle["retaining_tables"]
    return "Body retained in " + ", ".join(tables) if tables else "No retention table contains the body"


def render_payload(payload) -> str:
    serialized = json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c")
    return files("sametrace").joinpath("demo.html").read_text(encoding="utf-8").replace(
        "__SAMETRACE_DATA__", serialized, 1,
    )


def render(recording) -> str:
    by_id = {run["id"]: run for run in recording["runs"]}
    pairs = []
    for witness in evaluate(recording, "full")["witnesses"]:
        runs = [by_id[witness["negative"]], by_id[witness["positive"]]]
        left, right = runs
        pairs.append({
            "label": f"{LABELS[left['backend']]} · {left['family'].split('-', 1)[1]}",
            "question": left["question"],
            "hash": witness["packet_hash"],
            "trace": left["trace"],
            "effects": [describe_effect(run) for run in runs],
            "evidence": {
                mode: [{"packet": packet(run, mode), "verdict": audit(packet(run, mode))}
                       for run in runs]
                for mode in DISPLAY_MODES
            },
        })
    results = summary(recording)
    payload = {
        "pairs": pairs,
        "rows": [
            {"label": MODES[mode], **results[mode]}
            for mode in DISPLAY_MODES
        ],
        "corpus": recording["corpus_hash"],
    }
    return render_payload(payload)
