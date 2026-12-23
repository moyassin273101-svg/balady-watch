"use client";

import { useCallback, useReducer, useState } from "react";

import { useLoad } from "@/hooks/use-load";
import { can } from "@/lib/permissions";
import {
  createRobotClient,
  DEFAULT_DAYS,
  EMPTY_FORM,
  listRobotClients,
  revokeRobotClient,
  rotateRobotClient,
  splitIssued,
  tokenReducer,
  validateClientForm,
  validDays,
  type ClientForm,
  type FormErrors,
} from "@/lib/robot-clients";
import { clientListReducer, clientListView, EMPTY_LIST } from "@/lib/robot-clients-list";
import { useAuth } from "@/providers/auth-provider";
import type { RobotClientOut } from "@/types";

/** The message of a failed write: the API's Arabic `detail` (it never holds a token). */
function failure(cause: unknown, fallback: string): string {
  return cause instanceof Error && cause.message ? cause.message : fallback;
}

type Saved = (client: RobotClientOut) => void;
type ShowToken = (issued: Parameters<typeof splitIssued>[0], kind: "created" | "rotated") => void;

/** «إضافة توكن روبوت»: the form's fields, its Arabic errors and the create call. */
function useCreateForm(showToken: ShowToken, fallback: string) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<ClientForm>(EMPTY_FORM);
  const [errors, setErrors] = useState<FormErrors>({});
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = useCallback(() => (setForm(EMPTY_FORM), setErrors({}), setError(null), setOpen(true)), []);
  const cancel = useCallback(() => setOpen(false), []);
  const submit = useCallback(async (): Promise<void> => {
    const checked = validateClientForm(form);
    setErrors(checked.errors);
    if (!checked.body) return;
    setPending(true);
    setError(null);
    try {
      showToken(await createRobotClient(checked.body), "created");
      setOpen(false);
      setForm(EMPTY_FORM);
    } catch (cause) {
      setError(failure(cause, fallback));
    } finally {
      setPending(false);
    }
  }, [form, showToken, fallback]);

  return { open, form, setForm, errors, pending, error, start, cancel, submit };
}

export type PendingAction = { kind: "rotate" | "revoke"; client: RobotClientOut };

/** Rotate or revoke, each behind its confirmation dialog. */
function useClientAction(onSaved: Saved, showToken: ShowToken, fallback: string) {
  const [action, setAction] = useState<PendingAction | null>(null);
  const [days, setDays] = useState(String(DEFAULT_DAYS));
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const ask = useCallback((next: PendingAction) => (setDays(String(DEFAULT_DAYS)), setError(null), setAction(next)), []);
  const close = useCallback(() => setAction(null), []);
  const daysCheck = validDays(days);
  const confirm = useCallback(async (): Promise<void> => {
    if (!action || (action.kind === "rotate" && "error" in daysCheck)) return;
    setPending(true);
    setError(null);
    try {
      if (action.kind === "revoke") onSaved(await revokeRobotClient(action.client.key));
      else if ("days" in daysCheck) showToken(await rotateRobotClient(action.client.key, daysCheck.days), "rotated");
      setAction(null);
    } catch (cause) {
      setError(failure(cause, fallback));
    } finally {
      setPending(false);
    }
  }, [action, daysCheck, onSaved, showToken, fallback]);

  const daysError = "error" in daysCheck ? daysCheck.error : null;
  return { action, days, setDays, daysError, pending, error, ask, close, confirm };
}

/** The «توكنات الروبوتات» page: the list, the create form, rotate/revoke and the token dialog. */
export function useRobotClients(fallback: string) {
  const { status, user } = useAuth();
  const allowed = can(user?.permissions, "robots", "manage");
  const loaded = useLoad(() => (allowed ? listRobotClients() : Promise.resolve([])), allowed ? "clients" : "none");
  const [list, change] = useReducer(clientListReducer, EMPTY_LIST);
  // A list that arrives replaces the rows; a refresh that fails leaves them as they are.
  if (loaded.data && loaded.data !== list.base) change({ type: "loaded", rows: loaded.data });
  if (loaded.error && loaded.error !== list.error) change({ type: "failed", error: loaded.error });
  // The token lives only here, in memory, until its dialog closes (lib/robot-clients.ts).
  const [tokens, dispatch] = useReducer(tokenReducer, []);
  const token = tokens[0] ?? null;

  const onSaved = useCallback<Saved>((client) => change({ type: "saved", client }), []);
  const showToken = useCallback<ShowToken>(
    (issued, kind) => {
      const split = splitIssued(issued, kind);
      onSaved(split.client);
      dispatch({ type: "show", issued: split.token });
    },
    [onSaved],
  );
  const closeToken = useCallback(() => dispatch({ type: "close" }), []);
  const { reload: load } = loaded;
  const reload = useCallback(() => (change({ type: "refresh" }), load()), [load]);
  const view = clientListView(list, loaded);

  const form = useCreateForm(showToken, fallback);
  const action = useClientAction(onSaved, showToken, fallback);
  return { status, allowed, view, reload, form, action, token, closeToken };
}
