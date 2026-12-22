"use client";

import { useEffect, useRef, type ReactNode } from "react";

/**
 * A native modal `<dialog>` opened on mount. Escape closes it unless a request is pending;
 * `labelledBy` is the id of its heading.
 */
export function Modal({ labelledBy, pending, onClose, children }: {
  labelledBy: string;
  pending: boolean;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={(event) => (event.preventDefault(), pending || onClose())}
      aria-labelledby={labelledBy}
      className="m-auto w-full max-w-lg rounded-xl border border-line bg-surface p-5 text-ink backdrop:bg-ink/40"
    >
      {children}
    </dialog>
  );
}
