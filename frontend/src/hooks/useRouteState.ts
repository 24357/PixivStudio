import { useLayoutEffect, useState, type RefObject } from "react";
import { useLocation } from "react-router-dom";

// Bounded to this window. No searches or paths written to local storage.
const memory = new Map<string, Map<string, unknown>>();
function cache(key: string) {
  const data = memory.get(key) ?? new Map<string, unknown>();
  memory.delete(key);
  memory.set(key, data);
  if (memory.size > 64) memory.delete(memory.keys().next().value!);
  return data;
}

export function useRouteState<T>(name: string, initial: T | (() => T)) {
  const loc = useLocation();
  const key = loc.pathname + loc.search;
  const [value, setValue] = useState<T>(() => {
    const saved = memory.get(key);
    if (saved?.has(name)) return saved.get(name) as T;
    return typeof initial === "function" ? (initial as () => T)() : initial;
  });
  useLayoutEffect(() => { cache(key).set(name, value); }, [key, name, value]);
  return [value, setValue] as const;
}

export function useReturnPosition(ref: RefObject<HTMLElement | null>, locked: boolean) {
  const loc = useLocation();
  const path = loc.pathname + loc.search;
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || locked) return;
    const record = cache(path);
    const top = Number(record.get("scroll") || 0);
    let restoring = top > 0;
    const observer = new ResizeObserver(restore);
    function stop() { restoring = false; observer.disconnect(); mutations.disconnect(); }
    function observe() { for (const child of el!.children) observer.observe(child); restore(); }
    function restore() {
      el!.scrollTop = top;
      if (Math.abs(el!.scrollTop - top) < 2) stop();
    }
    const mutations = new MutationObserver(observe);
    const save = () => { if (!restoring) record.set("scroll", el.scrollTop); };
    const timer = window.setTimeout(stop, 6000);
    mutations.observe(el, { childList: true });
    observe();
    el.addEventListener("scroll", save);
    for (const event of ["wheel","pointerdown","keydown"]) window.addEventListener(event, stop, true);
    return () => {
      stop();
      clearTimeout(timer);
      el.removeEventListener("scroll", save);
      for (const event of ["wheel","pointerdown","keydown"]) window.removeEventListener(event, stop, true);
    };
  }, [path, locked, ref]);
}
