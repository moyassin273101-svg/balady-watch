/**
 * Test doubles of what the browser's tabs share: Web Locks (`navigator.locks`, only the
 * `ifAvailable` request the web uses, and `query`) and localStorage.
 */
export interface FakeLocks {
  request: (name: string, options: { ifAvailable: true }, callback: (lock: object | null) => unknown) => Promise<unknown>;
  query: () => Promise<{ held: { name: string }[] }>;
  /** The names held right now. */
  held: Set<string>;
}

export function fakeLocks(): FakeLocks {
  const held = new Set<string>();
  return {
    held,
    async request(name, _options, callback) {
      if (held.has(name)) return callback(null);
      held.add(name);
      try {
        return await callback({ name });
      } finally {
        held.delete(name);
      }
    },
    query: () => Promise.resolve({ held: [...held].map((name) => ({ name })) }),
  };
}

export type FakeStorage = Pick<Storage, "getItem" | "setItem" | "removeItem" | "key" | "length"> & {
  values: Map<string, string>;
};

export function fakeStorage(): FakeStorage {
  const values = new Map<string, string>();
  return {
    values,
    get length(): number {
      return values.size;
    },
    key: (index) => [...values.keys()][index] ?? null,
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => void values.set(key, value),
    removeItem: (key) => void values.delete(key),
  };
}
