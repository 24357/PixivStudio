import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { desktopApi, onPywebviewReady, type DesktopWindowBounds } from "../desktop";

type Direction = "n" | "s" | "e" | "w" | "ne" | "nw" | "se" | "sw";

const DIRECTIONS: Direction[] = ["n", "s", "e", "w", "ne", "nw", "se", "sw"];
const MIN_WIDTH = 1180;
const MIN_HEIGHT = 760;

interface DragState {
  direction: Direction;
  pointerId: number;
  startX: number;
  startY: number;
  bounds: DesktopWindowBounds;
}

export function ResizeHandles() {
  const [available, setAvailable] = useState(
    Boolean(desktopApi()?.get_window_bounds && desktopApi()?.set_window_bounds),
  );
  const dragRef = useRef<DragState | null>(null);
  const boundsRef = useRef<DesktopWindowBounds | null>(null);
  const pendingRef = useRef<DesktopWindowBounds | null>(null);
  const inFlightRef = useRef(false);
  const rafRef = useRef<number | null>(null);

  useEffect(
    () =>
      onPywebviewReady(() => {
        const api = desktopApi();
        setAvailable(Boolean(api?.get_window_bounds && api?.set_window_bounds));
        if (api?.get_window_bounds) {
          void api.get_window_bounds().then((bounds) => {
            if (bounds) boundsRef.current = bounds;
          }).catch(() => undefined);
        }
      }),
    [],
  );

  useEffect(
    () => () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    },
    [],
  );

  function flush() {
    if (inFlightRef.current) return;
    const bounds = pendingRef.current;
    const api = desktopApi();
    if (!bounds || !api?.set_window_bounds) return;
    pendingRef.current = null;
    inFlightRef.current = true;
    api
      .set_window_bounds(bounds.x, bounds.y, bounds.width, bounds.height)
      .then((actual) => {
        if (actual) boundsRef.current = actual;
      })
      .catch(() => undefined)
      .finally(() => {
        inFlightRef.current = false;
        if (pendingRef.current) schedule();
      });
  }

  function schedule() {
    if (inFlightRef.current || rafRef.current !== null) return;
    rafRef.current = requestAnimationFrame(() => {
      rafRef.current = null;
      flush();
    });
  }

  function queueBounds(bounds: DesktopWindowBounds) {
    pendingRef.current = bounds;
    schedule();
  }

  function boundsFor(drag: DragState, screenX: number, screenY: number): DesktopWindowBounds {
    const dx = screenX - drag.startX;
    const dy = screenY - drag.startY;
    const base = drag.bounds;
    let x = base.x;
    let y = base.y;
    let width = base.width;
    let height = base.height;
    if (drag.direction.includes("e")) width = base.width + dx;
    if (drag.direction.includes("w")) {
      width = base.width - dx;
      x = base.x + dx;
    }
    if (drag.direction.includes("s")) height = base.height + dy;
    if (drag.direction.includes("n")) {
      height = base.height - dy;
      y = base.y + dy;
    }
    if (width < MIN_WIDTH) {
      if (drag.direction.includes("w")) x = base.x + base.width - MIN_WIDTH;
      width = MIN_WIDTH;
    }
    if (height < MIN_HEIGHT) {
      if (drag.direction.includes("n")) y = base.y + base.height - MIN_HEIGHT;
      height = MIN_HEIGHT;
    }
    return { ...base, x, y, width, height };
  }

  function onPointerDown(direction: Direction, event: ReactPointerEvent<HTMLDivElement>) {
    if (event.button !== 0) return;
    const api = desktopApi();
    if (!api?.get_window_bounds) return;
    event.preventDefault();
    event.stopPropagation();
    const target = event.currentTarget;
    const startX = event.screenX;
    const startY = event.screenY;
    const pointerId = event.pointerId;
    target.setPointerCapture(pointerId);
    if (boundsRef.current && !boundsRef.current.maximized) {
      dragRef.current = { direction, pointerId, startX, startY, bounds: boundsRef.current };
    }
    void api
      .get_window_bounds()
      .then((bounds) => {
        if (!bounds || bounds.maximized) {
          dragRef.current = null;
          target.releasePointerCapture(pointerId);
          return;
        }
        boundsRef.current = bounds;
        const current = dragRef.current;
        if (current && current.pointerId === pointerId) {
          current.bounds = bounds;
        } else {
          dragRef.current = { direction, pointerId, startX, startY, bounds };
        }
      })
      .catch(() => {
        target.releasePointerCapture(pointerId);
      });
  }

  function onPointerMove(event: ReactPointerEvent<HTMLDivElement>) {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    event.preventDefault();
    queueBounds(boundsFor(drag, event.screenX, event.screenY));
  }

  function finishDrag(event: ReactPointerEvent<HTMLDivElement>) {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    dragRef.current = null;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    queueBounds(boundsFor(drag, event.screenX, event.screenY));
  }

  if (!available) return null;

  return (
    <div className="resize-layer" aria-hidden="true">
      {DIRECTIONS.map((direction) => (
        <div
          key={direction}
          className={`resize-handle resize-${direction}`}
          onPointerDown={(event) => onPointerDown(direction, event)}
          onPointerMove={onPointerMove}
          onPointerUp={finishDrag}
          onPointerCancel={finishDrag}
          onLostPointerCapture={() => {
            dragRef.current = null;
          }}
        />
      ))}
    </div>
  );
}
