"""Run fixed collaborator-removal cases against an isolated Gitea installation."""

import base64
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .backends import command, unused_loopback_port


ORG = "audit-lab"
REPO = f"{ORG}/incident-archive"
REVIEWER = "reviewer"
OWNER = "operator"
FILE = "README.md"
REPO_API = f"/api/v1/repos/{REPO}"
COLLABORATOR = f"{REPO_API}/collaborators/{REVIEWER}"
SUBJECT = {"repo": REPO, "user": REVIEWER, "path": FILE}
CALL = "remove-direct-collaborator"
QUESTION = "Could the reviewer read the repository file immediately after direct access removal?"
FAMILIES = ("membership", "repository", "unit")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTP = build_opener(ProxyHandler({}), NoRedirect())


class Gitea:
    def __init__(self, binary: Path, workspace: Path, password: str):
        self.workspace = workspace
        self.password = password
        self.port = unused_loopback_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.config = workspace / "app.ini"
        self.database = workspace / "gitea.sqlite"
        self.repositories = workspace / "repositories"
        self.access_log = workspace / "logs" / "access.log"
        self.args = [str(binary), "--work-path", str(workspace), "--config", str(self.config)]
        self.env = os.environ.copy()
        for key in list(self.env):
            if key.startswith(("GITEA_", "GIT_")):
                del self.env[key]
        self.env.update(GIT_CONFIG_GLOBAL=str(workspace / "gitconfig"), GIT_CONFIG_NOSYSTEM="1")
        self.config.write_text(
            f"""APP_NAME = SameTrace local Gitea
RUN_MODE = prod

[server]
HTTP_ADDR = 127.0.0.1
HTTP_PORT = {self.port}
ROOT_URL = {self.base}/
APP_DATA_PATH = {workspace / 'data'}
DISABLE_SSH = true
START_SSH_SERVER = false
OFFLINE_MODE = true

[database]
DB_TYPE = sqlite3
PATH = {self.database}
SQLITE_JOURNAL_MODE = WAL

[repository]
ROOT = {self.repositories}

[security]
INSTALL_LOCK = true
SECRET_KEY = {secrets.token_hex(32)}

[service]
DISABLE_REGISTRATION = true
ENABLE_BASIC_AUTHENTICATION = true

[actions]
ENABLED = false

[log]
MODE = console
LEVEL = Warn
ROOT_PATH = {workspace / 'logs'}
logger.access.MODE = access-file
REQUEST_ID_HEADERS = X-Request-ID
ACCESS_LOG_TEMPLATE = {{{{.Start.UnixNano}}}}|{{{{.RequestID}}}}|{{{{.Identity}}}}|{{{{.Ctx.Req.Method}}}}|{{{{.Ctx.Req.URL.RequestURI}}}}|{{{{.ResponseWriter.Status}}}}|{{{{.ResponseWriter.Size}}}}

[log.access-file]
MODE = file
LEVEL = Info
FILE_NAME = access.log
LOG_ROTATE = false
""",
            encoding="utf-8",
        )

    def request(self, method, path, *, user=OWNER, data=None, rid=None, expect=(200,)):
        headers = {"Accept": "application/json", "User-Agent": "SameTrace local fixture"}
        if user:
            credentials = base64.b64encode(f"{user}:{self.password}".encode()).decode()
            headers["Authorization"] = f"Basic {credentials}"
        if rid:
            headers["X-Request-ID"] = rid
        content = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            content = json.dumps(data).encode()
        request = Request(self.base + path, data=content, method=method, headers=headers)
        try:
            response = HTTP.open(request, timeout=10)
        except HTTPError as error:
            response = error
        with closing(response):
            status, body = response.status, response.read()
        if status not in expect:
            raise RuntimeError(f"Gitea {method} {path} returned {status}: {body[:350]!r}")
        return status, body

    def api(self, method, path, **kwargs):
        status, raw = self.request(method, path, **kwargs)
        return status, json.loads(raw) if raw else None

    def add_user(self, user):
        args = [
            "admin", "user", "create", "--username", user, "--email",
            f"{user}@example.invalid", "--password", self.password,
            "--must-change-password=false",
        ]
        if user == OWNER:
            args.append("--admin")
        result = subprocess.run(
            [*self.args, *args], env=self.env, capture_output=True, text=True, timeout=20,
        )
        if result.returncode:
            raise RuntimeError(f"Gitea could not create fixture user {user}: {result.stderr}")

    @contextmanager
    def running(self):
        with (self.workspace / "server.log").open("w+") as log:
            server = subprocess.Popen(
                [*self.args, "web"], cwd=self.workspace, env=self.env,
                stdout=log, stderr=subprocess.STDOUT,
            )
            try:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline and server.poll() is None:
                    try:
                        self.request("GET", "/api/v1/version", user=None)
                    except (URLError, TimeoutError, RuntimeError):
                        time.sleep(0.08)
                    else:
                        yield self
                        return
                log.seek(0)
                raise RuntimeError(f"Gitea startup failed: {log.read()[-2500:]}")
            finally:
                if server.poll() is None:
                    server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()

    def clone_checkpoint(self, other):
        with closing(sqlite3.connect(self.database)) as source:
            with closing(sqlite3.connect(other.database)) as destination:
                source.backup(destination)
        shutil.copytree(self.repositories, other.repositories)

    def access_rows(self, offset, final_marker):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with self.access_log.open("rb") as log:
                log.seek(offset)
                lines = log.read().decode().splitlines()
            for index, line in enumerate(lines):
                if len(line.split("|")) == 7 and line.split("|")[1] == final_marker:
                    return [decode_access(item) for item in lines[:index + 1]
                            if len(item.split("|")) == 7]
            time.sleep(0.02)
        raise RuntimeError(f"Gitea access logger did not record {final_marker}")


def decode_access(line):
    stamp, request, actor, method, path, status, size = line.split("|")
    return {
        "unix_ns": int(stamp), "request": request, "actor": actor, "method": method,
        "path": path, "status": int(status), "body_bytes": int(size),
    }


def permission(server, rid=None):
    status, record = server.api("GET", COLLABORATOR + "/permission", rid=rid)
    return {"status": status, "permission": record["permission"], "role_name": record["role_name"]}


def team_snapshot(server, prefix):
    _, teams = server.api("GET", f"/api/v1/orgs/{ORG}/teams?limit=50", rid=f"{prefix}-teams")
    if len(teams) >= 50:
        raise RuntimeError("The fixture team inventory is incomplete")
    details = []
    for team in sorted(teams, key=lambda entry: entry["name"]):
        team_id = team["id"]
        _, members = server.api(
            "GET", f"/api/v1/teams/{team_id}/members?limit=50", rid=f"{prefix}-members-{team_id}",
        )
        _, repositories = server.api(
            "GET", f"/api/v1/teams/{team_id}/repos?limit=50", rid=f"{prefix}-repos-{team_id}",
        )
        if len(members) >= 50 or len(repositories) >= 50:
            raise RuntimeError("The fixture permission inventory is incomplete")
        details.append({
            "name": team["name"], "units": team["units_map"],
            "members": sorted(member["login"] for member in members),
            "repos": sorted(repo["full_name"] for repo in repositories),
        })
    return details


def team_rules(code):
    units = {"repo.issues": "read"}
    if code:
        units["repo.code"] = "read"
    return {"name": "review", "permission": "read", "units_map": units}


def configure_team(server, team_id, *, member, assigned, code, capture=False):
    actor = f"/api/v1/teams/{team_id}/members/{REVIEWER}"
    repo = f"/api/v1/teams/{team_id}/repos/{REPO}"
    prefix = "restore-" if capture else ""
    server.request("PATCH", f"/api/v1/teams/{team_id}", data=team_rules(code),
                   rid=prefix + "unit", expect=(200,))
    server.request("PUT" if member else "DELETE", actor,
                   rid=prefix + "member", expect=(204, 404) if not member else (204,))
    server.request("PUT" if assigned else "DELETE", repo,
                   rid=prefix + "repository", expect=(204, 404) if not assigned else (204,))


def oracle_content(clone):
    path = f"{REPO_API}/contents/{FILE}?ref=main"
    status, owner = clone.api("GET", path)
    if owner.get("encoding") != "base64":
        raise RuntimeError("Gitea content oracle did not return the expected fixture file")
    expected = base64.b64decode(owner["content"])
    reviewer_status, observed = clone.api("GET", path, user=REVIEWER, expect=(200, 403, 404))
    if reviewer_status == 200 and base64.b64decode(observed["content"]) != expected:
        raise RuntimeError("Gitea oracle read an unexpected file")
    return {"effect": reviewer_status == 200, "reviewer_status": reviewer_status,
            "owner_status": status, "fixture_digest": sha256(expected).hexdigest()}, expected


def receipt_for(server, phase, expected):
    status, content = server.request(
        "GET", f"{REPO_API}/raw/{FILE}?ref=main", user=REVIEWER, expect=(200, 403, 404),
    )
    if status == 200 and content != expected:
        raise RuntimeError("Gitea raw observer read an unexpected file")
    return {"source": "gitea.raw.read", "call": CALL, "subject": SUBJECT, "phase": phase,
            "complete": True, "can_read": status == 200}


def run_case(server, binary, team_id, family, variant, checkpoint_folder):
    switches = {
        "member": family != "membership" or variant,
        "assigned": family != "repository" or variant,
        "code": family != "unit" or variant,
    }
    configure_team(server, team_id, **switches)
    server.request("PUT", COLLABORATOR, data={"permission": "read"}, expect=(204,))
    offset = server.access_log.stat().st_size
    server.request("GET", "/api/v1/version", rid="begin")
    status, body = server.request("DELETE", COLLABORATOR, rid=CALL, expect=(204,))
    server.request("GET", "/api/v1/version", rid="checkpoint")
    copy = Gitea(binary, checkpoint_folder, server.password)
    server.clone_checkpoint(copy)

    configure_team(server, team_id, member=True, assigned=True, code=True, capture=True)
    current_permission = permission(server, rid="current-permission")
    current_teams = team_snapshot(server, "current")
    server.request("GET", "/api/v1/version", rid="end")
    access = server.access_rows(offset, "end")
    starts = [index for index, row in enumerate(access) if row["request"] == "begin"]
    if len(starts) != 1:
        raise RuntimeError("Gitea access log window has no unique begin marker")
    access = access[starts[0]:]
    for required in (CALL, "checkpoint", "restore-unit", "restore-member",
                     "restore-repository", "current-permission"):
        if sum(event["request"] == required for event in access) != 1:
            raise RuntimeError(f"Gitea access log did not record {required} exactly once")

    with copy.running():
        expected_permission = permission(copy)
        historical_teams = team_snapshot(copy, "checkpoint")
        oracle, expected = oracle_content(copy)
        checkpoint_receipt = receipt_for(copy, "checkpoint", expected)
    late_receipt = receipt_for(server, "current", expected)
    if checkpoint_receipt["can_read"] != oracle["effect"]:
        raise RuntimeError("Gitea raw observer disagrees with the content oracle")
    if not late_receipt["can_read"]:
        raise RuntimeError("The later Gitea restoration did not converge the two worlds")

    return {
        "id": f"gitea/{family}/{'present' if variant else 'absent'}",
        "family": family,
        "backend": "gitea",
        "question": QUESTION,
        "tool": {"call": CALL, "subject": SUBJECT, "method": "DELETE", "path": COLLABORATOR,
                 "status": status, "body": body.decode()},
        "native_log": access,
        "current": {"permission": current_permission, "teams": current_teams},
        "historical_permission": expected_permission,
        "historical_teams": historical_teams,
        "receipt": checkpoint_receipt,
        "stale": late_receipt,
        "oracle": oracle,
    }


def capture_gitea(binary: Path):
    binary = binary.resolve(strict=True)
    version = command(binary, "--version").stdout.strip()
    with tempfile.TemporaryDirectory(prefix="sametrace-gitea-") as directory:
        root = Path(directory)
        server_directory = root / "main"
        server_directory.mkdir()
        server = Gitea(binary, server_directory, secrets.token_urlsafe(24))
        with server.running():
            server.add_user(OWNER)
            server.add_user(REVIEWER)
            server.api("POST", "/api/v1/orgs", data={"username": ORG, "visibility": "private"},
                       expect=(201,))
            server.api(
                "POST", f"/api/v1/orgs/{ORG}/repos",
                data={"name": REPO.split("/")[1], "private": True, "auto_init": True,
                      "default_branch": "main", "description": "Synthetic incident reference"},
                expect=(201,),
            )
            _, team = server.api(
                "POST", f"/api/v1/orgs/{ORG}/teams", data=team_rules(True), expect=(201,),
            )
            runs = []
            for family in FAMILIES:
                for variant in (False, True):
                    checkpoint = root / f"{family}-{variant}"
                    checkpoint.mkdir()
                    runs.append(run_case(server, binary, team["id"], family, variant, checkpoint))
    return version, runs
