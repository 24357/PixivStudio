import { Suspense, useEffect, useRef, type CSSProperties } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { CircleAlert } from "lucide-react";
import { useApp } from "../context/AppContext";
import { LoginDialog } from "./LoginDialog";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import { HubTabs } from "./HubTabs";
import { CommandPalette } from "./CommandPalette";
import { PrivacyLockScreen } from "./PrivacyLockScreen";
import { WindowTitleBar } from "./WindowTitleBar";
import { ResizeHandles } from "./ResizeHandles";
import { NetworkBanner } from "./NetworkBanner";
import { LogoMark, Spinner } from "./ui";
import { ErrorBoundary } from "./ErrorBoundary";
import { ToastViewport } from "../context/ToastContext";
import { localImageUrl } from "../api";

import { useReturnPosition } from "../hooks/useRouteState";

export function Layout() {
  const { settings, bootError, resolvedTheme, privacyLocked } = useApp();
  const location = useLocation();
  const scrollRef = useRef<HTMLElement>(null);

  useReturnPosition(scrollRef, privacyLocked || !settings);
  useEffect(() => {
    let timer = 0;
    const update = () => {
      clearTimeout(timer);
      const browsing = ["/library/images","/wallpaper"].includes(location.pathname);
      const idle = document.hidden || privacyLocked || !browsing;
      timer = window.setTimeout(() => {
        const bridge = (window as any).pywebview?.api;
        if (bridge?.gallery_memory) void bridge.gallery_memory(idle).catch(()=>undefined);
      }, idle ? 12000 : 0);
    };
    update();
    document.addEventListener("visibilitychange",update);
    window.addEventListener("pywebviewready",update);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange",update);
      window.removeEventListener("pywebviewready",update);
    };
  },[location.pathname,privacyLocked]);

  useEffect(() => {
    if (privacyLocked) {
      document.title = "Pixiv Studio · 已锁定";
      return;
    }
    let title = "Pixiv Studio";
    if (location.pathname === "/downloads") title = "下载队列 · Pixiv Studio";
    if (location.pathname === "/following") title = "关注列表 · Pixiv Studio";
    if (location.pathname === "/library") title = "本地作品 · Pixiv Studio";
    if (location.pathname === "/rankings") title = "热门榜单 · Pixiv Studio";
    if (location.pathname === "/feed") title = "关注动态 · Pixiv Studio";
    if (location.pathname === "/search") title = "搜索 · Pixiv Studio";
    if (location.pathname === "/bookmarks") title = "我的收藏 · Pixiv Studio";
    if (location.pathname === "/settings") title = "设置 · Pixiv Studio";
    if (location.pathname === "/settings/help") title = "使用教程 · Pixiv Studio";
    if (location.pathname === "/wallpaper") title = "壁纸 · Pixiv Studio";
    if (location.pathname === "/ugoira") title = "动图 · Pixiv Studio";
    if (location.pathname === "/authors" || location.pathname.startsWith("/author/")) {
      title = "作者浏览 · Pixiv Studio";
    }
    document.title = title;
  }, [location.pathname, privacyLocked]);

  if (!settings) {
    return (
      <div className="app-frame">
        <WindowTitleBar />
        <div className="boot-screen">
          {bootError ? (
            <>
              <div className="boot-icon boot-icon-error">
                <CircleAlert size={28} />
              </div>
              <h1>无法启动 Pixiv Studio</h1>
              <p>{bootError}</p>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => window.location.reload()}
              >
                重新尝试
              </button>
            </>
          ) : (
            <>
              <LogoMark size={58} />
              <Spinner className="spinner-lg boot-spinner" />
              <h1>正在启动 Pixiv Studio</h1>
              <p>正在读取本地配置与下载任务…</p>
            </>
          )}
        </div>
        <ToastViewport />
        <ResizeHandles />
      </div>
    );
  }

  if (privacyLocked && settings.privacy_pin_set) {
    return (
      <div className="app-frame privacy-locked-frame">
        <WindowTitleBar />
        <PrivacyLockScreen />
        <ResizeHandles />
      </div>
    );
  }

  return (
    <div
      className="app-frame"
      style={
        {
          "--app-wallpaper": settings.app_wallpaper
            ? `url("${localImageUrl(settings.app_wallpaper, 1920)}")`
            : "none",
          "--app-wallpaper-veil": settings.app_wallpaper
            ? resolvedTheme === "dark"
              ? "rgba(14, 16, 21, 0.76)"
              : "rgba(244, 245, 248, 0.72)"
            : "transparent",
          "--sidebar-wallpaper": settings.sidebar_wallpaper
            ? `url("${localImageUrl(settings.sidebar_wallpaper, 1280)}")`
            : "none",
          "--sidebar-wallpaper-veil": settings.sidebar_wallpaper
            ? resolvedTheme === "dark"
              ? "rgba(18, 20, 26, 0.76)"
              : "rgba(251, 251, 253, 0.8)"
            : "transparent",
        } as CSSProperties
      }
    >
      <WindowTitleBar />
      <div className="app-shell">
        <Sidebar />
        <div className="app-main">
          <TopBar />
          <HubTabs />
          <main className="page-scroll" ref={scrollRef}>
            <NetworkBanner />
            <ErrorBoundary>
              <Suspense
                fallback={
                  <div className="loading-row page-loading-row">
                    <Spinner /> 正在加载页面…
                  </div>
                }
              >
                <Outlet />
              </Suspense>
            </ErrorBoundary>
          </main>
        </div>
        <LoginDialog />
        <CommandPalette />
        <ToastViewport />
      </div>
      <ResizeHandles />
    </div>
  );
}
