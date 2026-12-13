/**
 * Does a list of "resource:action" strings (MeOut.permissions) grant an action?
 *
 * The same rule as the backend's Casbin matcher (app/authz.py):
 * `(p.obj == "*" || r.obj == p.obj) && (p.act == "*" || r.act == p.act)`, so "*:*" grants
 * everything, "robots:*" every action on robots and "*:read" reading anything. An admin's
 * list is ["*:*", ...]: looking for the exact string would hide what the API allows.
 *
 * This only decides what the screen offers. The API checks every call again.
 */
export function can(permissions: readonly string[] | null | undefined, resource: string, action: string): boolean {
  if (!permissions) return false;
  return permissions.some((permission) => {
    const colon = permission.indexOf(":");
    if (colon < 1 || colon === permission.length - 1) return false;
    const obj = permission.slice(0, colon);
    const act = permission.slice(colon + 1);
    return (obj === "*" || obj === resource) && (act === "*" || act === action);
  });
}

/** `can()` for a "resource:action" string (nav items carry their permission this way). */
export function canPermission(permissions: readonly string[] | null | undefined, permission: string): boolean {
  const colon = permission.indexOf(":");
  if (colon < 1) return false;
  return can(permissions, permission.slice(0, colon), permission.slice(colon + 1));
}
