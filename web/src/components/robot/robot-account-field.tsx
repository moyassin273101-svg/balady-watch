"use client";

import { useTranslate } from "@refinedev/core";

import { useLoad } from "@/hooks/use-load";
import { accountOptions, accountsView, listPortalAccounts, portalLabel, type AccountsView } from "@/lib/portal-accounts";
import type { RobotTextField } from "@/lib/robot-form";
import type { PortalAccountItem } from "@/types";

export interface AccountsState {
  view: AccountsView;
  items: PortalAccountItem[];
  reload: () => void;
}

/** The portal accounts of the form; loaded each time the form opens (it mounts per robot), never cached. */
export function usePortalAccounts(): AccountsState {
  const loaded = useLoad(listPortalAccounts, "portal-accounts");
  return { view: accountsView(loaded), items: loaded.data ?? [], reload: loaded.reload };
}

const SELECT =
  "w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink outline-none focus:border-brand disabled:opacity-60";

/**
 * The robot's portal account, chosen from GET /admin/portal-accounts (name and portal shown,
 * the key sent). Read-only on edit. For a new robot, loading, a failed list and an empty list
 * each say so; on edit only loading shows (the account cannot change). A create 422 about the
 * account (unknown, step of another portal) shows under the field.
 */
export function AccountField({
  value,
  error,
  isEdit,
  accounts,
  onChange,
}: {
  value: string;
  error?: string;
  isEdit: boolean;
  accounts: AccountsState;
  onChange: (field: RobotTextField, value: string) => void;
}) {
  const t = useTranslate();
  const options = accountOptions(accounts.items, value);
  const placeholder = accounts.view === "loading" ? "robot.manage.form.accountsLoading" : "robot.manage.form.accountPick";
  return (
    <div>
      <label htmlFor="robot-account" className="block text-xs font-medium text-muted mb-1">
        {t("robot.manage.form.accountKey")}
      </label>
      <select
        id="robot-account"
        value={value}
        onChange={(e) => onChange("account_key", e.target.value)}
        disabled={isEdit || accounts.view !== "ready"}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? "robot-account-error" : undefined}
        className={SELECT}
      >
        <option value="">{t(placeholder)}</option>
        {options.map((a) => (
          <option key={a.key} value={a.key}>
            {a.portal ? `${a.display_name_ar} (${portalLabel(a.portal, t)})` : a.display_name_ar}
          </option>
        ))}
      </select>
      {!isEdit && <AccountsNote accounts={accounts} />}
      {error && (
        <p id="robot-account-error" role="alert" className="mt-1 text-xs text-danger-ink">
          {error}
        </p>
      )}
    </div>
  );
}

function AccountsNote({ accounts }: { accounts: AccountsState }) {
  const t = useTranslate();
  if (accounts.view === "empty") {
    return (
      <p role="note" className="mt-1 rounded-lg bg-warning-soft px-3 py-2 text-xs text-warning-ink">
        {t("robot.manage.form.accountsEmpty")}
      </p>
    );
  }
  if (accounts.view === "error") {
    return (
      <p role="alert" className="mt-1 flex flex-wrap items-center gap-2 text-xs text-danger-ink">
        {t("robot.manage.form.accountsFailed")}
        <button type="button" onClick={accounts.reload} className="font-semibold underline">
          {t("robot.manage.form.accountsRetry")}
        </button>
      </p>
    );
  }
  return <p className="mt-1 text-xs text-muted">{t("robot.manage.form.accountRegistered")}</p>;
}
