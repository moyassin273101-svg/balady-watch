"use client";

import { useState } from "react";

import { commitImport, downloadTemplate, importFailure, previewImport, saveBlob, TEMPLATE_FILENAME, type ImportFailure } from "@/lib/license-import";
import type { ImportPreview, ImportResult } from "@/types";

export interface ImportProblem {
  kind: ImportFailure;
  message: string;
}

function problemOf(cause: unknown): ImportProblem {
  return { kind: importFailure(cause), message: cause instanceof Error ? cause.message : "" };
}

/**
 * The Excel import: pick a file → preview (nothing written) → commit → result.
 * A commit refused with `import_changed` or `import_expired` drops the preview: the person
 * uploads the file again. Other refusals keep it for another try.
 */
export function useLicenseImport() {
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState<ImportProblem | null>(null);

  const run = async (work: () => Promise<void>, onFail?: (found: ImportProblem) => void): Promise<void> => {
    setPending(true);
    setProblem(null);
    try {
      await work();
    } catch (cause) {
      const found = problemOf(cause);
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
    template: () => run(async () => saveBlob(await downloadTemplate(), TEMPLATE_FILENAME)),
    upload: (file: File) => run(async () => setPreview(await previewImport(file))),
    commit: () =>
      run(
        async () => {
          if (preview) setResult(await commitImport(preview.import_id));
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

export type LicenseImportState = ReturnType<typeof useLicenseImport>;
