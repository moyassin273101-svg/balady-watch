"use client";

import { useTranslate } from "@refinedev/core";

import { Notice } from "@/components/ui/form-bits";
import { MASTER_FIELDS, masterField, noMasterData, type BranchView, type MasterField } from "@/lib/branch-profile";
import { formatDate } from "@/lib/datetime";

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
/** Shown left to right: numbers and codes. */
const LTR: ReadonlySet<MasterField> = new Set(["cr_number", "licensed_area", "contract_area", "signboard_size"]);

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-sm text-ink">{children}</dd>
    </div>
  );
}

function shown(field: MasterField, value: string): React.ReactNode {
  if (field === "opening_date" && ISO_DATE.test(value)) return formatDate(value);
  return LTR.has(field) ? <span className="font-mono" dir="ltr">{value}</span> : value;
}

/** The branch's own fields and its master-sheet fields (`attributes`); "—" for what is not known. */
export function BranchDetails({ branch }: { branch: BranchView }) {
  const t = useTranslate();
  const none = "—";
  return (
    <section className="rounded-[14px] border border-line bg-surface p-4" aria-labelledby="branch-details">
      <h2 id="branch-details" className="mb-3 text-base font-bold">{t("branches.details")}</h2>
      {noMasterData(branch) && <div className="mb-3"><Notice tone="info">{t("branches.noMasterData")}</Notice></div>}
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Item label={t("branches.columns.municipality")}>{branch.municipality ?? none}</Item>
        <Item label={t("branches.columns.city")}>{branch.city ?? none}</Item>
        <Item label={t("branches.columns.region")}>{branch.region?.name ?? none}</Item>
        {MASTER_FIELDS.map((field) => {
          const value = masterField(branch, field);
          return <Item key={field} label={t(`branches.master.${field}`)}>{value === null ? none : shown(field, value)}</Item>;
        })}
      </dl>
    </section>
  );
}
