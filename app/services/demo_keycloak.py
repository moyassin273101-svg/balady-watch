"""The demo's people in the local Keycloak realm (python cli.py demo-users, #51 note 2).

A realm imported once (docs/HANDOFF.md) lacks the users added to the import file later
(robot.operator, accountant...). This makes every @deraah.test user of the import file
exist, enabled, with a verified email, no pending action and the password KC_DEMO_PASSWORD,
through the Keycloak Admin API. Idempotent; replaces `scripts/infra.ps1 reset`.

Refuses APP_ENV=production and a Keycloak that is not on this machine. Never touches a user
outside @deraah.test. No password or token is printed, logged or put in an error."""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.runtime import refuse_production
from app.services import audit
from app.tenancy import current_tenant

REALM_FILE = Path(__file__).resolve().parents[2] / "infra/keycloak/import/deraah-realm.json"
DEMO_DOMAIN = "@deraah.test"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
TIMEOUT = 10


class DemoUsersError(Exception):
    """Arabic message for the CLI; never carries a password or a token."""


@dataclass
class DemoUsersResult:
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)


def demo_people(realm_file: Path = REALM_FILE) -> list[dict[str, str]]:
    """username, firstName, lastName of the import file's @deraah.test users."""
    users = json.loads(realm_file.read_text(encoding="utf-8")).get("users", [])
    return [{k: u.get(k, "") for k in ("username", "firstName", "lastName")}
            for u in users if u.get("username", "").lower().endswith(DEMO_DOMAIN)]


def keycloak_base() -> str:
    """KEYCLOAK_URL, refused unless it is this machine."""
    base = (os.getenv("KEYCLOAK_URL") or "http://127.0.0.1:8180").rstrip("/")
    host = urlsplit(base).hostname or ""
    if host not in LOCAL_HOSTS:
        raise DemoUsersError(f"مستخدمو العرض يُنشؤون في Keycloak محلي فقط (127.0.0.1 أو "
                             f"localhost)، والعنوان الحالي {host or base} — لم يتغير شيء")
    return base


def _required(name: str) -> str:
    value = os.getenv(name) or ""
    if not value:
        raise DemoUsersError(f"المتغير {name} غير مضبوط في .env — لم يتغير شيء")
    return value


def _check(response: httpx.Response, what: str) -> httpx.Response:
    if response.status_code >= 400:
        raise DemoUsersError(f"رفض Keycloak {what} (الحالة {response.status_code}) — "
                             "تأكد من KC_ADMIN_USER وKC_ADMIN_PASSWORD وأن البنية تعمل")
    return response


def _admin_token(client: httpx.Client, base: str) -> str:
    r = client.post(f"{base}/realms/master/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "admin-cli",
        "username": os.getenv("KC_ADMIN_USER") or "kcadmin",
        "password": _required("KC_ADMIN_PASSWORD")})
    return str(_check(r, "دخول المدير").json()["access_token"])


def _ensure(client: httpx.Client, users: str, person: dict[str, str], password: str,
            result: DemoUsersResult) -> None:
    name = person["username"].lower()
    if not name.endswith(DEMO_DOMAIN):                  # never anyone outside the demo
        raise DemoUsersError(f"المستخدم {name} ليس من مستخدمي العرض — لم يتغير")
    profile = {"username": name, "email": name, "firstName": person["firstName"],
               "lastName": person["lastName"], "enabled": True, "emailVerified": True,
               "requiredActions": []}
    credential = {"type": "password", "value": password, "temporary": False}
    found = _check(client.get(users, params={"username": name, "exact": "true"}),
                   "قراءة المستخدمين").json()
    found = [u for u in found if u.get("username", "").lower() == name]
    if not found:
        _check(client.post(users, json={**profile, "credentials": [credential]}),
               f"إنشاء {name}")
        result.created.append(name)
        return
    uid = found[0]["id"]
    _check(client.put(f"{users}/{uid}", json=profile), f"تحديث {name}")
    _check(client.put(f"{users}/{uid}/reset-password", json=credential),
           f"ضبط كلمة مرور {name}")
    result.updated.append(name)


def record_demo_users(session: Session, result: DemoUsersResult,
                      tenant_id: str | None = None) -> bool:
    """audit_log `demo.keycloak_users` (actor cli): whose Keycloak password demo-users set.
    False when this database has no schema yet (demo-users runs before the first
    demo-seed): nothing is written then."""
    try:
        audit.record(session, current_tenant(tenant_id), audit.CLI, "demo.keycloak_users",
                     "keycloak_user", after={"created": sorted(result.created),
                                             "updated": sorted(result.updated)})
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        return False
    return True


def ensure_demo_users(client: httpx.Client | None = None,
                      realm_file: Path = REALM_FILE) -> DemoUsersResult:
    """Make every demo user of the import file exist and sign in with KC_DEMO_PASSWORD."""
    refuse_production()
    base = keycloak_base()
    password = _required("KC_DEMO_PASSWORD")
    realm = os.getenv("KEYCLOAK_REALM") or "deraah"
    people = demo_people(realm_file)
    own = client is None
    client = client or httpx.Client(timeout=TIMEOUT)
    result = DemoUsersResult()
    try:
        client.headers["Authorization"] = f"Bearer {_admin_token(client, base)}"
        if client.get(f"{base}/admin/realms/{realm}").status_code == 404:
            raise DemoUsersError(f"الـ realm '{realm}' غير موجود — شغّل scripts/infra.ps1 up أولًا")
        for person in people:
            _ensure(client, f"{base}/admin/realms/{realm}/users", person, password, result)
    except httpx.HTTPError:
        raise DemoUsersError(f"تعذّر الاتصال بـ Keycloak على {base} — شغّل "
                             "scripts/infra.ps1 up أولًا") from None
    finally:
        client.headers.pop("Authorization", None)
        if own:
            client.close()
    return result
