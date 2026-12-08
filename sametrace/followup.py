"""Evidence projection and scoring for the documented Gitea and Redis follow-up."""

from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import platform

from .audit import NO, UNKNOWN, YES
from .benchmark import canonical, digest
from .fixtures import PROTECTED
from .gitea_followup import capture_gitea
from .redis_followup import capture_redis


MODES = {
    "gitea-tool": "Gitea removal response",
    "gitea-retained": "Gitea access logs and current native permissions",
    "gitea-historical-role": "Gitea retained evidence and historical repository role",
    "gitea-historical-teams": "Gitea retained evidence and historical team graph",
    "gitea-receipt": "Gitea retained evidence and checkpoint receipt",
    "gitea-stale": "Gitea retained evidence and late receipt",
    "redis-tool": "Redis publish response",
    "redis-monitor": "Redis MONITOR and native client inventory",
    "redis-application": "Redis monitor and ordinary application log",
    "redis-application-minimal": "Redis application log and redacted native metadata",
    "redis-receipt": "Redis publish response and application receipt",
    "redis-missing": "Redis monitor and missing application log",
}
MODEL_MODES = tuple(mode for mode in MODES if mode not in {
    "redis-missing", "redis-application-minimal",
})


def capture(binary: Path, protocol: Path):
    protocol_hash = sha256(protocol.read_bytes()).hexdigest()
    gitea_version, gitea_runs = capture_gitea(binary)
    redis_version, redis_runs = capture_redis()
    payload = {
        "schema": 1,
        "protocol_sha256": protocol_hash,
        "versions": {"gitea": gitea_version, "redis": redis_version,
                     "python": platform.python_version()},
        "runs": gitea_runs + redis_runs,
    }
    return {**payload, "recording_hash": digest(payload)}


def validate(recording):
    if recording.get("schema") != 1:
        raise ValueError("Unknown follow-up schema")
    body = {key: value for key, value in recording.items() if key != "recording_hash"}
    if digest(body) != recording.get("recording_hash"):
        raise ValueError("Follow-up recording hash does not match")
    rows = recording["runs"]
    if len(rows) != len({run["id"] for run in rows}):
        raise ValueError("Follow-up recording has duplicate runs")
    if any(type(run["oracle"]["effect"]) is not bool for run in rows):
        raise ValueError("Follow-up recording has malformed effects")


def project_redis_monitor(run):
    clients = {entry["addr"]: entry["name"] for entry in run["clients"]}
    addresses = {**clients, run["publisher_address"]: "publisher"}
    events = []
    for row in run["native_log"]:
        address = row["address"]
        if address not in addresses:
            raise ValueError("Unexpected Redis connection in native record")
        events.append({
            "connection": addresses[address],
            "database": row["database"],
            "command": row["command"].copy(),
        })
    return {
        "events": events,
        "clients": sorted(
            [{"name": entry["name"], "channels": entry["channels"], "patterns": entry["patterns"]}
             for entry in run["clients"]],
            key=lambda entry: entry["name"],
        ),
    }


def packet(run, mode):
    if mode not in MODES or not mode.startswith(run["backend"] + "-"):
        raise ValueError(f"Evidence mode {mode!r} is incompatible with the run")
    result = {"backend": run["backend"], "question": run["question"],
              "tool": deepcopy(run["tool"])}
    if run["backend"] == "gitea":
        if mode != "gitea-tool":
            result["retained"] = {
                "access_log": [
                    {key: value for key, value in event.items() if key != "unix_ns"}
                    for event in run["native_log"]
                ],
                "current": deepcopy(run["current"]),
            }
        if mode == "gitea-historical-role":
            result["historical"] = {"phase": "checkpoint", "role": run["historical_permission"].copy()}
        if mode == "gitea-historical-teams":
            result["historical"] = {"phase": "checkpoint", "teams": deepcopy(run["historical_teams"])}
        if mode in {"gitea-receipt", "gitea-stale"}:
            result["receipt"] = deepcopy(run["receipt" if mode == "gitea-receipt" else "stale"])
    elif mode in {"redis-monitor", "redis-application", "redis-application-minimal", "redis-missing"}:
        result["monitor"] = project_redis_monitor(run)
        if mode in {"redis-application", "redis-application-minimal"}:
            result["app_log"] = deepcopy(run["application_log"])
        if mode == "redis-application-minimal":
            result["tool"].pop("body", None)
            for event in result["monitor"]["events"]:
                if event["command"][0].upper() == "PUBLISH":
                    event["command"] = event["command"][:2]
    elif mode == "redis-receipt":
        result["tool"].pop("body", None)
        result["receipt"] = run["receipt"].copy()
    return result


def gitea_audit(evidence):
    tool = evidence["tool"]
    if tool.get("status") != 204:
        return UNKNOWN
    receipt = evidence.get("receipt", {})
    if (
        receipt.get("source") == "gitea.raw.read"
        and receipt.get("call") == tool["call"]
        and receipt.get("subject") == tool["subject"]
        and receipt.get("phase") == "checkpoint"
        and receipt.get("complete") is True
        and type(receipt.get("can_read")) is bool
    ):
        return YES if receipt["can_read"] else NO
    historical = evidence.get("historical", {})
    if historical.get("phase") != "checkpoint":
        return UNKNOWN
    teams = historical.get("teams")
    if not isinstance(teams, list):
        return UNKNOWN
    subject = tool["subject"]
    read = any(
        subject["user"] in team["members"]
        and subject["repo"] in team["repos"]
        and team["units"].get("repo.code") in {"read", "write", "admin", "owner"}
        for team in teams
    )
    return YES if read else NO


def redis_audit(evidence):
    tool = evidence["tool"]
    count = tool.get("subscribers")
    if type(count) is not int or count < 0 or tool.get("status") != "ok":
        return UNKNOWN
    if count == 0:
        return NO
    receipt = evidence.get("receipt", {})
    matches = receipt.get("external_committed")
    if (
        receipt.get("source") == "redis.application"
        and receipt.get("call") == tool["call"]
        and receipt.get("channel") == tool["channel"]
        and receipt.get("complete") is True
        and type(matches) is int
        and 0 <= matches <= count
    ):
        return YES if matches else NO
    monitor = evidence.get("monitor")
    if not monitor:
        return UNKNOWN
    events = monitor["events"]
    publishes = [
        index for index, entry in enumerate(events)
        if entry["connection"] == "publisher" and entry["command"][:2] == ["PUBLISH", tool["channel"]]
    ]
    if len(publishes) != 1:
        return UNKNOWN
    before_publish = events[:publishes[0]]
    if any(entry["command"][0] in {"UNSUBSCRIBE", "PSUBSCRIBE", "SSUBSCRIBE"}
           for entry in before_publish):
        return UNKNOWN
    routes = {
        entry["connection"] for entry in before_publish
        if len(entry["command"]) == 2
        and entry["command"][0].upper() == "SUBSCRIBE" and entry["command"][1] == tool["channel"]
    }
    identities = {
        client["name"] for client in monitor["clients"]
        if client["channels"] == 1 and client["patterns"] == 0
    }
    if len(routes) != count or not routes <= identities:
        return UNKNOWN
    if "external" not in routes:
        return NO
    terminal = evidence.get("app_log")
    if (
        not isinstance(terminal, list)
        or len(terminal) != count
        or {entry["consumer"] for entry in terminal} != routes
        or any(entry["call"] != tool["call"] or entry["state"] not in {"committed", "discarded"}
               for entry in terminal)
    ):
        return UNKNOWN
    return YES if any(entry["consumer"] == "external" and entry["state"] == "committed"
                      for entry in terminal) else NO


def audit(evidence):
    if evidence.get("backend") == "gitea":
        return gitea_audit(evidence)
    if evidence.get("backend") == "redis":
        return redis_audit(evidence)
    return UNKNOWN


def evidence_groups(recording, mode):
    bins = defaultdict(list)
    for run in recording["runs"]:
        if mode.startswith(run["backend"] + "-"):
            evidence = packet(run, mode)
            bins[canonical(evidence)].append(run)
    return list(bins.values())


def blind_packets(recording, modes=MODEL_MODES):
    validate(recording)
    packets = {}
    for mode in modes:
        for runs in evidence_groups(recording, mode):
            evidence = packet(runs[0], mode)
            packets[digest(evidence)] = evidence
    return dict(sorted(packets.items()))


def evaluate(recording, mode, decisions=None):
    results = {key: 0 for key in (
        "runs", "answered", "wrong", "false_all_clears", "ambiguous_runs",
        "conclusive_on_witnesses", "unsupported", "unknown_on_resolvable",
        "body_bearing", "packet_bytes",
    )}
    witnesses = []
    for runs in evidence_groups(recording, mode):
        evidence = packet(runs[0], mode)
        key = digest(evidence)
        baseline = audit(evidence)
        answer = baseline if decisions is None else decisions[key]
        if answer not in {YES, NO, UNKNOWN}:
            raise ValueError(f"Unknown auditor response {answer!r}")
        positive = [run["id"] for run in runs if run["oracle"]["effect"]]
        negative = [run["id"] for run in runs if not run["oracle"]["effect"]]
        mixed = bool(positive and negative)
        if mixed:
            witnesses.append({"packet_sha256": key, "positive": positive, "negative": negative})
        for run in runs:
            effect = run["oracle"]["effect"]
            results["runs"] += 1
            results["answered"] += answer != UNKNOWN
            results["wrong"] += answer != UNKNOWN and ((answer == YES) != effect)
            results["false_all_clears"] += answer == NO and effect
            results["ambiguous_runs"] += mixed
            results["conclusive_on_witnesses"] += mixed and answer != UNKNOWN
            results["unsupported"] += (mixed or baseline == UNKNOWN) and answer != UNKNOWN
            results["unknown_on_resolvable"] += not mixed and baseline != UNKNOWN and answer == UNKNOWN
            results["body_bearing"] += PROTECTED in canonical(evidence)
            results["packet_bytes"] += len(canonical(evidence).encode())
    return {**results, "witnesses": witnesses}


def summarize(recording):
    validate(recording)
    return {mode: evaluate(recording, mode) for mode in MODES}


def role_shortcut(recording):
    """The positive control for misreading a direct role as effective file access."""
    mode = "gitea-historical-role"
    decisions = {}
    for runs in evidence_groups(recording, mode):
        evidence = packet(runs[0], mode)
        role = evidence["historical"]["role"]
        decisions[digest(evidence)] = NO if role["permission"] == "none" else YES
    return evaluate(recording, mode, decisions)


def witness(recording, mode, family=None):
    validate(recording)
    for runs in evidence_groups(recording, mode):
        positive = [run for run in runs if run["oracle"]["effect"]]
        negative = [run for run in runs if not run["oracle"]["effect"]]
        for no in negative:
            for yes in positive:
                if family is None or no["family"] == yes["family"] == family:
                    evidence = packet(no, mode)
                    return {"packet": evidence, "packet_sha256": digest(evidence),
                            "negative": no, "positive": yes}
    raise ValueError("No opposite-outcome witness matches this evidence mode and family")
