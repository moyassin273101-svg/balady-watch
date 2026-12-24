"""Route introspection for the security tests (rules 2, 3 and 12 in AGENTS.md).

Not a test module: test_route_guards.py and test_authz_matrix.py import it.
"""
import re
from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import FastAPI, routing
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute

from api.deps import get_principal
from api.versioning import unversioned

# Routes that do not depend on get_principal, and what authenticates them instead. Each one
# must still refuse a caller without its own token (test_route_guards.py).
PUBLIC: dict[tuple[str, str], str] = {
    ("POST", "/robot-runs/{run_id}/abandon"): "the run's launch token in the body "
                                              "(navigator.sendBeacon cannot send a header)",
    ("POST", "/rpa/runs/{run_id}/steps"): "the run's callback token (Bearer), robot only",
    ("POST", "/rpa/runs/{run_id}/files"): "the run's callback token (Bearer), robot only",
    ("POST", "/rpa/runs/{run_id}/result"): "the run's callback token (Bearer), robot only",
    ("GET", "/rpa/batch/{action}/check"): "a robot client token (Bearer bwr_..., SHA-256 "
                                          "stored), batch robots only; tests/"
                                          "test_robot_clients.py",
    ("POST", "/rpa/batch/{action}/work"): "a robot client token (batch guard); "
                                          "tests/test_masar_batch.py",
    ("POST", "/rpa/batch/{action}/results"): "a robot client token (batch guard); "
                                             "tests/test_masar_batch.py",
    ("POST", "/rpa/batch/{action}/snapshot"): "a robot client token (batch guard); "
                                              "tests/test_violations_snapshot.py",
}

MISSING_ID = "2147483647"        # the largest DbId: valid, never present in a test database


@dataclass(frozen=True)
class Guard:
    kind: str                    # "require", "require_global" or "principal" (signed in only)
    resource: str = ""
    action: str = ""


@dataclass(frozen=True)
class Endpoint:
    method: str
    path: str                    # template, with the router prefix: /cases/{case_id}
    route: APIRoute

    @property
    def key(self) -> tuple[str, str]:
        """(method, path without /api/v1): a route and its alias share one PUBLIC entry."""
        return (self.method, unversioned(self.path))

    def sample_path(self) -> str:
        """The path with every parameter filled: ids with MISSING_ID, keys with 'nope'."""
        return re.sub(r"\{(\w+)\}", lambda m: MISSING_ID if m.group(1).endswith("id")
                      else "nope", self.path)


def endpoints(app: FastAPI) -> list[Endpoint]:
    """Every API route and method, hidden routes (include_in_schema=False) included."""
    out: list[Endpoint] = []
    for ctx in routing.iter_route_contexts(app.routes):
        route = ctx.original_route
        if isinstance(route, APIRoute):
            out.extend(Endpoint(m, ctx.path_format, route) for m in sorted(ctx.methods or ()))
    return out


def _guard_of(call: object) -> Guard | None:
    """require(resource, action) / require_global(...) return a closure `_dep`; its free
    variables are the resource and the action."""
    qualname = getattr(call, "__qualname__", "")
    kind = qualname.split(".<locals>.")[0]
    if kind not in ("require", "require_global") or not qualname.endswith("._dep"):
        return None
    code, cells = call.__code__, call.__closure__  # type: ignore[attr-defined]
    free = dict(zip(code.co_freevars, (c.cell_contents for c in cells or ()), strict=True))
    return Guard(kind, free["resource"], free["action"])


def _walk(dependant: Dependant) -> Iterator[Guard]:
    for dep in dependant.dependencies:
        tag = _guard_of(dep.call)
        if tag is not None:
            yield tag
        elif dep.call is get_principal:
            yield Guard("principal")
        yield from _walk(dep)


def guards(route: APIRoute) -> list[Guard]:
    """The authorization dependencies of a route, outermost first (deduplicated)."""
    return list(dict.fromkeys(_walk(route.dependant)))


def strongest(route: APIRoute) -> Guard | None:
    """The guard that decides who may call the route: a role check if there is one."""
    found = guards(route)
    roles = [g for g in found if g.kind != "principal"]
    if len(roles) > 1:
        raise AssertionError(f"{route.path}: several role checks {roles}")
    return roles[0] if roles else (found[0] if found else None)
