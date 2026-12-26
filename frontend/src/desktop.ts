export interface DesktopWindowBounds {
  x: number;
  y: number;
  width: number;
  height: number;
  scale: number;
  maximized: boolean;
}

export interface DesktopInfo {
  tray_available: boolean;
  maximized: boolean;
}

export interface DesktopApi {
  desktop_ready?: () => Promise<boolean>;
  get_desktop_info?: () => Promise<DesktopInfo>;
  minimize?: () => Promise<boolean>;
  toggle_maximize?: () => Promise<boolean>;
  is_maximized?: () => Promise<boolean>;
  get_window_bounds?: () => Promise<DesktopWindowBounds | null>;
  set_window_bounds?: (
    x: number,
    y: number,
    width: number,
    height: number,
  ) => Promise<DesktopWindowBounds | null>;
  hide_to_tray?: () => Promise<boolean>;
  exit_app?: () => Promise<boolean>;
  notify?: (title: string, message: string) => Promise<void>;
  notify_user?: (title: string, message: string) => Promise<void>;
  tray_available?: () => Promise<boolean>;
}

declare global {
  interface Window {
    pywebview?: {
      api?: DesktopApi;
    };
  }
}

export function desktopApi(): DesktopApi | null {
  return window.pywebview?.api ?? null;
}

export function onPywebviewReady(callback: () => void): () => void {
  if (window.pywebview?.api) {
    callback();
    return () => undefined;
  }
  const listener = () => callback();
  window.addEventListener("pywebviewready", listener);
  return () => window.removeEventListener("pywebviewready", listener);
}

export function notifyDesktop(title: string, message: string): void {
  try {
    void desktopApi()?.notify_user?.(title, message)?.catch?.(() => undefined);
  } catch {
    // Desktop integrations are optional when the UI runs in a normal browser.
  }
}
