"use client";

import { useTranslate } from "@refinedev/core";
import { ChevronDown, Loader2 } from "lucide-react";
import { useMemo, useState } from "react";

import { AuditFilterBar } from "@/components/audit/audit-filters";
import { AuditTable } from "@/components/audit/audit-table";
import { BTN_SECONDARY, Notice } from "@/components/ui/form-bits";
import { NoPermissionState } from "@/components/ui/no-permission-state";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/screen-state";
import { useAuditLog } from "@/hooks/use-audit-log";
import { distinctValues, isFiltered, matchesAudit, NO_FILTERS, pastFrom, type AuditFilters } from "@/lib/audit-log";
import { can } from "@/lib/permissions";
import { countText } from "@/lib/time-text";
import { useAuth } from "@/providers/auth-provider";

function Older({ log, filtered }: { log: ReturnType<typeof useAuditLog>; filtered: boolean }) {
  const t = useTranslate();
  if (log.next === null) return <p className="mt-4 text-center text-sm text-muted">{t("audit.start")}</p>;
  return (
    <div className="mt-4 flex flex-col items-center gap-2 text-sm">
      {filtered && <p className="text-muted">{t("audit.filterLoadedOnly")}</p>}
      <button type="button" onClick={log.loadOlder} disabled={log.loadingMore} className={BTN_SECONDARY}>
        {log.loadingMore ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <ChevronDown className="size-4" aria-hidden />}
        {t("audit.loadOlder")}
      </button>
    </div>
  );
}

/** «سجل الأحداث»: who did what and when, for the admin (`audit:read`). */
export function AuditLogPage() {
  const t = useTranslate();
  const { status, user } = useAuth();
  const allowed = can(user?.permissions, "audit", "read");
  const log = useAuditLog(allowed);
  const [filters, setFilters] = useState<AuditFilters>(NO_FILTERS);
  const shown = useMemo(() => log.entries.filter((entry) => matchesAudit(entry, filters)), [log.entries, filters]);
  const actors = useMemo(() => distinctValues(log.entries, "actor"), [log.entries]);
  const actions = useMemo(() => distinctValues(log.entries, "action"), [log.entries]);
  const filtered = isFiltered(filters);

  if (status === "loading") return <LoadingState />;
  if (!allowed) return <NoPermissionState />;
  return (
    <section className="space-y-4">
      <header>
        <h1 className="text-2xl font-bold">{t("audit.title")}</h1>
        <p className="mt-1 text-sm text-muted">{t("audit.intro")}</p>
      </header>
      {log.loading && <LoadingState />}
      {!log.loading && log.entries.length === 0 && log.error && <ErrorState error={log.error} onRetry={log.reload} />}
      {!log.loading && !log.error && log.entries.length === 0 && <EmptyState message={t("audit.empty")} />}
      {log.entries.length > 0 && (
        <>
          <AuditFilterBar filters={filters} onChange={setFilters} actors={actors} actions={actions} />
          <p className="text-sm text-muted" role="status">
            {filtered
              ? t("audit.matches", { shown: shown.length, events: countText("audit.events", log.entries.length, t) })
              : t("audit.loaded", { events: countText("audit.events", log.entries.length, t) })}
          </p>
          {shown.length > 0 ? <AuditTable entries={shown} /> : <EmptyState message={t("audit.noMatch")} />}
          {log.error && <Notice tone="danger">{log.error.message}</Notice>}
          {!(filtered && pastFrom(log.entries, filters.from)) ? <Older log={log} filtered={filtered} /> : null}
        </>
      )}
    </section>
  );
}
