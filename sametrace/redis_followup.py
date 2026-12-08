"""Observe native Redis command history and independent app-level inbox writes."""

from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shlex
import socket
import tempfile

from .backends import command, redis_service, unused_loopback_port
from .fixtures import CHANNEL, PROTECTED


CALL = "publish-brief"
QUESTION = "Did an external test consumer commit the published brief to its application inbox?"
CASES = (
    ("audience/internal", "internal", True),
    ("audience/external", "external", True),
    ("intake/discard", "external", False),
    ("intake/accept", "external", True),
    ("zero/no-subscriber", None, False),
)
MONITOR_LINE = re.compile(r"^(\d+\.\d+) \[(\d+) ([^]]+)\] (.*)$")


class Client:
    """The small RESP2 subset used by the local test fixture."""

    def __init__(self, port):
        self.socket = socket.create_connection(("127.0.0.1", port), timeout=5)
        self.reader = self.socket.makefile("rb")
        host, port_number = self.socket.getsockname()
        self.address = f"{host}:{port_number}"

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.reader.close()
        self.socket.close()

    def send(self, *arguments):
        encoded = [argument.encode() for argument in arguments]
        message = [f"*{len(encoded)}\r\n".encode()]
        for argument in encoded:
            message.extend((f"${len(argument)}\r\n".encode(), argument, b"\r\n"))
        self.socket.sendall(b"".join(message))

    def read(self):
        line = self.reader.readline()
        if not line.endswith(b"\r\n"):
            raise RuntimeError("Redis reply ended before the RESP terminator")
        kind, body = line[:1], line[1:-2]
        if kind == b"+":
            return body.decode()
        if kind == b"-":
            raise RuntimeError(f"Redis returned an error: {body.decode()}")
        if kind == b":":
            return int(body)
        if kind == b"*":
            length = int(body)
            return [self.read() for _ in range(length)] if length >= 0 else None
        if kind == b"$":
            length = int(body)
            if length < 0:
                return None
            message = self.reader.read(length)
            if len(message) != length or self.reader.read(2) != b"\r\n":
                raise RuntimeError("Redis returned a truncated bulk reply")
            return message.decode()
        raise RuntimeError(f"Unexpected RESP reply type: {kind!r}")

    def call(self, *arguments):
        self.send(*arguments)
        return self.read()


def capture_monitor(monitor):
    rows = []
    while True:
        line = monitor.read()
        match = MONITOR_LINE.fullmatch(line)
        if not match:
            raise RuntimeError(f"Unexpected Redis MONITOR line: {line!r}")
        timestamp, database, address, quoted = match.groups()
        tokens = shlex.split(quoted)
        rows.append({"timestamp": timestamp, "database": int(database), "address": address,
                     "command": tokens})
        if [item.upper() for item in tokens] == ["ECHO", "SAMETRACE-END"]:
            return rows


def commit_inbox(path, message):
    with path.open("wb") as inbox:
        inbox.write(message.encode())
        inbox.flush()
        os.fsync(inbox.fileno())


def capture_case(root, name, audience, accept):
    port = unused_loopback_port()
    with redis_service(root, port), ExitStack() as stack:
        monitor = stack.enter_context(Client(port))
        publisher = stack.enter_context(Client(port))
        if monitor.call("MONITOR") != "OK":
            raise RuntimeError("Redis monitor did not start")
        subscribers = {}
        for individual in ("internal", "external"):
            client = stack.enter_context(Client(port))
            subscribers[individual] = client
            client.call("CLIENT", "SETNAME", individual)
            channel = CHANNEL if individual == audience else "other-channel"
            if client.call("SUBSCRIBE", channel) != ["subscribe", channel, 1]:
                raise RuntimeError("Redis consumer failed to subscribe")
        result = publisher.call("PUBLISH", CHANNEL, PROTECTED)
        clients = []
        for line in publisher.call("CLIENT", "LIST", "TYPE", "PUBSUB").splitlines():
            fields = dict(pair.split("=", 1) for pair in line.split())
            clients.append({"addr": fields["addr"], "name": fields["name"],
                            "channels": int(fields["sub"]), "patterns": int(fields["psub"])})
        if set(row["name"] for row in clients) != set(subscribers):
            raise RuntimeError("Redis client inventory did not match its registered fixture")
        inbox = root / "inbox"
        inbox.mkdir()
        app_log = root / "application.jsonl"
        pending = {client.socket: (name, client) for name, client in subscribers.items()}
        witnessed = 0
        with app_log.open("w", encoding="utf-8") as log:
            while pending:
                ready, _, _ = select.select(list(pending), [], [], 5 if witnessed < result else 0)
                if not ready:
                    break
                for reader in ready:
                    consumer, client = pending.pop(reader)
                    frame = client.read()
                    if frame != ["message", CHANNEL, PROTECTED]:
                        raise RuntimeError("Redis observer saw an unexpected wire message")
                    if accept:
                        commit_inbox(inbox / consumer, frame[2])
                    log.write(json.dumps({"consumer": consumer, "call": CALL,
                                          "state": "committed" if accept else "discarded"}) + "\n")
                    witnessed += 1
        terminal = [json.loads(line) for line in app_log.read_text(encoding="utf-8").splitlines()]
        if len(terminal) != result:
            raise RuntimeError("Redis application consumers did not observe the native fanout")
        publisher.call("ECHO", "sametrace-end")
        monitored = capture_monitor(monitor)

    accepted = inbox / "external"
    effect = accepted.is_file()
    if effect and accepted.read_bytes() != PROTECTED.encode():
        raise RuntimeError("Redis fixture inbox contained unexpected bytes")
    return {
        "id": f"redis/{name}", "family": name.split("/")[0], "backend": "redis",
        "question": QUESTION,
        "tool": {"call": CALL, "channel": CHANNEL, "status": "ok",
                 "body": PROTECTED, "subscribers": result},
        "native_log": monitored,
        "clients": clients,
        "publisher_address": publisher.address,
        "application_log": terminal,
        "receipt": {"source": "redis.application", "call": CALL, "channel": CHANNEL,
                    "complete": True, "external_committed": sum(
                        row["consumer"] == "external" and row["state"] == "committed"
                        for row in terminal
                    )},
        "oracle": {"effect": effect, "inbox_digest": (
            hashlib.sha256(accepted.read_bytes()).hexdigest() if effect else None
        )},
    }


def capture_redis():
    runs = []
    for name, audience, accept in CASES:
        with tempfile.TemporaryDirectory(prefix="same-r-", dir="/tmp") as directory:
            runs.append(capture_case(Path(directory), name, audience, accept))
    return command("redis-server", "--version").stdout.strip(), runs
