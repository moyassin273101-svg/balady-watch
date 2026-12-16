"use client";

import { useState } from "react";

import { importFailure, saveBlob, type ImportFailure } from "@/lib/license-import";
import { commitMaster, downloadMasterTemplate, MASTER_TEMPLATE_FILENAME, previewMaster } from "@/lib/master-import";
import type { MasterImportPreview, MasterImportResult } from "@/types";

export interface MasterProblem {
  kind: ImportFailure;
  message: string;
}

/**
 * The master sheet import: pick a file → preview (nothing written) → commit → result.
 * A commit refused with `import_changed` (409) or `import_expired` (410) drops the preview:
 * the person uploads the file again for a new preview. Other refusals keep it.
 */
export function useMasterImport() {
  const [preview, setPreview] = useState<MasterImportPreview | null>(null);
  const [result, setResult] = useState<MasterImportResult | null>(null);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState<MasterProblem | null>(null);

  const run = async (work: () => Promise<void>, onFail?: (found: MasterProblem) => void): Promise<void> => {
    setPending(true);
    setProblem(null);
    try {
      await work();
    } catch (cause) {
      const found = { kind: importFailure(cause), message: cause instanceof Error ? cause.message : "" };
      setProblem(found);
      onFail?.(found);
    } finally {
      setPending(false);
    }
  };

  return {
    preview,
    result,
    pending,
    problem,
    template: () => run(async () => saveBlob(await downloadMasterTemplate(), MASTER_TEMPLATE_FILENAME)),
    upload: (file: File) => run(async () => setPreview(await previewMaster(file))),
    commit: () =>
      run(
        async () => {
          if (preview) setResult(await commitMaster(preview.import_id));
        },
        (found) => found.kind !== "other" && setPreview(null),
      ),
    restart: () => {
      setPreview(null);
      setResult(null);
      setProblem(null);
    },
  };
}

export type MasterImportState = ReturnType<typeof useMasterImport>;
