import { useCallback, useEffect, useRef, useState } from "react";
import { Copy, Minus, Square, X } from "lucide-react";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { desktopApi, onPywebviewReady } from "../desktop";
import type { CloseBehavior } from "../types";
import { Modal } from "./Modal";
import { Badge, Button, LogoMark } from "./ui";

function isActiveJob(status: string): boolean {
  return status === "queued" || status === "running" || status === "paused";
}

export function WindowTitleBar() {
  const { settings, jobs, updateSettings } = useApp();
  const { toast } = useToast();
  const [maximized, setMaximized] = useState(false);
  const [trayAvailable, setTrayAvailable] = useState<boolean | null>(null);
  const [dialog, setDialog] = useState<"preference" | "exit-active" | null>(null);
  const [selectedBehavior, setSelectedBehavior] = useState<CloseBehavior>("tray");
  const [busy, setBusy] = useState(false);
  const closeBusy = useRef(false);
  const dialogRef = useRef<typeof dialog>(null);
  const requestCloseRef = useRef<() => void>(() => undefined);
  const activeCount = jobs.filter((job) => isActiveJob(job.status)).length;

  dialogRef.current = dialog;

  useEffect(() => {
    document.body.classList.toggle("window-maximized", maximized);
    return () => document.body.classList.remove("window-maximized");
  }, [maximized]);

  useEffect(() => {
    const cleanupReady = onPywebviewReady(() => {
      const api = desktopApi();
      if (!api) return;
      void api.desktop_ready?.();
      void api
        .get_desktop_info?.()
        .then((info) => {
          if (info) {
            setTrayAvailable(Boolean(info.tray_available));
            setMaximized(Boolean(info.maximized));
          }
        })
        .catch(() => undefined);
      void api
        .is_maximized?.()
        .then((value) => setMaximized(Boolean(value)))
        .catch(() => undefined);
    });

    let resizeTimer: number | undefined;
    const onResize = () => {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(() => {
        const api = desktopApi();
        if (!api?.is_maximized) return;
        void api
          .is_maximized()
          .then((value) => setMaximized(Boolean(value)))
          .catch(() => undefined);
      }, 80);
    };
    const onCloseRequest = () => {
      if (dialogRef.current) {
        setDialog((current) => current ?? "preference");
        return;
      }
      requestCloseRef.current();
    };
    window.addEventListener("resize", onResize);
    window.addEventListener("pixivstudio:request-close", onCloseRequest);
    return () => {
      cleanupReady();
      window.clearTimeout(resizeTimer);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pixivstudio:request-close", onCloseRequest);
    };
  }, []);

  const hideToTray = useCallback(async () => {
    const api = desktopApi();
    if (!api?.hide_to_tray) {
      toast("系统托盘不可用，无法最小化到托盘", "error");
      return;
    }
    try {
      const hidden = await api.hide_to_tray();
      if (!hidden) {
        setTrayAvailable(false);
        toast("系统托盘不可用，无法最小化到托盘", "error");
      }
    } catch {
      toast("最小化到托盘失败", "error");
    }
  }, [toast]);

  const exitApp = useCallback(async () => {
    const api = desktopApi();
    if (!api?.exit_app) {
      toast("当前不是桌面窗口，无法退出应用", "info");
      return;
    }
    try {
      await api.exit_app();
    } catch {
      toast("退出应用失败", "error");
    }
  }, [toast]);

  const requestClose = useCallback(() => {
    if (closeBusy.current) return;
    if (!settings) {
      void exitApp();
      return;
    }
    const behavior = settings?.close_behavior ?? "ask";
    const active = jobs.filter((job) => isActiveJob(job.status)).length;

    if (behavior === "tray") {
      if (trayAvailable === false) {
        setSelectedBehavior("exit");
        setDialog("preference");
        return;
      }
      void hideToTray();
      return;
    }
    if (behavior === "exit") {
      if (active > 0) setDialog("exit-active");
      else void exitApp();
      return;
    }
    setSelectedBehavior(trayAvailable === false ? "exit" : "tray");
    setDialog("preference");
  }, [exitApp, hideToTray, jobs, settings?.close_behavior, trayAvailable]);

  requestCloseRef.current = requestClose;

  async function minimizeWindow() {
    try {
      await desktopApi()?.minimize?.();
    } catch {
      toast("最小化窗口失败", "error");
    }
  }

  async function toggleMaximize() {
    try {
      const api = desktopApi();
      if (!api?.toggle_maximize) return;
      const next = await api.toggle_maximize();
      setMaximized(Boolean(next));
    } catch {
      toast("调整窗口大小失败", "error");
    }
  }

  async function confirmPreference() {
    if (busy) return;
    if (selectedBehavior === "tray" && trayAvailable === false) {
      toast("系统托盘不可用，请选择直接退出", "error");
      return;
    }
    setBusy(true);
    closeBusy.current = true;
    try {
      const behavior = selectedBehavior;
      await updateSettings({ close_behavior: behavior });
      setDialog(null);
      if (behavior === "tray") {
        await hideToTray();
      } else if (activeCount > 0) {
        setDialog("exit-active");
      } else {
        await exitApp();
      }
    } catch {
      toast("保存关闭偏好失败", "error");
    } finally {
      closeBusy.current = false;
      setBusy(false);
    }
  }

  async function confirmExit() {
    if (busy) return;
    setBusy(true);
    try {
      await exitApp();
    } finally {
      setBusy(false);
    }
  }

  async function minimizeInstead() {
    if (busy) return;
    setDialog(null);
    await hideToTray();
  }

  const activeLabel = activeCount > 0 ? `当前有 ${activeCount} 个下载任务尚未完成。` : "";

  return (
    <>
      <div className="window-titlebar">
        <div className="window-controls" role="group" aria-label="窗口控制">
          <button
            type="button"
            className="window-control"
            onClick={() => void minimizeWindow()}
            title="最小化到任务栏"
            aria-label="最小化到任务栏"
          >
            <Minus size={15} />
          </button>
          <button
            type="button"
            className="window-control"
            onClick={() => void toggleMaximize()}
            title={maximized ? "还原窗口" : "最大化窗口"}
            aria-label={maximized ? "还原窗口" : "最大化窗口"}
          >
            {maximized ? <Copy size={13} /> : <Square size={13} />}
          </button>
          <button
            type="button"
            className="window-control window-control-close"
            onClick={requestClose}
            title="关闭"
            aria-label="关闭"
          >
            <X size={15} />
          </button>
        </div>
        <div
          className="window-titlebar-drag pywebview-drag-region"
          onDoubleClick={() => void toggleMaximize()}
        >
          <LogoMark size={17} />
          <span className="window-titlebar-title">Pixiv Studio</span>
        </div>
      </div>

      <Modal
        open={dialog === "preference"}
        onClose={() => setDialog(null)}
        className="window-dialog"
        ariaLabel="关闭窗口偏好"
      >
        <div className="window-dialog__head">
          <h2>关闭 Pixiv Studio</h2>
          <p>请选择以后点击关闭按钮时的处理方式。</p>
        </div>
        <div className="window-dialog__body">
          <button
            type="button"
            role="radio"
            aria-checked={selectedBehavior === "tray"}
            className={`close-choice${selectedBehavior === "tray" ? " is-selected" : ""}`}
            disabled={trayAvailable === false}
            onClick={() => setSelectedBehavior("tray")}
          >
            <span className="close-choice__copy">
              <strong>最小化到系统托盘</strong>
              <span>下载、关注动态和后台刷新继续运行。</span>
            </span>
            <span className="close-choice__mark">
              {trayAvailable === false ? "不可用" : <Badge tone="accent">推荐</Badge>}
            </span>
          </button>
          <button
            type="button"
            role="radio"
            aria-checked={selectedBehavior === "exit"}
            className={`close-choice${selectedBehavior === "exit" ? " is-selected" : ""}`}
            onClick={() => setSelectedBehavior("exit")}
          >
            <span className="close-choice__copy">
              <strong>直接退出程序</strong>
              <span>关闭应用；下次启动时会恢复未完成任务。</span>
            </span>
          </button>
          {activeCount > 0 ? (
            <div className="window-dialog__warning">
              当前有 {activeCount} 个下载任务尚未完成，直接退出会中断下载；下次启动时会自动恢复。
            </div>
          ) : null}
        </div>
        <div className="window-dialog__actions">
          <Button variant="ghost" onClick={() => setDialog(null)} disabled={busy}>
            取消
          </Button>
          <Button variant="primary" onClick={() => void confirmPreference()} loading={busy}>
            确定
          </Button>
        </div>
      </Modal>

      <Modal
        open={dialog === "exit-active"}
        onClose={() => setDialog(null)}
        className="window-dialog"
        ariaLabel="退出确认"
      >
        <div className="window-dialog__head">
          <h2>还有下载任务未完成</h2>
          <p>{activeLabel}</p>
        </div>
        <div className="window-dialog__body">
          <div className="window-dialog__warning">
            直接退出会中断当前下载。已下载的文件会保留，下次启动应用时会自动恢复未完成任务。
          </div>
        </div>
        <div className="window-dialog__actions">
          <Button variant="ghost" onClick={() => setDialog(null)} disabled={busy}>
            取消
          </Button>
          {trayAvailable !== false ? (
            <Button variant="secondary" onClick={() => void minimizeInstead()} disabled={busy}>
              最小化到托盘
            </Button>
          ) : null}
          <Button variant="danger" onClick={() => void confirmExit()} loading={busy}>
            仍然退出
          </Button>
        </div>
      </Modal>
    </>
  );
}
