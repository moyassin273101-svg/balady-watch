"""Portal Adapters: one per government portal (docs/ADDING_A_PORTAL.md)."""
from app.portals.base import AccountSpec, ExtractionSpec, PortalAdapter, RobotSpec
from app.portals.registry import (
    AdapterError,
    adapter_for_kind,
    asset_kinds,
    kind_labels,
    register,
    unregister,
)
from app.portals.registry import adapters as all_adapters

# Not exported as `adapters`: that name is the app.portals.adapters package (one module per
# portal), which replaces any same-named attribute here once it is imported.

__all__ = ["AccountSpec", "AdapterError", "ExtractionSpec", "PortalAdapter", "RobotSpec",
           "adapter_for_kind", "all_adapters", "asset_kinds", "kind_labels", "register",
           "unregister"]
