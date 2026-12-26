import { useLayoutEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { classNames } from "../lib/format";

export function Modal({
  open,
  onClose,
  children,
  className,
  ariaLabel,
}: {
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  className?: string;
  ariaLabel?: string;
}) {
  const dialog = useRef<HTMLDivElement>(null);
  const dismiss = useRef(onClose);
  useLayoutEffect(() => { dismiss.current = onClose; });

  useLayoutEffect(() => {
    const panel = dialog.current;
    if (!open || !panel) return;
    const previous = document.body.classList.contains("modal-open");
    const trigger = document.activeElement;
    document.body.classList.add("modal-open");
    const controls = () => [...panel.querySelectorAll<HTMLElement>(
      'button, input, select, textarea, a[href], [tabindex]'
    )].filter(el => el.tabIndex >= 0 && !el.matches(":disabled") && el.getClientRects().length);
    const focusFirst = () => (controls()[0] ?? panel).focus();
    if (!panel.contains(document.activeElement)) focusFirst();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.isComposing || event.defaultPrevented) return;
      const stack = document.querySelectorAll(".modal-layer .modal");
      if (stack[stack.length - 1] !== panel) return;
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        dismiss.current();
      } else if (event.key === "Tab") {
        const items = controls();
        const index = items.indexOf(document.activeElement as HTMLElement);
        if (index === -1 || (event.shiftKey ? index === 0 : index === items.length - 1)) {
          event.preventDefault();
          (items[event.shiftKey ? items.length - 1 : 0] ?? panel).focus();
        }
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      if (!previous) document.body.classList.remove("modal-open");
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus({ preventScroll: true });
    };
  }, [open]);

  if (!open) return null;

  return createPortal(
    <div className="modal-layer">
      <div className="modal-backdrop" onMouseDown={onClose} />
      <div
        className={classNames("modal", className)}
        ref={dialog}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={ariaLabel}
      >
        {children}
      </div>
    </div>,
    document.body,
  );
}
