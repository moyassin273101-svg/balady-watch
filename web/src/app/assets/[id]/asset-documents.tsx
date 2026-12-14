"use client";

import { useTranslate } from "@refinedev/core";
import { Download, Loader2 } from "lucide-react";
import { useState } from "react";

import { PanelError } from "@/components/ui/screen-state";
import { useLoad } from "@/hooks/use-load";
import { formatDateTime } from "@/lib/datetime";
import { freshDownloadUrl, listAssetDocuments, type DocumentRow } from "@/lib/license-intake";

/**
 * The license's files. A download link works for five minutes, so none is kept: the list is
 * stored without links, and a click asks the API for a new one and opens it at once.
 */
export function AssetDocuments({ assetId }: { assetId: number }) {
  const t = useTranslate();
  const docs = useLoad(() => listAssetDocuments(assetId), String(assetId));
  return (
    <section className="rounded-xl border border-line bg-surface">
      <h2 className="border-b border-line px-4 py-3 text-base font-semibold">{t("assetDocs.title")}</h2>
      {docs.loading && <p className="px-4 py-3 text-sm text-muted">{t("app.loading")}</p>}
      {docs.error && <PanelError message={docs.error.message || t("app.error")} onRetry={docs.reload} />}
      {docs.data && docs.data.length === 0 && <p className="px-4 py-3 text-sm text-muted">{t("assetDocs.none")}</p>}
      {docs.data && docs.data.length > 0 && (
        <ul className="divide-y divide-line">
          {docs.data.map((doc) => (
            <DocumentItem key={doc.id} assetId={assetId} doc={doc} />
          ))}
        </ul>
      )}
    </section>
  );
}

function DocumentItem({ assetId, doc }: { assetId: number; doc: DocumentRow }) {
  const t = useTranslate();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const download = async (): Promise<void> => {
    // The tab is opened inside the click (a browser blocks one opened after the answer) and
    // cut off from this page before the link is put in it.
    const tab = window.open("", "_blank");
    if (tab) tab.opener = null;
    setPending(true);
    setError(null);
    try {
      const url = await freshDownloadUrl(assetId, doc.id);
      if (url === null) throw new Error(t("assetDocs.gone"));
      if (tab) tab.location.replace(url);
      else window.location.assign(url);
    } catch (cause) {
      tab?.close();
      setError(cause instanceof Error && cause.message ? cause.message : t("app.error"));
    } finally {
      setPending(false);
    }
  };

  return (
    <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm">
      <div className="min-w-0">
        <p className="truncate font-medium">{doc.filename}</p>
        <p className="text-xs text-muted">
          {t(`assetDocs.kinds.${doc.kind}`, doc.kind)} • {formatDateTime(doc.uploaded_at)}
          {doc.uploaded_by && <> • {doc.uploaded_by.name}</>}
          {doc.case_id !== null && <> • {t("assetDocs.fromCase", { id: doc.case_id })}</>}
        </p>
        {error && <p role="alert" className="mt-1 text-xs text-danger-ink">{error}</p>}
      </div>
      <button type="button" onClick={() => void download()} disabled={pending} className="inline-flex items-center gap-2 rounded-lg border border-line px-3 py-1.5 text-sm font-semibold hover:bg-canvas disabled:opacity-60">
        {pending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Download className="size-4" aria-hidden />}
        {t("assetDocs.download")}
      </button>
    </li>
  );
}
