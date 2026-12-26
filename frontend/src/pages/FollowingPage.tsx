import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ChevronRight,
  Image as ImageIcon,
  RefreshCw,
  Search,
  UserRound,
  Users,
} from "lucide-react";
import { ApiError, getFollowing } from "../api";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { formatCount, getErrorMessage } from "../lib/format";
import type { FollowingResponse, FollowingUser } from "../types";
import {
  Badge,
  Button,
  EmptyState,
  SmartImage,
  Spinner,
} from "../components/ui";

function matchesUser(user: FollowingUser, query: string): boolean {
  if (!query) return true;
  return (
    user.name.toLocaleLowerCase().includes(query) ||
    user.pixiv_id.toLocaleLowerCase().includes(query) ||
    user.comment.toLocaleLowerCase().includes(query) ||
    user.latest_works.some((work) => work.title.toLocaleLowerCase().includes(query))
  );
}

function FollowingLoading() {
  return (
    <div className="following-loading">
      <Spinner className="spinner-lg" />
      <span>正在读取关注列表…</span>
    </div>
  );
}

export function FollowingPage() {
  const { auth, openLogin } = useApp();
  const { toast } = useToast();
  const [data, setData] = useState<FollowingResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [authError, setAuthError] = useState(false);
  const [search, setSearch] = useState("");

  const loggedIn = Boolean(auth?.logged_in);

  useEffect(() => {
    if (!loggedIn) {
      setData(null);
      setError(null);
      setAuthError(false);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    let cancelled = false;
    setLoading(true);
    setError(null);
    setAuthError(false);
    getFollowing(false, controller.signal)
      .then((response) => {
        if (cancelled) return;
        setData(response);
        setLoading(false);
      })
      .catch((err) => {
        if (cancelled || controller.signal.aborted) return;
        setAuthError(
          err instanceof ApiError &&
            (err.code === "not_authenticated" || err.status === 401),
        );
        setError(getErrorMessage(err));
        setLoading(false);
      });
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [loggedIn]);

  async function refresh() {
    setRefreshing(true);
    setError(null);
    setAuthError(false);
    try {
      const response = await getFollowing(true);
      setData(response);
    } catch (err) {
      setAuthError(
        err instanceof ApiError &&
          (err.code === "not_authenticated" || err.status === 401),
      );
      const message = getErrorMessage(err);
      setError(message);
      toast(message, "error");
    } finally {
      setRefreshing(false);
    }
  }

  const filtered = useMemo(() => {
    const query = search.trim().toLocaleLowerCase();
    const users = data?.users ?? [];
    return query ? users.filter((user) => matchesUser(user, query)) : users;
  }, [data?.users, search]);

  const subtitle = loggedIn
    ? auth?.user
      ? `当前账号 ${auth.user.name} 关注的作者。点击卡片进入作者主页，挑选作品下载。`
      : "当前账号关注的作者。点击卡片进入作者主页，挑选作品下载。"
    : "登录后可以查看当前账号关注的作者，并直接进入作者主页挑选作品下载。";

  return (
    <div className="page-container following-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">关注列表</h1>
          <p className="page-subtitle">{subtitle}</p>
        </div>
        {loggedIn ? (
          <div className="page-head-actions">
            <Button
              variant="secondary"
              size="sm"
              loading={refreshing}
              onClick={() => void refresh()}
            >
              <RefreshCw size={14} /> 刷新关注列表
            </Button>
          </div>
        ) : null}
      </div>

      {!loggedIn ? (
        auth === null ? (
          <FollowingLoading />
        ) : (
          <EmptyState
            icon={<Users size={28} />}
            title="登录后查看关注列表"
            description="登录后可以直接查看当前 Pixiv 账号关注的作者，点击卡片进入作者主页挑选作品下载。"
            action={
              <Button variant="primary" onClick={openLogin}>
                登录 Pixiv
              </Button>
            }
          />
        )
      ) : loading && !data ? (
        <FollowingLoading />
      ) : authError || (error && !data) ? (
        <EmptyState
          icon={<Users size={28} />}
          title={authError ? "登录状态已失效" : "没有读取到关注列表"}
          description={error || "请稍后重试。"}
          action={
            authError ? (
              <Button variant="primary" onClick={openLogin}>
                重新登录
              </Button>
            ) : (
              <Button variant="primary" loading={refreshing} onClick={() => void refresh()}>
                <RefreshCw size={15} /> 重试
              </Button>
            )
          }
        />
      ) : data ? (
        <>
          {loading ? (
            <div className="refreshing-indicator">
              <Spinner /> 正在刷新关注列表…
            </div>
          ) : null}
          <div className="following-toolbar">
            <div className="toolbar-search">
              <Search size={16} />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="搜索作者名、Pixiv ID 或简介…"
                aria-label="搜索关注作者"
              />
              {search ? (
                <button
                  type="button"
                  className="input-clear"
                  onClick={() => setSearch("")}
                  aria-label="清除搜索"
                >
                  ×
                </button>
              ) : null}
            </div>
            <span
              className="works-summary"
              title={
                data.total > data.users.length
                  ? `Pixiv 返回 ${data.total} 位关注，其中 ${data.total - data.users.length} 位已注销或不可见`
                  : undefined
              }
            >
              显示 {formatCount(filtered.length)} / {formatCount(data.users.length)} 位作者
            </span>
          </div>

          {data.users.length === 0 ? (
            <EmptyState
              icon={<Users size={28} />}
              title="还没有关注任何作者"
              description="在 Pixiv 关注喜欢的作者后，点击上方「刷新关注列表」即可显示在这里。"
            />
          ) : filtered.length === 0 ? (
            <EmptyState
              icon={<Search size={26} />}
              title="没有匹配的关注作者"
              description="换一个关键词试试。"
              action={
                <Button variant="secondary" onClick={() => setSearch("")}>
                  清除搜索
                </Button>
              }
            />
          ) : (
            <div className="following-grid">
              {filtered.map((user) => {
                const latest = user.latest_works[0];
                return (
                  <Link
                    key={user.id}
                    to={`/author/${user.id}`}
                    className="following-card"
                    title={`进入 ${user.name} 的作品页`}
                  >
                    <div className="following-card__top">
                      <div className="following-avatar">
                        <SmartImage
                          src={user.avatar_url}
                          alt={user.name}
                          fallback={<UserRound size={20} />}
                        />
                      </div>
                      <div className="following-card__main">
                        <div className="following-name-row">
                          <h3 title={user.name}>{user.name}</h3>
                          {user.mutual ? <Badge tone="accent">互相关注</Badge> : null}
                          {user.premium ? <Badge tone="warning">Premium</Badge> : null}
                          {user.is_blocking ? <Badge tone="danger">已屏蔽</Badge> : null}
                        </div>
                        <div className="following-pixiv-id">
                          {user.pixiv_id ? `@${user.pixiv_id}` : `作者 ID ${user.id}`}
                        </div>
                      </div>
                      <ChevronRight className="following-chevron" size={18} />
                    </div>
                    {user.comment ? (
                      <p className="following-comment" title={user.comment}>
                        {user.comment}
                      </p>
                    ) : (
                      <p className="following-comment following-comment-empty">暂无简介</p>
                    )}
                    {latest ? (
                      <div className="following-latest">
                        <ImageIcon size={13} />
                        <span className="following-latest-title">
                          最新：{latest.title}
                        </span>
                        {latest.x_restrict > 0 ? <Badge tone="r18">R-18</Badge> : null}
                        <span className="following-latest-date">{latest.date_local}</span>
                      </div>
                    ) : (
                      <div className="following-latest following-latest-empty">
                        <ImageIcon size={13} />
                        <span className="following-latest-title">暂无公开作品</span>
                      </div>
                    )}
                  </Link>
                );
              })}
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
