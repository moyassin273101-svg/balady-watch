"use client";

import { useTranslate } from "@refinedev/core";
import { Check, Loader2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { BTN_PRIMARY, BTN_SECONDARY, Notice } from "@/components/ui/form-bits";
import { Modal } from "@/components/ui/modal";
import { pillClass } from "@/components/ui/status-pill";
import { formatDateTime } from "@/lib/datetime";
import { versionRefusal, setRenewalVersion, versionChoices } from "@/lib/renewal-versions";
import type { RenewalVersionOut } from "@/types";

/**
 * One kind: its versions as radio options, the current and default ones marked, and «حفظ».
 * `focusOnMount`: the row that replaced a saved one puts the focus on its chosen version.
 */
export function VersionRow({ row, focusOnMount = false, onSaved }: {
  row: RenewalVersionOut;
  focusOnMount?: boolean;
  onSaved: (next: RenewalVersionOut) => void;
}) {
  const t = useTranslate();
  const [picked, setPicked] = useState(row.version);
  const [confirming, setConfirming] = useState(false);
  const fieldset = useRef<HTMLFieldSetElement>(null);
  useEffect(() => {
    if (focusOnMount) fieldset.current?.querySelector<HTMLInputElement>("input:checked")?.focus();
  }, [focusOnMount]);
  const kind = t(`renewalVersions.kinds.${row.template_kind}`, row.template_kind);
  return (
    <li className="rounded-xl border border-line bg-surface p-4">
      <fieldset ref={fieldset}>
        <legend className="text-base font-semibold">{kind}</legend>
        {row.updated_at && <p className="text-xs text-muted">{t("renewalVersions.updatedAt", { at: formatDateTime(row.updated_at) })}</p>}
        <div className="mt-3 flex flex-wrap gap-4">
          {versionChoices(row).map((choice) => (
            <label key={choice.version} className="flex items-center gap-2 text-sm">
              <input type="radio" name={`version-${row.template_kind}`} checked={picked === choice.version} onChange={() => setPicked(choice.version)} />
              {t(`renewalVersions.versions.${choice.version}`, t("renewalVersions.version", { version: choice.version }))}
              {choice.current && <span className={pillClass("ok")}>{t("renewalVersions.current")}</span>}
              {choice.isDefault && <span className={pillClass("neutral")}>{t("renewalVersions.default")}</span>}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="mt-3 flex justify-end">
        <button type="button" disabled={picked === row.version} onClick={() => setConfirming(true)} className={BTN_PRIMARY}>
          {t("renewalVersions.save")}
        </button>
      </div>
      {confirming && <ConfirmVersion kind={kind} row={row} version={picked} onClose={() => setConfirming(false)} onSaved={onSaved} />}
    </li>
  );
}

function ConfirmVersion({ kind, row, version, onClose, onSaved }: {
  kind: string;
  row: RenewalVersionOut;
  version: number;
  onClose: () => void;
  onSaved: (next: RenewalVersionOut) => void;
}) {
  const t = useTranslate();
  const [pending, setPending] = useState(false);
  const [refusal, setRefusal] = useState<ReturnType<typeof versionRefusal> | null>(null);
  const confirm = async (): Promise<void> => {
    setPending(true);
    setRefusal(null);
    try {
      onSaved(await setRenewalVersion(row.template_kind, version));
    } catch (cause) {
      setRefusal(versionRefusal(cause, t("renewalVersions.errors.generic")));
      setPending(false);
    }
  };
  return (
    <Modal labelledBy="version-confirm-title" pending={pending} onClose={onClose}>
      <h2 id="version-confirm-title" className="text-lg font-bold">{t("renewalVersions.confirmTitle")}</h2>
      <p className="mt-1 text-sm font-medium">{t("renewalVersions.confirmChange", { kind, from: row.version, to: version })}</p>
      <p className="mt-2 text-sm text-muted">{t("renewalVersions.confirmBody")}</p>
      {refusal && (
        <div className="mt-3">
          <Notice tone="danger">
            <p>{refusal.message}</p>
            {refusal.setup && <Link href="/admin/robots" className="mt-1 inline-block font-semibold underline">{t("renewalVersions.openRobots")}</Link>}
          </Notice>
        </div>
      )}
      <div className="mt-5 flex flex-wrap items-center justify-end gap-3">
        <button type="button" onClick={onClose} disabled={pending} className={BTN_SECONDARY}>{t("renewalVersions.back")}</button>
        <button type="button" onClick={() => void confirm()} disabled={pending} className={BTN_PRIMARY}>
          {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Check className="size-4" aria-hidden />}
          {t("renewalVersions.confirm")}
        </button>
      </div>
    </Modal>
  );
}
