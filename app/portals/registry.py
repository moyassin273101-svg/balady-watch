"""The registered Portal Adapters, and what the core derives from them.

Every module in app/portals/adapters/ that defines `ADAPTER` is registered at first use;
`register()` adds one at run time (tests, plugins). Asset kinds without a portal yet keep
their label here (BASE_KINDS) until an adapter takes them over.
"""
import importlib
import pkgutil
from collections.abc import Iterable, Iterator, Mapping

from app.portals.base import PortalAdapter
from app.templates import TemplateDef

# Kinds the platform tracks (expiry alerts, imports) that have no portal adapter yet.
BASE_KINDS: dict[str, str] = {
    "civil_defense": "دفاع مدني",
    "commercial_register": "سجل تجاري",
    "signboard": "لوحة",
    "ad_board_permit": "تصريح لوحة إعلانية",
    "work_permit_24h": "تصريح عمل 24 ساعة",
    "cleaning_contract": "عقد نظافة",
    "other": "أخرى",
}
BASE_ALIASES: dict[str, str] = {
    "دفاع مدني": "civil_defense", "الدفاع المدني": "civil_defense",
    "سجل تجاري": "commercial_register", "السجل التجاري": "commercial_register",
    "لوحة": "signboard", "رخصة لوحة": "signboard", "أخرى": "other",
    "تصريح لوحة إعلانية": "ad_board_permit", "تصريح عمل 24 ساعة": "work_permit_24h",
    "عقد نظافة": "cleaning_contract",
}


class AdapterError(ValueError):
    """An adapter is invalid or clashes with another one."""


_discovered: dict[str, PortalAdapter] | None = None
_extra: dict[str, PortalAdapter] = {}


def _discover() -> dict[str, PortalAdapter]:
    global _discovered
    if _discovered is None:
        package = importlib.import_module("app.portals.adapters")
        found: dict[str, PortalAdapter] = {}
        for mod in sorted(pkgutil.iter_modules(package.__path__), key=lambda m: m.name):
            adapter = getattr(importlib.import_module(f"{package.__name__}.{mod.name}"),
                              "ADAPTER", None)
            if isinstance(adapter, PortalAdapter):
                found[adapter.key] = adapter
        _check(found.values())
        _discovered = found
    return _discovered


def _check(adapters: Iterable[PortalAdapter]) -> None:
    seen: dict[str, dict[str, str]] = {"key": {}, "asset_kind": {}, "template": {},
                                       "account": {}, "robot": {}}
    for a in adapters:
        problems = a.problems()
        values = {"key": [a.key], "asset_kind": [a.asset_kind],
                  "template": [f"{t.kind} v{t.version}" for t in a.all_templates],
                  "account": [x.key for x in a.accounts], "robot": [r.key for r in a.robots]}
        for what, keys in values.items():
            for k in keys:
                if k in seen[what]:
                    problems.append(f"{what} {k!r} is also used by {seen[what][k]}")
                seen[what][k] = a.key
        if problems:
            raise AdapterError(f"portal adapter {a.key!r}: " + "; ".join(problems))


def adapters() -> list[PortalAdapter]:
    """Every adapter, by key."""
    merged = {**_discover(), **_extra}
    return [merged[k] for k in sorted(merged)]


def register(adapter: PortalAdapter) -> None:
    """Add an adapter at run time (validated against the others)."""
    _check([*[a for a in adapters() if a.key != adapter.key], adapter])
    _extra[adapter.key] = adapter


def unregister(key: str) -> None:
    _extra.pop(key, None)


def adapter_for_kind(kind: str) -> PortalAdapter | None:
    return next((a for a in adapters() if a.asset_kind == kind), None)


def templates() -> list[TemplateDef]:
    """The default version of every template: each adapter's renewal first, then its
    situation templates."""
    return [t for a in adapters() for t in a.templates]


def all_templates() -> list[TemplateDef]:
    """Every template at every version."""
    return [t for a in adapters() for t in a.all_templates]


def template_def(kind: str, version: int | None = None) -> TemplateDef | None:
    """A template by kind: the default version, or the given one."""
    if version is None:
        return next((t for t in templates() if t.kind == kind), None)
    return next((t for t in all_templates() if (t.kind, t.version) == (kind, version)), None)


def adapter_for_template(kind: str) -> PortalAdapter | None:
    return next((a for a in adapters() if any(t.kind == kind for t in a.all_templates)), None)


def templates_for(asset_kind: str, trigger: str) -> list[TemplateDef]:
    """The templates an admin may link to this kind and situation (the allow-list)."""
    return [t for t in templates() if t.asset_kind == asset_kind and t.trigger == trigger]


def kind_labels() -> dict[str, str]:
    """Every asset kind and its Arabic label: adapters first, "other" last."""
    labels = {a.asset_kind: a.asset_label_ar for a in adapters()}
    for kind, label in BASE_KINDS.items():
        labels.setdefault(kind, label)
    other = labels.pop("other")
    return {**labels, "other": other}


def asset_kinds() -> list[str]:
    return list(kind_labels())


def import_aliases() -> dict[str, str]:
    """Arabic (and key) names of each kind in the Excel import's type column."""
    aliases = dict(BASE_ALIASES)
    for a in adapters():
        aliases.update({name: a.asset_kind for name in
                        (a.asset_label_ar, a.extraction.document_name_ar,
                         *a.extraction.import_aliases) if name})
    aliases.update({k: k for k in asset_kinds()})
    return aliases


def extraction_prompt_lines() -> list[str]:
    """Per-portal lines for the certificate extraction prompt."""
    lines = []
    for a in adapters():
        hints = " ".join(a.extraction.hints_ar)
        lines.append(f"- {a.extraction.document_name_ar} ← type = {a.asset_kind}"
                     + (f". {hints}" if hints else ""))
    return lines


class KindLabels(Mapping[str, str]):
    """A live, read-only {kind: label} view for code that wants a dict."""

    def __getitem__(self, kind: str) -> str:
        return kind_labels()[kind]

    def __iter__(self) -> Iterator[str]:
        return iter(kind_labels())

    def __len__(self) -> int:
        return len(kind_labels())
