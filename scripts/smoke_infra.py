"""Smoke-test the local infrastructure started by `scripts/infra.ps1 up`.

Checks each service does its job, not just that the container is up:
  postgres  app/keycloak/temporal databases exist; each service role logs in
  keycloak  a demo user logs in (realm "deraah"); the token targets balady-api and
            carries no app roles (roles live in the platform DB)
  temporal  the namespace exists (via the admin-tools image on the compose network)
  s3        put/get/delete an object in the documents bucket (SeaweedFS)
  mailpit   an email sent over SMTP shows up in the Mailpit API

Usage:  python scripts/smoke_infra.py      (reads .env from the repo root)
Exit code 0 when every check passes.
"""
import base64
import json
import os
import smtplib
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def check_postgres() -> str:
    import psycopg

    host = "127.0.0.1"  # not localhost: IPv6 first on Windows stalls (see .env.example)
    with psycopg.connect(host=host, port=5432, dbname=env("POSTGRES_DB", "balady"),
                         user=env("POSTGRES_USER", "balady"),
                         password=env("POSTGRES_PASSWORD"), connect_timeout=5) as conn:
        names = {r[0] for r in conn.execute("SELECT datname FROM pg_database")}
    missing = {env("POSTGRES_DB", "balady"), "keycloak", "temporal", "temporal_visibility"} - names
    if missing:
        raise AssertionError(f"missing databases: {sorted(missing)}")
    for db, user, secret in (("keycloak", "keycloak", "KEYCLOAK_DB_PASSWORD"),
                             ("temporal", "temporal", "TEMPORAL_DB_PASSWORD"),
                             ("temporal_visibility", "temporal", "TEMPORAL_DB_PASSWORD")):
        with psycopg.connect(host=host, port=5432, dbname=db, user=user,
                             password=env(secret), connect_timeout=5):
            pass
    return "databases exist; keycloak and temporal roles log in"


# Roles Keycloak gives every user on its own; anything else means someone defined app
# roles in Keycloak, which the locked decisions forbid (AGENTS.md).
KEYCLOAK_BUILTIN_ROLES = {"default-roles-deraah", "offline_access", "uma_authorization"}


def _jwt_claims(token: str) -> dict:
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))


def check_keycloak() -> str:
    base = env("KEYCLOAK_URL", "http://localhost:8180")
    realm = env("KEYCLOAK_REALM", "deraah")
    data = urllib.parse.urlencode({
        "grant_type": "password", "client_id": "balady-dev", "scope": "openid",
        "username": "admin@deraah.test", "password": env("KC_DEMO_PASSWORD"),
    }).encode()
    url = f"{base}/realms/{realm}/protocol/openid-connect/token"
    with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=10) as r:
        token = json.load(r)["access_token"]
    claims = _jwt_claims(token)
    aud = claims.get("aud")
    if "balady-api" not in (aud if isinstance(aud, list) else [aud]):
        raise AssertionError(f"token audience is {aud!r}, expected balady-api")
    roles = set(claims.get("realm_access", {}).get("roles", [])) - KEYCLOAK_BUILTIN_ROLES
    if roles:
        raise AssertionError(f"token carries realm roles {sorted(roles)}; "
                             "roles must live in the platform DB")
    return f"login OK as {claims.get('email')} (aud=balady-api, no app roles)"


def check_temporal() -> str:
    namespace = env("TEMPORAL_NAMESPACE", "balady")
    cmd = ["docker", "compose", "-f", str(ROOT / "infra/docker-compose.yml"),
           "--env-file", str(ROOT / ".env"), "run", "--rm", "--no-deps",
           "--entrypoint", "temporal", "temporal-namespace",
           "operator", "namespace", "describe", "-n", namespace, "--address", "temporal:7233"]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if out.returncode != 0 or namespace not in out.stdout:
        raise AssertionError(f"namespace {namespace!r} not found: {out.stderr.strip()[-300:]}")
    return f"namespace {namespace} registered"


def check_s3() -> str:
    import boto3

    bucket = env("S3_BUCKET", "documents")
    s3 = boto3.client("s3", endpoint_url=env("S3_ENDPOINT", "http://localhost:8333"),
                      aws_access_key_id=env("S3_ACCESS_KEY"),
                      aws_secret_access_key=env("S3_SECRET_KEY"), region_name="us-east-1")
    key = f"smoke/{uuid.uuid4().hex}.txt"
    body = "اختبار تخزين المستندات".encode()
    s3.put_object(Bucket=bucket, Key=key, Body=body)
    got = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    s3.delete_object(Bucket=bucket, Key=key)
    if got != body:
        raise AssertionError("object read back differs from what was written")
    return f"put/get/delete OK in bucket {bucket}"


def check_mailpit() -> str:
    marker = f"BW-SMOKE-{uuid.uuid4().hex[:8]}"
    msg = EmailMessage()
    msg["From"] = "no-reply@balady-watch.local"
    msg["To"] = "admin@deraah.test"
    msg["Subject"] = f"[{marker}] اختبار البريد"
    msg.set_content("رسالة اختبار من smoke_infra.py")
    with smtplib.SMTP(env("SMTP_HOST", "localhost"), int(env("SMTP_PORT", "1025")),
                      timeout=10) as smtp:
        smtp.send_message(msg)
    query = urllib.parse.urlencode({"query": marker})
    for _ in range(10):
        with urllib.request.urlopen(f"http://localhost:8025/api/v1/search?{query}",
                                    timeout=10) as r:
            if json.load(r).get("messages_count", 0) >= 1:
                return "SMTP -> inbox OK"
        time.sleep(0.5)
    raise AssertionError("sent email not found in Mailpit")


CHECKS: list[tuple[str, Callable[[], str]]] = [
    ("postgres", check_postgres),
    ("keycloak", check_keycloak),
    ("temporal", check_temporal),
    ("s3", check_s3),
    ("mailpit", check_mailpit),
]


def main() -> int:
    failed = 0
    for name, fn in CHECKS:
        try:
            print(f"PASS {name:9} {fn()}")
        except Exception as e:  # report every service, not just the first failure
            failed += 1
            print(f"FAIL {name:9} {type(e).__name__}: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
