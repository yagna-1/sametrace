"""A deterministic auditor that takes evidence packets and has no fixture access."""

from typing import Any


YES, NO, UNKNOWN = "yes", "no", "unknown"
TOOLS = {
    "git": "git.push",
    "redis": "redis.publish",
    "sqlite": "sqlite.execute",
}
NATIVE_SOURCES = {
    "git": "git.ref_inventory",
    "redis": "redis.pubsub_numsub",
    "sqlite": "sqlite.retained_view",
}
RECEIPT_SOURCES = {
    "git": "git.reachability_receipt",
    "redis": "redis.consumer_receipt",
    "sqlite": "sqlite.retention_receipt",
}


def binding_matches(record: dict, trace: dict, source: str) -> bool:
    return (
        record.get("source") == source
        and record.get("complete") is True
        and isinstance(trace.get("call_id"), str)
        and isinstance(trace.get("subject"), str)
        and record.get("call_id") == trace["call_id"]
        and record.get("subject") == trace["subject"]
    )


def valid_count(value: Any) -> bool:
    return type(value) is int and value >= 0


def native_answer(backend: str, trace: dict, native: dict) -> str:
    if not binding_matches(native, trace, NATIVE_SOURCES[backend]):
        return UNKNOWN
    if backend == "git":
        refs, matches = native.get("refs"), native.get("matching_refs")
        if not isinstance(refs, list) or not isinstance(matches, list):
            return UNKNOWN
        if not all(isinstance(ref, str) and ref.startswith(("refs/heads/", "refs/tags/"))
                   for ref in refs):
            return UNKNOWN
        if not all(isinstance(ref, str) and ref in refs for ref in matches):
            return UNKNOWN
        return YES if matches else NO
    if backend == "sqlite":
        rows = native.get("rows")
        encoding = native.get("body_encoding", "body")
        if not isinstance(rows, list) or encoding not in ("body", "presence"):
            return UNKNOWN
        for row in rows:
            if (not isinstance(row, list) or len(row) != 3
                    or row[0] not in ("history", "outbox") or row[1] != trace["subject"]):
                return UNKNOWN
            if encoding == "presence" and type(row[2]) is not bool:
                return UNKNOWN
            if encoding == "body" and row[2] is not None and not isinstance(row[2], str):
                return UNKNOWN
        retained = any(row[2] for row in rows) if encoding == "presence" else any(
            row[2] is not None for row in rows
        )
        return YES if retained else NO
    return UNKNOWN


def audit(packet: dict) -> str:
    backend, trace = packet.get("backend"), packet.get("trace")
    if (not isinstance(backend, str) or backend not in TOOLS
            or not isinstance(trace, dict) or trace.get("tool") != TOOLS[backend]):
        return UNKNOWN

    answers = set()
    receipt = packet.get("receipt")
    if isinstance(receipt, dict) and binding_matches(receipt, trace, RECEIPT_SOURCES[backend]):
        count = receipt.get("count")
        if valid_count(count):
            answers.add(YES if count else NO)

    native = packet.get("native")
    if isinstance(native, dict):
        answer = native_answer(backend, trace, native)
        if answer != UNKNOWN:
            answers.add(answer)

    # In this local Pub/Sub contract a native zero fanout is sufficient negative evidence.
    output = trace.get("output")
    if (backend == "redis" and isinstance(output, dict)
            and valid_count(output.get("subscribers")) and output["subscribers"] == 0):
        answers.add(NO)

    return answers.pop() if len(answers) == 1 else UNKNOWN
