import React, { useEffect, useRef } from "react";
import { AlertTriangle } from "lucide-react";

/**
 * Accessible native <dialog> confirmation modal for destructive operations.
 * Uses showModal() for browser top-layer, Esc handling, inert background, and focus return.
 */
export function ConfirmDialog({
  open,
  title = "Confirm action",
  message,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  destructive = true,
  onConfirm,
  onCancel,
}) {
  const dialogRef = useRef(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  const handleClose = () => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const ret = dialog.returnValue;
    dialog.returnValue = "";
    if (ret === "confirm") {
      onConfirm?.();
    } else {
      onCancel?.();
    }
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="confirm-dialog-title"
      onClose={handleClose}
      className="m-auto w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-2xl"
    >
      <div className="flex items-start gap-3">
        <div
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${
            destructive ? "bg-rose-100 text-rose-600" : "bg-indigo-100 text-indigo-600"
          }`}
        >
          <AlertTriangle className="h-5 w-5" aria-hidden="true" />
        </div>
        <div>
          <h1 id="confirm-dialog-title" className="text-lg font-semibold text-slate-900">
            {title}
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">{message}</p>
        </div>
      </div>

      <form method="dialog" className="mt-6 flex justify-end gap-3">
        <button
          type="submit"
          value="cancel"
          autoFocus
          className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          {cancelLabel}
        </button>
        <button
          type="submit"
          value="confirm"
          className={`rounded-lg px-4 py-2 text-sm font-medium text-white ${
            destructive
              ? "bg-rose-600 hover:bg-rose-700"
              : "bg-indigo-600 hover:bg-indigo-700"
          }`}
        >
          {confirmLabel}
        </button>
      </form>
    </dialog>
  );
}
