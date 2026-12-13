import { User, UserManager } from "oidc-client-ts";
import { describe, expect, it, vi } from "vitest";

import { buildOidcSettings, clearSigninState, purgeStoredUsers, restoreUser } from "./oidc-session";

/** A Storage that records everything written to it. */
class FakeStorage implements Storage {
  private data = new Map<string, string>();
  get length(): number {
    return this.data.size;
  }
  clear(): void {
    this.data.clear();
  }
  getItem(key: string): string | null {
    return this.data.get(key) ?? null;
  }
  key(index: number): string | null {
    return [...this.data.keys()][index] ?? null;
  }
  removeItem(key: string): void {
    this.data.delete(key);
  }
  setItem(key: string, value: string): void {
    this.data.set(key, value);
  }
  keys(): string[] {
    return [...this.data.keys()];
  }
  dump(): string {
    return [...this.data.entries()].flat().join("\n");
  }
}

const TOKENS = { access: "access-token-AAA", refresh: "refresh-token-RRR", id: "id-token-III" };

function user(suffix = ""): User {
  return new User({
    access_token: TOKENS.access + suffix,
    refresh_token: TOKENS.refresh + suffix,
    id_token: TOKENS.id + suffix,
    token_type: "Bearer",
    profile: { sub: "u1", iss: "http://kc.test/realms/r", aud: "web", exp: 4102444800, iat: 1 },
    expires_at: 4102444800,
  });
}

function setup() {
  const session = new FakeStorage();
  const manager = new UserManager({
    ...buildOidcSettings({
      origin: "http://app.test",
      authority: "http://kc.test/realms/r",
      clientId: "web",
      sessionStorage: session,
    }),
    automaticSilentRenew: false, // no timers in a unit test
  });
  return { session, manager };
}

describe("token storage", () => {
  it("keeps the signed-in user out of web storage", async () => {
    const { session, manager } = setup();
    await manager.storeUser(user());
    expect(session.keys()).toEqual([]);
    expect((await manager.getUser())?.access_token).toBe(TOKENS.access);
  });

  it("keeps a renewed user out of web storage too", async () => {
    const { session, manager } = setup();
    await manager.storeUser(user());
    await manager.storeUser(user("-renewed"));
    expect(session.dump()).not.toMatch(/token/);
    expect((await manager.getUser())?.access_token).toBe(`${TOKENS.access}-renewed`);
  });

  it("gives every page its own memory: another manager (a reload, a second tab) has no user", async () => {
    const first = setup();
    await first.manager.storeUser(user());
    const second = new UserManager({ ...first.manager.settings, ...buildOidcSettings({
      origin: "http://app.test", authority: "http://kc.test/realms/r", clientId: "web", sessionStorage: first.session,
    }), automaticSilentRenew: false });
    expect(await second.getUser()).toBeNull();
  });

  it("leaves nothing after removeUser (sign-out)", async () => {
    const { session, manager } = setup();
    await manager.storeUser(user());
    await manager.removeUser();
    expect(await manager.getUser()).toBeNull();
    expect(session.keys()).toEqual([]);
  });

  it("uses the tab's sessionStorage for the sign-in state only", async () => {
    const { session, manager } = setup();
    await manager.settings.stateStore.set("abc", "{}");
    expect(session.keys()).toEqual(["oidc.abc"]);
    expect(manager.settings.userStore).not.toBe(manager.settings.stateStore);
  });
});

describe("clearSigninState and purgeStoredUsers", () => {
  it("removes every oidc key and nothing else", () => {
    const storage = new FakeStorage();
    storage.setItem("oidc.1f2e", "{}");
    storage.setItem("oidc.user:http://kc.test/realms/r:web", "{}");
    storage.setItem("robot-session", "x");
    clearSigninState(storage);
    expect(storage.keys()).toEqual(["robot-session"]);
  });

  it("removes a user left by an older build but keeps a sign-in in progress", () => {
    const session = new FakeStorage();
    const local = new FakeStorage();
    session.setItem("oidc.user:http://kc.test/realms/r:web", "{}");
    session.setItem("oidc.1f2e", "{}");
    local.setItem("oidc.user:http://kc.test/realms/r:web", "{}");
    purgeStoredUsers(session, local);
    expect(session.keys()).toEqual(["oidc.1f2e"]);
    expect(local.keys()).toEqual([]);
  });
});

describe("restoreUser", () => {
  it("returns the user in memory without asking Keycloak", async () => {
    const current = user();
    const manager = { getUser: vi.fn().mockResolvedValue(current), signinSilent: vi.fn() };
    expect(await restoreUser(manager, new FakeStorage())).toBe(current);
    expect(manager.signinSilent).not.toHaveBeenCalled();
  });

  it("signs in silently when the memory is empty (after a reload)", async () => {
    const restored = user();
    const manager = { getUser: vi.fn().mockResolvedValue(null), signinSilent: vi.fn().mockResolvedValue(restored) };
    expect(await restoreUser(manager, new FakeStorage())).toBe(restored);
    expect(manager.signinSilent).toHaveBeenCalledTimes(1);
  });

  it("returns null and clears the leftover state when Keycloak has no session", async () => {
    const storage = new FakeStorage();
    storage.setItem("oidc.stale", "{}");
    const manager = {
      getUser: vi.fn().mockResolvedValue(null),
      signinSilent: vi.fn().mockRejectedValue(new Error("login_required")),
    };
    expect(await restoreUser(manager, storage)).toBeNull();
    expect(storage.keys()).toEqual([]);
  });
});
