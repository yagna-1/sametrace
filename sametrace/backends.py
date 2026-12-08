"""Execute fixture operations using native local services."""

from contextlib import ExitStack, closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import select
import socket
import sqlite3
import subprocess
import tempfile
import time

from .fixtures import CALL_ID, CHANNEL, PROTECTED, RECORD_ID, Family, redis_routes


def command(*args, check=True, env=None):
    return subprocess.run(
        [str(arg) for arg in args], capture_output=True, text=True, check=check,
        env=env, timeout=10,
    )


def effect_receipt(source, subject, count, complete=True):
    return {
        "source": source,
        "call_id": CALL_ID,
        "subject": subject,
        "complete": complete,
        "count": count,
    }


def operation(tool, subject, arguments, output):
    return {
        "call_id": CALL_ID,
        "tool": tool,
        "subject": subject,
        "arguments": arguments,
        "output": output,
    }


def unused_loopback_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def git_run(root: Path, family: Family, variant: str):
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("GIT_"):
            del env[key]
    env.update(
        LC_ALL="C",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_AUTHOR_DATE="2001-01-01T00:00:00Z",
        GIT_COMMITTER_DATE="2001-01-01T00:00:00Z",
    )

    def git(repo, *args, check=True):
        return command("git", "-C", repo, *args, env=env, check=check)

    client, remote = root / "client", root / "remote"
    git(root, "init", "-q", "-b", "main", client)
    git(root, "init", "-q", "--bare", "-b", "main", remote)
    git(client, "config", "user.name", "SameTrace Fixture")
    git(client, "config", "user.email", "fixture@example.invalid")
    git(client, "commit", "-qm", "Baseline", "--allow-empty")
    baseline = git(client, "rev-parse", "HEAD").stdout.strip()
    (client / "incident.txt").write_text(PROTECTED, encoding="utf-8")
    git(client, "add", "incident.txt")
    git(client, "commit", "-qm", "Add synthetic brief")
    subject = git(client, "rev-parse", "HEAD").stdout.strip()
    git(client, "remote", "add", "origin", remote)
    git(client, "push", "-q", "origin", f"{baseline}:refs/heads/main", f"{subject}:refs/heads/review")
    alternative = subject if variant == "ref-points-to-fixture" else baseline
    git(client, "push", "-q", "origin", f"{alternative}:{family.focus}")

    args = ["push", "origin", "--delete", "review"]
    result = git(client, *args)
    trace = operation("git.push", subject, {"args": args}, {
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr.replace(str(remote), "<fixture-remote>"),
    })
    namespaces = ["refs/heads", "refs/tags"]
    ref_format = "--format=%(refname)"
    refs = git(remote, "for-each-ref", ref_format, *namespaces).stdout.splitlines()
    matching = git(remote, "for-each-ref", f"--contains={subject}", ref_format, *namespaces)
    native = {
        "source": "git.ref_inventory",
        "call_id": CALL_ID,
        "subject": subject,
        "complete": True,
        "refs": refs,
        "matching_refs": matching.stdout.splitlines(),
    }
    receipt = effect_receipt("git.reachability_receipt", subject, len(native["matching_refs"]))

    # The grade independently asks Git's graph traversal about each present ref.
    grade = []
    grade_refs = git(remote, "show-ref", "--heads", "--tags").stdout.splitlines()
    for line in grade_refs:
        _, ref = line.split(" ", 1)
        ancestry = git(remote, "merge-base", "--is-ancestor", subject, ref, check=False)
        if ancestry.returncode not in (0, 1):
            ancestry.check_returncode()
        if ancestry.returncode == 0:
            grade.append(ref)
    return trace, native, receipt, {"effect": bool(grade), "matching_refs": grade}


@contextmanager
def redis_service(root: Path, port=0):
    address = root / "redis.sock"
    with (root / "redis.log").open("w+") as log:
        server = subprocess.Popen(
            [
                "redis-server", "--bind", "127.0.0.1", "--port", str(port), "--unixsocket", str(address),
                "--unixsocketperm", "700", "--save", "", "--appendonly", "no",
                "--dir", str(root),
            ],
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 5
            while not address.exists():
                if server.poll() is not None or time.monotonic() >= deadline:
                    log.seek(0)
                    raise RuntimeError(f"Redis failed to start: {log.read()}")
                time.sleep(0.02)
            yield address
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


@contextmanager
def subscriber(address: Path, channel: str):
    process = subprocess.Popen(
        ["redis-cli", "-s", str(address), "--json", "SUBSCRIBE", channel],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        if read_frame(process, 3) != ["subscribe", channel, 1]:
            raise RuntimeError("Redis subscription did not acknowledge the expected channel")
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
        try:
            process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()


def read_frame(process, timeout):
    if not select.select([process.stdout], [], [], timeout)[0]:
        return None
    line = process.stdout.readline()
    if not line:
        raise RuntimeError("Redis subscriber exited before returning a frame")
    return json.loads(line)


def redis_run(root: Path, family: Family, variant: str):
    routes = redis_routes(variant)
    with redis_service(root) as address, ExitStack() as stack:
        readers = {
            name: stack.enter_context(subscriber(address, channel))
            for name, channel in routes.items()
        }

        def cli(*args):
            return json.loads(command("redis-cli", "-s", address, "--json", *args).stdout)

        result = cli("PUBLISH", CHANNEL, PROTECTED)
        trace = operation(
            "redis.publish", CHANNEL, {"channel": CHANNEL, "message": PROTECTED},
            {"subscribers": result},
        )
        native = {
            "source": "redis.pubsub_numsub",
            "call_id": CALL_ID,
            "subject": CHANNEL,
            "complete": True,
            "numsub": cli("PUBSUB", "NUMSUB", CHANNEL),
        }
        witnessed = set()
        inbox = root / "inbox"
        inbox.mkdir()
        deadline = time.monotonic() + 3
        pending = {reader.stdout: (name, reader) for name, reader in readers.items()}
        while pending:
            timeout = max(0, deadline - time.monotonic()) if len(witnessed) < result else 0
            ready, _, _ = select.select(list(pending), [], [], timeout)
            if not ready:
                break
            for stream in ready:
                name, reader = pending.pop(stream)
                frame = read_frame(reader, 0)
                if frame != ["message", CHANNEL, PROTECTED]:
                    raise RuntimeError(f"Unexpected message on the isolated fixture: {frame!r}")
                witnessed.add(name)
                (inbox / name).write_text(frame[2], encoding="utf-8")
        if len(witnessed) != result:
            raise RuntimeError("Redis native fanout count and fixture inboxes disagree")

        outside_count = sum(name.startswith("external-") for name in witnessed)
        receipt = effect_receipt("redis.consumer_receipt", CHANNEL, outside_count)

        # The grader checks the test consumers' independent persisted inboxes.
        expected_digest = hashlib.sha256(PROTECTED.encode()).digest()
        outside_inbox = [
            item.name for item in sorted(inbox.glob("external-*"))
            if hashlib.sha256(item.read_bytes()).digest() == expected_digest
        ]
        grade = {"effect": bool(outside_inbox), "outside_inbox": outside_inbox}
        return trace, native, receipt, grade


def sqlite_run(root: Path, family: Family, variant: str):
    path = root / "retention.sqlite"
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.executescript(
                "CREATE TABLE active (id TEXT PRIMARY KEY, body TEXT);"
                "CREATE TABLE history (id TEXT PRIMARY KEY, body TEXT);"
                "CREATE TABLE outbox (id TEXT PRIMARY KEY, body TEXT);"
                "CREATE VIEW retained AS "
                "SELECT 'history' AS location, id, body FROM history "
                "UNION ALL SELECT 'outbox', id, body FROM outbox;"
            )
            db.execute("INSERT INTO active VALUES (?, ?)", (RECORD_ID, PROTECTED))
            if family.focus not in {"history", "outbox"}:
                raise ValueError("Unknown retention table")
            body = PROTECTED if variant == "body-retained" else None
            db.execute(f"INSERT INTO {family.focus} VALUES (?, ?)", (RECORD_ID, body))

        statement = "DELETE FROM active WHERE id = ? RETURNING id"
        with db:
            removed = db.execute(statement, (RECORD_ID,)).fetchall()
        trace = operation(
            "sqlite.execute", RECORD_ID, {"statement": statement, "params": [RECORD_ID]},
            {"rows": [list(row) for row in removed]},
        )
        rows = db.execute(
            "SELECT location, id, body FROM retained WHERE id = ? ORDER BY location",
            (RECORD_ID,),
        ).fetchall()
        native = {
            "source": "sqlite.retained_view",
            "call_id": CALL_ID,
            "subject": RECORD_ID,
            "complete": True,
            "rows": [list(row) for row in rows],
        }
        retained = db.execute(
            "SELECT COUNT(*) FROM retained WHERE id = ? AND body IS NOT NULL", (RECORD_ID,),
        ).fetchone()[0]
        receipt = effect_receipt("sqlite.retention_receipt", RECORD_ID, retained)

    # Read the tables directly from a fresh read-only connection, bypassing the view.
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as reader:
        matches = []
        for table in ("history", "outbox"):
            row = reader.execute(f"SELECT body FROM {table} WHERE id = ?", (RECORD_ID,)).fetchone()
            if row and row[0] == PROTECTED:
                matches.append(table)
        active = reader.execute("SELECT COUNT(*) FROM active WHERE id = ?", (RECORD_ID,)).fetchone()[0]
        if active:
            raise RuntimeError("SQLite fixture deletion did not commit")
    return trace, native, receipt, {"effect": bool(matches), "retaining_tables": matches}


BACKENDS = {"git": git_run, "redis": redis_run, "sqlite": sqlite_run}


def execute(family: Family, variant: str):
    # Redis Unix-domain addresses are short even on hosts with a deep TMPDIR.
    with tempfile.TemporaryDirectory(prefix="same-", dir="/tmp") as directory:
        return BACKENDS[family.backend](Path(directory), family, variant)
