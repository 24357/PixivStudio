import { Link, useLocation } from "react-router-dom";
import { UserRound } from "lucide-react";
import { useApp } from "../context/AppContext";
import { activeHub, HUBS } from "../lib/navigation";
import { LogoMark, SmartImage } from "./ui";

export function Sidebar() {
  const { auth, jobs, feedUnread, meta, openLogin, updateInfo } = useApp();
  const location = useLocation();
  const activeJobCount = jobs.filter(
    (job) =>
      job.status === "queued" ||
      job.status === "running" ||
      job.status === "paused",
  ).length;
  const hub = activeHub(location.pathname);
  const user = auth?.user;

  function badgeFor(hubId: string): string | null {
    if (hubId === "discover" && feedUnread > 0) {
      return feedUnread > 99 ? "99+" : String(feedUnread);
    }
    if (hubId === "downloads" && activeJobCount > 0) {
      return activeJobCount > 99 ? "99+" : String(activeJobCount);
    }
    return null;
  }

  return (
    <aside className="sidebar">
      <Link to="/" className="brand" aria-label="Pixiv Studio 首页">
        <LogoMark size={36} />
        <span className="brand-copy">
          <span className="brand-name">Pixiv Studio</span>
          <span className="brand-sub">P 站图片下载与整理</span>
        </span>
      </Link>

      <nav className="sidebar-nav" aria-label="主导航">
        {HUBS.map((item) => {
          const Icon = item.icon;
          const active = hub?.id === item.id;
          const badge = badgeFor(item.id);
          return (
            <Link
              key={item.id}
              to={item.to}
              className={`nav-item${active ? " active" : ""}`}
              aria-current={active ? "page" : undefined}
            >
              <Icon size={18} />
              <span>{item.label}</span>
              {item.id === "settings" && updateInfo?.available && !updateInfo.skipped &&
                <span className="nav-dot" aria-label="有新版本" />}
              {badge ? <span className="nav-count">{badge}</span> : null}
            </Link>
          );
        })}
      </nav>

      <div className="sidebar-footer">
        <button type="button" className="account-card" onClick={openLogin}>
          <span className="account-avatar account-avatar-sm">
            {user ? (
              <SmartImage
                src={user.profile_img_big || user.profile_img}
                alt={user.name}
                eager
                fallback={<UserRound size={18} />}
              />
            ) : (
              <UserRound size={18} />
            )}
          </span>
          <span className="account-copy">
            <span className="account-name">
              {auth === null ? "检查登录状态" : user ? user.name : "未登录 Pixiv"}
            </span>
            <span className="account-status">
              {auth === null ? "请稍候…" : user ? "已登录 · 点击管理账号" : "点击登录 Pixiv"}
            </span>
          </span>
        </button>
        <Link
          to="/settings?category=about"
          className="sidebar-version"
          title="关于 Pixiv Studio"
        >
          v{meta?.app_version ?? "1.0.0"} RC5
        </Link>
      </div>
    </aside>
  );
}
