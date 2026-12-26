"""API authentication, per-role permissions, branch scope and the admin endpoints."""
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import api.main as api_main
from app.models import AuditLog, Branch, Company, License, Region, RenewalJob, User, UserRole
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY, auth

ADMIN = "admin@deraah.test"
OFFICER = "officer@deraah.test"
REGIONAL = "riyadh@deraah.test"
VIEWER = "viewer@deraah.test"
MANAGER = "manager@deraah.test"


@pytest.fixture
def world(session, grant) -> dict[str, int]:
    """Region central = RYD-001 + RYD-002; western = JED-014. One license and one legacy
    job per branch. Users: admin, officer (RYD-001), regional (central), viewer, manager."""
    co = Company(tenant_id=T, name="Demo")
    central = Region(tenant_id=T, code="central", name="الوسطى")
    western = Region(tenant_id=T, code="western", name="الغربية")
    session.add_all([co, central, western])
    session.flush()
    ids = {}
    for code, region in (("RYD-001", central.id), ("RYD-002", central.id),
                         ("JED-014", western.id)):
        b = Branch(tenant_id=T, company_id=co.id, code=code, name=code, region_id=region)
        session.add(b)
        session.flush()
        lic = License(tenant_id=T, branch_id=b.id, type="balady",
                      expiry_date=TODAY + timedelta(days=5))
        session.add(lic)
        session.flush()
        session.add(RenewalJob(tenant_id=T, license_id=lic.id))
        ids[code] = b.id
    session.commit()
    grant(ADMIN, "admin")
    grant(OFFICER, "branch_officer", "branch", "RYD-001")
    grant(REGIONAL, "regional_manager", "region", "central")
    grant(VIEWER, "viewer")
    grant(MANAGER, "licensing_manager")
    return ids


def _codes(rows: list[dict], key: str = "code") -> list[str]:
    return sorted(r[key] for r in rows)


# --- Authentication -------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/me", "/branches", "/licenses", "/regions",
                                  "/renewal-jobs", "/admin/users", "/admin/roles",
                                  "/admin/audit-log"])
def test_every_endpoint_needs_a_token(api_client: TestClient, world: dict[str, int],
                                      path: str) -> None:
    r = api_client.get(path)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    assert r.json()["detail"] == "يجب تسجيل الدخول أولًا"


def test_post_endpoints_need_a_token(api_client: TestClient, world: dict[str, int]) -> None:
    assert api_client.post("/check").status_code == 401
    assert api_client.post("/licenses/upload", data={"branch_code": "RYD-001"},
                           files={"file": ("c.pdf", b"%PDF", "application/pdf")}
                           ).status_code == 401


def test_invalid_token_is_401(api_client: TestClient, world: dict[str, int]) -> None:
    r = api_client.get("/me", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401 and "سجّل الدخول" in r.json()["detail"]


def test_identity_provider_down_is_503(api_client: TestClient, world: dict[str, int]) -> None:
    from api.deps import TokenError, get_verifier

    class Down:
        def verify(self, token: str) -> dict:
            raise TokenError("خدمة تسجيل الدخول غير متاحة", 503)

    api_main.app.dependency_overrides[get_verifier] = Down
    assert api_client.get("/me", headers=auth(ADMIN)).status_code == 503


def test_first_login_without_roles_is_forbidden_but_has_me(api_client: TestClient, world: dict[str,
                                                           int], session: Session) -> None:
    me = api_client.get("/me", headers=auth("stranger@deraah.test"))
    assert me.status_code == 200
    assert me.json()["roles"] == [] and me.json()["permissions"] == []
    r = api_client.get("/branches", headers=auth("stranger@deraah.test"))
    assert r.status_code == 403 and r.json()["detail"] == "غير مسموح لك بتنفيذ هذه العملية"
    assert session.query(User).filter_by(email="stranger@deraah.test").one().keycloak_sub


def test_inactive_user_is_forbidden(api_client: TestClient, world: dict[str, int],
                                    session: Session) -> None:
    session.query(User).filter_by(email=VIEWER).update({"is_active": False})
    session.commit()
    r = api_client.get("/me", headers=auth(VIEWER))
    assert r.status_code == 403 and "موقوف" in r.json()["detail"]


def test_me_lists_roles_with_scope(api_client: TestClient, world: dict[str, int]) -> None:
    body = api_client.get("/me", headers=auth(REGIONAL)).json()
    assert body["email"] == REGIONAL and body["tenant_id"] == T
    assert [(g["role"], g["scope_type"], g["scope_code"]) for g in body["roles"]] == [
        ("regional_manager", "region", "central")]
    assert "assets:read" in body["permissions"]
    assert "assets:create" not in body["permissions"]


# --- Scope ----------------------------------------------------------------------------


@pytest.mark.parametrize("who,expected", [
    (ADMIN, ["JED-014", "RYD-001", "RYD-002"]),
    (VIEWER, ["JED-014", "RYD-001", "RYD-002"]),
    (REGIONAL, ["RYD-001", "RYD-002"]),
    (OFFICER, ["RYD-001"]),
])
def test_branches_and_licenses_follow_scope(api_client: TestClient, world: dict[str, int], who: str,
                                            expected: list[str]) -> None:
    assert _codes(api_client.get("/branches", headers=auth(who)).json()) == expected
    lics = api_client.get("/licenses", headers=auth(who)).json()
    assert _codes(lics, "branch_code") == expected


def test_legacy_jobs_follow_scope(api_client: TestClient, world: dict[str, int]) -> None:
    rows = api_client.get("/renewal-jobs", headers=auth(MANAGER)).json()
    assert len(rows) == 3
    # branch_officer has no legacy_jobs permission at all
    assert api_client.get("/renewal-jobs", headers=auth(OFFICER)).status_code == 403


def _upload(api_client, who: str, code: str):
    return api_client.post("/licenses/upload", headers=auth(who), data={"branch_code": code},
                           files={"file": ("c.pdf", b"%PDF-1.4", "application/pdf")})


def test_officer_uploads_only_to_own_branch(api_client: TestClient, world: dict[str, int],
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.extractor.extract",
                        lambda _p: {"type": "signboard", "expiry_date": "2028-01-01"})
    assert _upload(api_client, OFFICER, "RYD-001").status_code == 201
    other = _upload(api_client, OFFICER, "JED-014")
    assert other.status_code == 404                       # outside scope looks missing


def test_regional_manager_sees_but_cannot_upload(api_client: TestClient, world: dict[str,
                                                 int]) -> None:
    assert _upload(api_client, REGIONAL, "RYD-001").status_code == 403


def test_check_needs_a_tenant_wide_grant(api_client: TestClient, world: dict[str, int]) -> None:
    assert api_client.post("/check", headers=auth(MANAGER)).status_code == 200
    assert api_client.post("/check", headers=auth(OFFICER)).status_code == 403
    assert api_client.post("/check", headers=auth(VIEWER)).status_code == 403


@pytest.mark.parametrize("who,expected", [
    (VIEWER, ["central", "western"]),
    (MANAGER, ["central", "western"]),
    (REGIONAL, ["central"]),               # region-scoped: only its own region
])
def test_regions_follow_scope(api_client: TestClient, world: dict[str, int], who: str,
                              expected: list[str]) -> None:
    rows = api_client.get("/regions", headers=auth(who)).json()
    assert [r["code"] for r in rows] == expected


def test_regions_forbidden_without_permission(api_client: TestClient, world: dict[str,
                                              int]) -> None:
    assert api_client.get("/regions", headers=auth(OFFICER)).status_code == 403


# --- Admin ----------------------------------------------------------------------------


@pytest.mark.parametrize("who", [OFFICER, REGIONAL, VIEWER, MANAGER])
def test_admin_endpoints_are_admin_only(api_client: TestClient, world: dict[str, int],
                                        who: str) -> None:
    h = auth(who)
    assert api_client.get("/admin/users", headers=h).status_code == 403
    assert api_client.get("/admin/roles", headers=h).status_code == 403
    assert api_client.get("/admin/audit-log", headers=h).status_code == 403
    assert api_client.post("/admin/users", headers=h,
                           json={"email": "x@deraah.test"}).status_code == 403
    assert api_client.post("/admin/users/1/roles", headers=h,
                           json={"role": "admin"}).status_code == 403


def test_region_scoped_admin_is_not_an_admin(api_client: TestClient, world: dict[str, int],
                                             grant: Callable[..., UserRole]) -> None:
    grant("half@deraah.test", "admin", "region", "central")
    assert api_client.get("/admin/users", headers=auth("half@deraah.test")).status_code == 403


def test_roles_catalog(api_client: TestClient, world: dict[str, int]) -> None:
    rows = api_client.get("/admin/roles", headers=auth(ADMIN)).json()
    assert len(rows) == 10                # P2.2 robot_operator, robot console robot_console
    officer = next(r for r in rows if r["key"] == "branch_officer")
    assert officer["name"] == "مسؤول فرع" and "assets:create" in officer["permissions"]


def test_admin_manages_a_user_end_to_end(api_client: TestClient, world: dict[str, int],
                                         session: Session) -> None:
    h = auth(ADMIN)
    created = api_client.post("/admin/users", headers=h,
                              json={"email": "New.Officer@Deraah.test", "display_name": "سالم"})
    assert created.status_code == 201
    uid = created.json()["id"]
    assert created.json()["linked"] is False
    assert created.json()["email"] == "new.officer@deraah.test"

    g = api_client.post(f"/admin/users/{uid}/roles", headers=h,
                        json={"role": "branch_officer", "scope_type": "branch",
                              "scope_code": "JED-014"})
    assert g.status_code == 201
    assert g.json() == {"id": g.json()["id"], "role": "branch_officer",
                        "scope_type": "branch", "scope_code": "JED-014", "orphaned": False}

    # The new user signs in (linked by verified email) and sees exactly that branch.
    who = auth("new.officer@deraah.test")
    assert _codes(api_client.get("/branches", headers=who).json()) == ["JED-014"]

    listed = next(u for u in api_client.get("/admin/users", headers=h).json() if u["id"] == uid)
    assert listed["linked"] is True and len(listed["roles"]) == 1

    assert api_client.delete(f"/admin/users/{uid}/roles/{g.json()['id']}",
                             headers=h).status_code == 204
    assert api_client.get("/branches", headers=who).status_code == 403

    log = api_client.get("/admin/audit-log", headers=h).json()
    recent = [(e["action"], e["actor"]) for e in log[:5]]
    assert recent == [("access.denied", "new.officer@deraah.test"),   # the 403 just above
                      ("user_role.revoke", ADMIN), ("user.link", "system"),
                      ("user_role.grant", ADMIN), ("user.create", ADMIN)]
    assert session.query(AuditLog).filter_by(tenant_id=T).count() == len(log)


@pytest.mark.parametrize("body,status", [
    ({"role": "nope"}, 422),
    ({"role": "viewer", "scope_type": "branch", "scope_code": "XXX"}, 404),
    ({"role": "viewer", "scope_type": "planet"}, 422),
])
def test_bad_grants(api_client: TestClient, world: dict[str, int], session: Session, body: dict[str,
                    Any], status: int) -> None:
    uid = session.query(User).filter_by(email=VIEWER).one().id
    r = api_client.post(f"/admin/users/{uid}/roles", headers=auth(ADMIN), json=body)
    assert r.status_code == status
    assert isinstance(r.json()["detail"], (str, list))


def test_duplicate_grant_and_user_are_409(api_client: TestClient, world: dict[str, int],
                                          session: Session) -> None:
    uid = session.query(User).filter_by(email=VIEWER).one().id
    r = api_client.post(f"/admin/users/{uid}/roles", headers=auth(ADMIN), json={"role": "viewer"})
    assert r.status_code == 409
    r = api_client.post("/admin/users", headers=auth(ADMIN), json={"email": VIEWER})
    assert r.status_code == 409


def test_last_admin_cannot_remove_own_admin_role(api_client: TestClient, world: dict[str, int],
                                                 session: Session) -> None:
    me = api_client.get("/me", headers=auth(ADMIN)).json()
    r = api_client.delete(f"/admin/users/{me['id']}/roles/{me['roles'][0]['id']}",
                          headers=auth(ADMIN))
    assert r.status_code == 409 and "مدير نظام واحد" in r.json()["detail"]


def test_unknown_user_is_404(api_client: TestClient, world: dict[str, int]) -> None:
    r = api_client.post("/admin/users/9999/roles", headers=auth(ADMIN), json={"role": "viewer"})
    assert r.status_code == 404


def test_admin_list_flags_orphaned_grants(api_client: TestClient, world: dict[str, int],
                                          session: Session, grant: Callable[..., UserRole]) -> None:
    g = grant("temp@deraah.test", "viewer", "branch", "RYD-002")
    session.query(UserRole).filter_by(id=g.id).update({"scope_id": 99999})
    session.commit()
    users = api_client.get("/admin/users", headers=auth(ADMIN)).json()
    temp = next(u for u in users if u["email"] == "temp@deraah.test")
    assert temp["roles"] == [{"id": g.id, "role": "viewer", "scope_type": "branch",
                              "scope_code": None, "orphaned": True}]


@pytest.mark.parametrize("email", ["ab@", "@x.test", "no-at.test", "a@b", "a b@c.test", "a@b."])
def test_malformed_emails_are_refused(api_client: TestClient, world: dict[str, int],
                                      email: str) -> None:
    r = api_client.post("/admin/users", headers=auth(ADMIN), json={"email": email})
    assert r.status_code == 422 and r.json()["detail"] == "البريد الإلكتروني غير صحيح"


@pytest.mark.parametrize("body", [{"role": "x" * 65},
                                  {"role": "viewer", "scope_type": "branch",
                                   "scope_code": "R" * 65}])
def test_overlong_grant_fields_are_422(api_client: TestClient, world: dict[str, int],
                                       session: Session, body: dict[str, Any]) -> None:
    uid = session.query(User).filter_by(email=VIEWER).one().id
    r = api_client.post(f"/admin/users/{uid}/roles", headers=auth(ADMIN), json=body)
    assert r.status_code == 422
