import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Lock,
  LogIn,
  Moon,
  Search,
  Sun,
  UserRound,
  Wifi,
  WifiOff,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { getErrorMessage } from "../lib/format";
import { Button, SmartImage } from "./ui";

export function TopBar() {
  const {
    auth,
    settings,
    networkStatus,
    updateInfo,
    resolvedTheme,
    updateSettings,
    openLogin,
    openCommand,
    lockApp,
  } = useApp();
  const { toast } = useToast();
  const navigate = useNavigate();
  const [themeBusy, setThemeBusy] = useState(false);

  const [menu, setMenu] = useState(false);
  const account = useRef<HTMLDivElement>(null);
  const available = updateInfo?.available && !updateInfo.skipped;
  useEffect(() => {
    if (!menu) return;
    function dismiss(event: MouseEvent) {
      if (!account.current?.contains(event.target as Node)) setMenu(false);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") setMenu(false);
    }
    document.addEventListener("mousedown", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [menu]);

  async function toggleTheme() {
    if (!settings || themeBusy) return;
    const next = resolvedTheme === "dark" ? "light" : "dark";
    setThemeBusy(true);
    try {
      await updateSettings({ theme: next });
    } catch (error) {
      toast(getErrorMessage(error), "error");
    } finally {
      setThemeBusy(false);
    }
  }

  function handleLock() {
    if (!lockApp()) {
      toast("请先在「设置 → 外观与窗口」中设置隐私 PIN", "info");
    }
  }

  const user = auth?.user;
  const networkState =
    networkStatus === null || networkStatus.pixiv_reachable === null
      ? "checking"
      : networkStatus.pixiv_reachable
        ? "online"
        : "offline";
  const networkLabel =
    networkState === "checking"
      ? "检测中"
      : networkState === "offline"
        ? "Pixiv 不可达"
        : networkStatus?.active_proxy
          ? "代理"
          : "直连";
  const networkTitle = networkStatus
    ? `${networkStatus.message} · 点击查看网络与代理设置`
    : "正在检测网络…";

  return (
    <header className="topbar">
      <button
        type="button"
        className="command-trigger"
        onClick={openCommand}
        aria-label="打开命令面板"
      >
        <Search size={16} />
        <span>搜索或跳转</span>
        <span className="kbd-hint">Ctrl K</span>
      </button>
      <div className="topbar-actions">
        <button
          type="button"
          className={`proxy-pill proxy-pill-${networkState}`}
          onClick={() => navigate("/settings")}
          title={networkTitle}
          aria-label={`网络状态：${networkLabel}。${networkTitle}`}
        >
          {networkState === "offline" ? <WifiOff size={15} /> : <Wifi size={15} />}
          <span>{networkLabel}</span>
        </button>
        <Button
          variant="ghost"
          iconOnly
          size="sm"
          onClick={handleLock}
          title="锁定界面"
          aria-label="锁定界面"
        >
          <Lock size={17} />
        </Button>
        <Button
          variant="ghost"
          iconOnly
          onClick={toggleTheme}
          loading={themeBusy}
          title={resolvedTheme === "dark" ? "切换到浅色主题" : "切换到深色主题"}
          aria-label={resolvedTheme === "dark" ? "切换到浅色主题" : "切换到深色主题"}
        >
          {resolvedTheme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
        </Button>
        {user ? (
          <div className="topbar-account-wrap" ref={account}>
          <button type="button" className="topbar-account" onClick={() => setMenu(!menu)}
            title="账号与设置" aria-haspopup="menu" aria-expanded={menu}>
            <span className="account-avatar account-avatar-xs">
              <SmartImage
                src={user.profile_img_big || user.profile_img}
                alt={user.name}
                eager
                fallback={<UserRound size={14} />}
              />
            </span>
            <span className="topbar-account-name">{user.name}</span>
            {available && <span className="user-menu-dot" aria-label="有新版本" />}
          </button>
          {menu && <div className="user-menu" role="menu" aria-label="账号与设置">
            <div className="user-menu-head"><span className="user-menu-name">{user.name}</span></div>
            <button className="user-menu-item" role="menuitem" onClick={() => { setMenu(false); openLogin(); }}>账号与登录</button>
            <button className="user-menu-item" role="menuitem" onClick={() => { setMenu(false); navigate("/settings"); }}>设置</button>
            <button className="user-menu-item" role="menuitem" onClick={() => { setMenu(false); navigate("/settings?category=about"); }}>关于与帮助</button>
            <div className="user-menu-sep" />
            <button className="user-menu-item" role="menuitem" disabled={themeBusy}
              onClick={() => { setMenu(false); void toggleTheme(); }}>
              {resolvedTheme === "dark" ? "切换到浅色主题" : "切换到深色主题"}
            </button>
            <button className="user-menu-item" role="menuitem" onClick={() => { setMenu(false); handleLock(); }}>锁定界面</button>
          </div>}
          </div>
        ) : (
          <button
            type="button"
            className="topbar-login"
            onClick={openLogin}
            disabled={auth === null}
          >
            <LogIn size={16} />
            <span>{auth === null ? "检查中" : "登录"}</span>
          </button>
        )}
      </div>
    </header>
  );
}
