"use client";

import { useTranslate } from "@refinedev/core";

import { Notice } from "@/components/ui/form-bits";
import { noMasterData, type BranchProfile } from "@/lib/branch-profile";
import { formatDate } from "@/lib/datetime";

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-sm text-ink">{children}</dd>
    </div>
  );
}

/** The branch's fields from the master sheet; "—" for what is not known. */
export function BranchDetails({ branch }: { branch: BranchProfile }) {
  const t = useTranslate();
  const none = "—";
  return (
    <section className="rounded-[14px] border border-line bg-surface p-4" aria-labelledby="branch-details">
      <h2 id="branch-details" className="mb-3 text-base font-bold">{t("branches.details")}</h2>
      {noMasterData(branch) && <div className="mb-3"><Notice tone="info">{t("branches.noMasterData")}</Notice></div>}
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Item label={t("branches.columns.municipality")}>{branch.municipality ?? none}</Item>
        <Item label={t("branches.columns.city")}>{branch.city ?? none}</Item>
        <Item label={t("branches.columns.region")}>{branch.region_name ?? none}</Item>
        <Item label={t("branches.openedOn")}>{branch.opened_on ? formatDate(branch.opened_on) : none}</Item>
        <Item label={t("branches.crNumber")}>
          {branch.cr_number ? <span className="font-mono" dir="ltr">{branch.cr_number}</span> : none}
        </Item>
        <Item label={t("branches.areas")}>
          {branch.areas.length === 0
            ? none
            : branch.areas.map((area) => (
                <span key={area.label} className="block">{t("branches.area", { label: area.label, size: area.square_meters })}</span>
              ))}
        </Item>
        <Item label={t("branches.signboardSize")}>{branch.signboard_size ?? none}</Item>
        <Item label={t("branches.showroomStatus")}>{branch.showroom_status ?? none}</Item>
      </dl>
    </section>
  );
}
