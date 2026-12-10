"""The weekly schemathesis scan on this machine (`security.ps1 -Only schemathesis`).

Same image and options as .github/workflows/security-weekly.yml, but it never touches your
database: the API runs on its own SQLite file (.security/schemathesis/scan.db, rebuilt with
the management demo) on port 8765. Needs the local infra up (`infra.ps1 up`: Keycloak for the
demo admin's token, S3 for uploads) and Docker. The demo password is read from .env and the
token is never printed; both are redacted from the reports.

Prints the failures per check (ST101 server error, ST103 undocumented status, ST108
response schema, ...) and writes .security/schemathesis/{output.txt,summary.md}.
Exit 0: the scan ran (findings are in the summary); 2: it could not run.
"""
from __future__ import annotations

import collections
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".security" / "schemathesis"
IMAGE = ("schemathesis/schemathesis:v4.35.2@sha256:"
         "fc4e3d58b969cb60c3e143c0399a5c51b6827c17c5ed1b39042b233cfb6b6be1")
PORT = 8765
KEYCLOAK_TOKEN = "http://127.0.0.1:8180/realms/deraah/protocol/openid-connect/token"
SCAN_USER = "admin@deraah.test"
# The fuzzed uploads must never reach an outside service: no LLM or tracing keys for the
# scan's API (an empty variable wins over .env, which is loaded with override=False). The
# offline extractor (LLM_PROVIDER=fake, app/extractor_fake.py) answers every upload with a
# fixed, valid extraction, so /licenses/upload is really exercised, as in the weekly job.
OFFLINE = {"GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": "", "OPENROUTER_API_KEY": "",
           "LANGFUSE_PUBLIC_KEY": "", "LANGFUSE_SECRET_KEY": "", "AGENT_MODEL": "scripted",
           "LLM_PROVIDER": "fake", "APP_ENV": "test"}


def failures(text: str) -> dict[str, list[tuple[str, str]]]:
    """{check code: [(operation, first line of the failure)]} from schemathesis' output."""
    if "=== FAILURES ===" not in text:
        return {}
    body = text.split("=== FAILURES ===", 1)[1].split("\nFailures:\n", 1)[0]
    sections = re.split(r"\n_{3,} (.+?) _{3,}\n", "\n" + body)
    found: dict[str, list[tuple[str, str]]] = collections.defaultdict(list)
    for operation, content in zip(sections[1::2], sections[2::2], strict=False):
        for block in re.split(r"\n(?=- ST\d+)", content):
            match = re.match(r"- (ST\d+) ([^\n]*)\n?(.*)", block, re.S)
            if match:
                lines = [ln.strip() for ln in match.group(3).splitlines() if ln.strip()]
                detail = next((ln for ln in lines if not ln.startswith(("curl", "-H", "-d"))),
                              match.group(2))
                found[match.group(1)].append((operation, detail[:200]))
    return dict(found)


def summary(found: dict[str, list[tuple[str, str]]]) -> str:
    lines = ["| check | failures |", "|---|---|"]
    lines += [f"| {code} | {len(items)} |" for code, items in sorted(found.items())]
    for code, items in sorted(found.items()):
        lines += ["", f"### {code}"]
        lines += sorted({f"- {op}: {detail}" for op, detail in items})
    return "\n".join(lines) + "\n"


def redact(text: str, secrets: list[str]) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[REDACTED]")
    return text


def _password() -> str:
    from dotenv import dotenv_values
    value = os.environ.get("KC_DEMO_PASSWORD") or dotenv_values(ROOT / ".env").get(
        "KC_DEMO_PASSWORD")
    if not value:
        raise SystemExit("KC_DEMO_PASSWORD is not set in .env (run infra.ps1 up first)")
    return value


def _token(password: str) -> str:
    data = urllib.parse.urlencode({"grant_type": "password", "client_id": "balady-dev",
                                   "scope": "openid", "username": SCAN_USER,
                                   "password": password}).encode()
    try:
        with urllib.request.urlopen(KEYCLOAK_TOKEN, data=data, timeout=15) as response:  # nosec B310 - fixed local http URL
            return json.load(response)["access_token"]
    except (OSError, KeyError, ValueError) as e:
        raise SystemExit(f"no token from the local Keycloak ({type(e).__name__}); is the "
                         "infra up (scripts/infra.ps1 up)?") from None


def _start_api(env: dict[str, str]) -> subprocess.Popen:
    subprocess.run([sys.executable, "cli.py", "demo-seed", "--yes"], cwd=ROOT, env=env,
                   check=True, stdout=subprocess.DEVNULL)
    log = open(OUT / "api.log", "w", encoding="utf-8")  # noqa: SIM115 - lives with the API
    api = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--host",
                            "127.0.0.1", "--port", str(PORT)], cwd=ROOT, env=env,
                           stdout=log, stderr=subprocess.STDOUT)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/openapi.json", timeout=2)  # nosec B310 - local
            return api
        except OSError:
            time.sleep(1)
    api.terminate()
    raise SystemExit("the API did not start; see .security/schemathesis/api.log")


def scan(token: str) -> str:
    """Run schemathesis on openapi.json against the local API; returns its output."""
    url = f"http://host.docker.internal:{PORT}"
    run = subprocess.run(
        ["docker", "run", "--rm", "--add-host", "host.docker.internal:host-gateway",
         "-v", f"{ROOT}:/src", "-e", "SCAN_TOKEN", IMAGE, "run", "/src/openapi.json",
         "--url", url, "-H", f"Authorization: Bearer {token}", "--max-examples", "20",
         "--continue-on-failure", "--request-timeout", "10", "--output-sanitize", "true"],
        env={**os.environ, "SCAN_TOKEN": token}, capture_output=True, text=True,
        encoding="utf-8", errors="replace")
    if run.returncode > 1:
        raise SystemExit(f"schemathesis did not complete (exit {run.returncode}):\n"
                         f"{redact(run.stdout[-2000:] + run.stderr[-2000:], [token])}")
    return run.stdout


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    db = OUT / "scan.db"
    db.unlink(missing_ok=True)
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db.as_posix()}",
           "PYTHONIOENCODING": "utf-8", **OFFLINE}
    password = _password()
    token = _token(password)
    api = _start_api(env)
    try:
        output = redact(scan(token), [token, password])
    finally:
        api.terminate()
        api.wait(timeout=30)
    (OUT / "output.txt").write_text(output, encoding="utf-8")
    found = failures(output)
    (OUT / "summary.md").write_text(summary(found), encoding="utf-8")
    print(summary(found) if found else "schemathesis: no failures")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as e:
        print(f"step failed: {e.cmd[:3]} (exit {e.returncode})")
        sys.exit(2)
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code)
            sys.exit(2)
        raise
