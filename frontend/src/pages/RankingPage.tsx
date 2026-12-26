import { useRouteState } from "../hooks/useRouteState";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  LogIn,
  RefreshCw,
  X,
} from "lucide-react";
import { getFollowing, getRankings } from "../api";
import { BatchDownloadBar } from "../components/BatchDownloadBar";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { formatCount, getErrorMessage } from "../lib/format";
import type {
  FollowingResponse,
  RankingItem,
  RankingResponse,
  WorkSummary,
} from "../types";
import { WorkCard } from "../components/WorkCard";
import { WorkDetailDrawer } from "../components/WorkDetailDrawer";
import {
  Badge,
  Button,
  EmptyState,
  Segmented,
  SmartImage,
  Spinner,
  Toggle,
} from "../components/ui";

type Period = "day" | "week" | "month";
type Content = "all" | "illust" | "ugoira" | "manga" | "novel";
type Special = "general" | "rookie" | "original" | "ai" | "male" | "female";

const PERIOD_OPTIONS: { value: Period; label: string }[] = [
  { value: "day", label: "今日" },
  { value: "week", label: "本周" },
  { value: "month", label: "本月" },
];
const CONTENT_OPTIONS: { value: Content; label: string }[] = [
  { value: "all", label: "综合" },
  { value: "illust", label: "插画" },
  { value: "ugoira", label: "动图" },
  { value: "manga", label: "漫画" },
  { value: "novel", label: "小说" },
];
const SPECIAL_OPTIONS: { value: Special; label: string }[] = [
  { value: "general", label: "总榜" },
  { value: "rookie", label: "新人" },
  { value: "original", label: "原创" },
  { value: "ai", label: "AI生成" },
  { value: "male", label: "受男性欢迎" },
  { value: "female", label: "受女性欢迎" },
];

function todayString(): string {
  const value = new Date();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${value.getFullYear()}-${month}-${day}`;
}

function isActiveStatus(status: string): boolean {
  return status === "queued" || status === "running" || status === "paused";
}

function toWorkSummary(item: RankingItem): WorkSummary {
  return {
    id: item.id,
    author_id: item.author_id,
    author_name: item.author_name,
    title: item.title,
    date_utc: item.date_utc,
    date_local: item.date_local,
    datetime_local: item.date_display || item.date_local,
    page_count: item.page_count,
    x_restrict: item.x_restrict,
    illust_type: item.illust_type,
    ai_type: item.ai_type,
    thumb_url: item.thumb_url,
    tags: item.tags,
    is_masked: item.is_masked,
    width: item.width,
    height: item.height,
    index: item.rank,
    is_downloaded: item.is_downloaded,
    library_folder: item.library_folder,
    active_job_id: item.active_job_id,
    active_job_status: item.active_job_status,
  };
}

function NovelRankingCard({
  item,
  blurR18,
  onOpenExternal,
}: {
  item: RankingItem;
  blurR18: boolean;
  onOpenExternal: () => void;
}) {
  const r18 = item.x_restrict > 0;
  return (
    <article className="work-card novel-card">
      <button type="button" className="work-card__open" onClick={onOpenExternal}>
        <div className={`work-card__cover${r18 && blurR18 ? " is-blurred" : ""}`}>
          <SmartImage src={item.thumb_url} alt={item.title} />
          <div className="work-card__badge-row">
            <Badge tone="default">小说</Badge>
            {r18 ? <Badge tone="r18">R-18</Badge> : null}
            {item.ai_type === 2 ? <Badge tone="ai">AI</Badge> : null}
          </div>
          <span className="work-card__index work-card__rank">#{item.rank}</span>
        </div>
        <div className="work-card__info">
          <h3 className="work-card__title" title={item.title}>
            {item.title}
          </h3>
          <div className="work-card__author" title={item.author_name}>
            {item.author_name}
          </div>
          <div className="work-card__meta">
            <span>{item.date_local}</span>
            <span>{formatCount(item.bookmark_count)} 收藏</span>
          </div>
        </div>
      </button>
      <div className="work-card__action">
        <button
          type="button"
          className="work-card__download"
          onClick={onOpenExternal}
          title="在 Pixiv 阅读"
          aria-label="在 Pixiv 阅读"
        >
          <ExternalLink size={16} />
        </button>
      </div>
    </article>
  );
}

export function RankingPage() {
  const {
    auth,
    settings,
    jobs,
    requestDownload,
    openFolder,
    openUrl,
    openLogin,
  } = useApp();
  const { toast } = useToast();
  const loggedIn = Boolean(auth?.logged_in);
  const [period, setPeriod] = useRouteState<Period>("period", "day");
  const [searchParams] = useSearchParams();
  const queryContent = searchParams.get("content");
  const [content, setContent] = useRouteState<Content>("content", () =>
    CONTENT_OPTIONS.some((option) => option.value === queryContent)
      ? (queryContent as Content)
      : "all",
  );
  const [special, setSpecial] = useRouteState<Special>("special", "general");
  const [r18, setR18] = useRouteState("r18", false);
  const [date, setDate] = useRouteState("date", "");
  const [page, setPage] = useRouteState("page", 1);
  const [data, setData] = useState<RankingResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (queryContent && CONTENT_OPTIONS.some((option) => option.value === queryContent)) {
      setContent(queryContent as Content);
      setPage(1);
    }
  }, [queryContent]);
  const [onlyMissing, setOnlyMissing] = useRouteState("onlyMissing", false);
  const [onlyFollowed, setOnlyFollowed] = useRouteState("onlyFollowed", false);
  const [followedIds, setFollowedIds] = useState<Set<number> | null>(null);
  const [followingLoading, setFollowingLoading] = useState(false);
  const [followingError, setFollowingError] = useState<string | null>(null);
  const [selecting, setSelecting] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [batchBusy, setBatchBusy] = useState(false);
  const [detailWork, setDetailWork] = useState<WorkSummary | null>(null);
  const today = todayString();
  const r18Blur = Boolean(settings?.r18_blur);
  const maxPeriod = period === "month" ? "month" : period;
  const periodOptions = useMemo(
    () =>
      PERIOD_OPTIONS.filter((option) => {
        if (r18 && option.value === "month") return false;
        if (content === "ugoira" && option.value === "month") return false;
        return true;
      }),
    [content, r18],
  );

  useEffect(() => {
    if (!loggedIn) {
      setR18(false);
      setOnlyFollowed(false);
    }
  }, [loggedIn]);

  useEffect(() => {
    setFollowedIds(null);
    setFollowingError(null);
    setOnlyFollowed(false);
  }, [auth?.user?.id]);

  useEffect(() => {
    if (r18 && !loggedIn) {
      setData(null);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    getRankings(
      {
        period,
        content,
        special,
        r18,
        page,
        date: date || undefined,
      },
      controller.signal,
    )
      .then((response) => {
        setData(response);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setError(getErrorMessage(err));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [content, date, loggedIn, page, period, r18, special]);

  useEffect(() => {
    setBatchBusy(false);
    if (!selecting) return;
    if (!data) return;
    setSelectedIds(new Set());
  }, [content, date, page, period, r18, selecting, special]);

  const activeJobsByWork = useMemo(() => {
    const map = new Map<number, typeof jobs[number]>();
    for (const job of jobs) {
      if (isActiveStatus(job.status) && !map.has(job.work_id)) {
        map.set(job.work_id, job);
      }
    }
    return map;
  }, [jobs]);

  const followedLoad = useCallback(async () => {
    if (!loggedIn || followingLoading) return;
    setFollowingLoading(true);
    setFollowingError(null);
    try {
      const response: FollowingResponse = await getFollowing(false);
      setFollowedIds(new Set(response.users.map((user) => user.id)));
    } catch (err) {
      setFollowingError(getErrorMessage(err));
      setOnlyFollowed(false);
      toast(getErrorMessage(err), "error");
    } finally {
      setFollowingLoading(false);
    }
  }, [followingLoading, loggedIn, toast]);

  useEffect(() => {
    if (onlyFollowed && loggedIn && followedIds === null && !followingLoading) {
      void followedLoad();
    }
  }, [followedIds, followedLoad, followingLoading, loggedIn, onlyFollowed]);

  const filteredItems = useMemo(() => {
    const source = data?.items ?? [];
    return source.filter((item) => {
      if (onlyMissing && (item.work_kind === "novel" || item.is_downloaded)) return false;
      if (onlyFollowed && (followedIds === null || !followedIds.has(item.author_id))) {
        return false;
      }
      return true;
    });
  }, [data?.items, followedIds, onlyFollowed, onlyMissing]);

  const selectableItems = filteredItems.filter(
    (item) => item.work_kind === "illust" && item.illust_type !== 2,
  );
  const r18Disabled = !loggedIn || special !== "general";
  const showPeriod = special === "general";
  const showSpecial = !r18;
  const showDate = special === "general";

  function resetView() {
    setPage(1);
    setSelectedIds(new Set());
  }

  function handlePeriod(next: Period) {
    setPeriod(next);
    resetView();
  }

  function handleContent(next: Content) {
    setContent(next);
    setSpecial("general");
    if (next === "ugoira" && period === "month") setPeriod("week");
    resetView();
  }

  function handleSpecial(next: Special) {
    setSpecial(next);
    setR18(false);
    if (next !== "general") {
      setDate("");
      if (content !== "all" && content !== "novel") setContent("all");
    }
    resetView();
  }

  function handleR18(next: boolean) {
    if (next && !loggedIn) {
      toast("登录后可以查看 R-18 榜单", "info");
      return;
    }
    setR18(next);
    if (next) {
      setSpecial("general");
      if (period === "month") setPeriod("week");
    }
    resetView();
  }

  function handleDate(next: string) {
    setDate(next);
    resetView();
  }

  function toggleSelecting() {
    if (batchBusy) return;
    setSelectedIds(new Set());
    setSelecting(!selecting);
  }

  function toggleSelection(workId: number) {
    if (batchBusy) return;
    setSelectedIds((current) => {
      const next = new Set(current);
      if (next.has(workId)) next.delete(workId);
      else next.add(workId);
      return next;
    });
  }

  function selectAll() {
    if (batchBusy) return;
    setSelectedIds((current) => new Set([...current, ...selectableItems.map(item => item.id)]));
  }

  async function refresh() {
    if (r18 && !loggedIn) return;
    setRefreshing(true);
    setError(null);
    try {
      const response = await getRankings({
        period,
        content,
        special,
        r18,
        page,
        date: date || undefined,
        refresh: true,
      });
      setData(response);
    } catch (err) {
      setError(getErrorMessage(err));
      toast(getErrorMessage(err), "error");
    } finally {
      setRefreshing(false);
    }
  }

  async function handleDownload(item: RankingItem) {
    try {
      const result = await requestDownload(item.id);
      if (result.already_downloaded && result.library?.folder) {
        await openFolder(result.library.folder);
      }
    } catch {
      // Shared store already showed the error.
    }
  }

  function openItem(item: RankingItem) {
    if (item.work_kind === "novel") {
      void openUrl(`https://www.pixiv.net/novel/show.php?id=${item.id}`).catch(() => undefined);
      return;
    }
    setDetailWork(toWorkSummary(item));
  }

  function clearFilters() {
    setOnlyMissing(false);
    setOnlyFollowed(false);
    setDate("");
    setR18(false);
    setSpecial("general");
    setContent("all");
    setPeriod("day");
    resetView();
  }

  const hasFilters =
    onlyMissing ||
    onlyFollowed ||
    Boolean(date) ||
    r18 ||
    special !== "general" ||
    content !== "all" ||
    period !== "day";

  const r18Badge = r18 ? <Badge tone="r18">R-18</Badge> : null;

  return (
    <div className="page-container ranking-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">热门榜单</h1>
          <p className="page-subtitle">
            按 Pixiv 原生的时间、内容分类和特别榜浏览热门作品。时间只提供日/周/月，可用日期回看历史榜单。
          </p>
        </div>
        <div className="page-head-actions">
          <Button variant="secondary" size="sm" loading={refreshing} onClick={() => void refresh()}>
            <RefreshCw size={14} /> 刷新榜单
          </Button>
          <Button
            variant="ghost"
            iconOnly
            size="sm"
            title="在 Pixiv 打开排行榜"
            aria-label="在 Pixiv 打开排行榜"
            onClick={() => void openUrl("https://www.pixiv.net/ranking.php").catch(() => undefined)}
          >
            <ExternalLink size={15} />
          </Button>
        </div>
      </div>

      <section className="ranking-filter-card">
        <div className="ranking-filter-row">
          <span className="ranking-filter-label">内容</span>
          <Segmented
            value={content}
            options={CONTENT_OPTIONS}
            onChange={(value) => handleContent(value as Content)}
            ariaLabel="榜单内容分类"
          />
        </div>
        {showSpecial ? (
          <div className="ranking-filter-row">
            <span className="ranking-filter-label">特别榜</span>
            <Segmented
              value={special}
              options={SPECIAL_OPTIONS}
              onChange={(value) => handleSpecial(value as Special)}
              ariaLabel="特别榜单"
            />
          </div>
        ) : null}
        {showPeriod ? (
          <div className="ranking-filter-row">
            <span className="ranking-filter-label">时间</span>
            <Segmented
              value={maxPeriod}
              options={periodOptions}
              onChange={(value) => handlePeriod(value as Period)}
              ariaLabel="榜单时间范围"
            />
          </div>
        ) : (
          <div className="ranking-scope-note">
            特别榜使用 Pixiv 原始分类，不叠加时间或内容分类；R-18 榜使用日/周范围。
          </div>
        )}
        <div className="ranking-filter-row ranking-filter-options">
          <div className="ranking-option">
            <Toggle
              checked={r18}
              onChange={handleR18}
              disabled={r18Disabled}
              ariaLabel="查看 R-18 榜单"
            />
            <span>
              R-18 榜 {r18Badge}
            </span>
            {!loggedIn ? (
              <button type="button" className="text-link ranking-login-link" onClick={openLogin}>
                <LogIn size={13} /> 登录 Pixiv
              </button>
            ) : null}
          </div>
          <div className="ranking-option">
            <Toggle
              checked={onlyMissing}
              onChange={(value) => {
                setOnlyMissing(value);
              }}
              ariaLabel="只看未下载"
            />
            <span>只看未下载</span>
          </div>
          <div className="ranking-option">
            <Toggle
              checked={onlyFollowed}
              onChange={(value) => {
                if (value && !loggedIn) {
                  toast("登录后可以按关注作者筛选", "info");
                  return;
                }
                setOnlyFollowed(value);
              }}
              disabled={!loggedIn}
              ariaLabel="只看关注作者"
            />
            <span>只看关注作者</span>
            {followingLoading ? <Spinner /> : null}
          </div>
          {showDate ? (
            <label className="ranking-date">
              <CalendarDays size={14} />
              <span>历史日期</span>
              <input
                type="date"
                value={date}
                max={today}
                onChange={(event) => handleDate(event.target.value)}
                aria-label="查看历史榜单日期"
              />
              {date ? (
                <button
                  type="button"
                  className="input-clear"
                  onClick={() => handleDate("")}
                  aria-label="清除历史日期"
                >
                  ×
                </button>
              ) : null}
            </label>
          ) : null}
          {hasFilters ? (
            <button type="button" className="text-link ranking-clear" onClick={clearFilters}>
              <X size={13} /> 清除筛选
            </button>
          ) : null}
        </div>
        {followingError ? (
          <div className="ranking-inline-error">关注作者列表读取失败：{followingError}</div>
        ) : null}
      </section>

      {error && !data ? (
        <EmptyState
          icon={<CalendarDays size={28} />}
          title="没有读取到排行榜"
          description={error}
          action={
            <Button variant="primary" loading={refreshing} onClick={() => void refresh()}>
              <RefreshCw size={15} /> 重试
            </Button>
          }
        />
      ) : loading && !data ? (
        <div className="ranking-skeleton">
          {Array.from({ length: 8 }).map((_, index) => (
            <div className="work-skeleton" key={index}>
              <div className="work-skeleton-cover" />
              <div className="skeleton-line skeleton-line-md" />
              <div className="skeleton-line skeleton-line-sm" />
            </div>
          ))}
        </div>
      ) : data ? (
        <>
          {loading ? (
            <div className="refreshing-indicator">
              <Spinner /> 正在更新榜单…
            </div>
          ) : null}
          <div className="ranking-summary-row">
            <div className="ranking-summary-meta">
              <span className="ranking-date-label">
                数据日期：{data.date_label || "Pixiv 当前榜单"}
              </span>
              {data.rank_total ? <span>共 {formatCount(data.rank_total)} 位</span> : null}
              <span>第 {data.page} 页</span>
              {r18 ? <Badge tone="r18">R-18</Badge> : null}
            </div>
            <div className="ranking-summary-actions">
              {selecting ? (
                <>
                  <span className="works-summary">
                    已选 {selectedIds.size} 项 · 当前可选 {selectableItems.length} 项
                  </span>
                  <Button variant="ghost" size="sm" disabled={batchBusy} onClick={selectAll}>
                    全选本页
                  </Button>
                  <Button variant="ghost" size="sm" disabled={batchBusy} onClick={toggleSelecting}>
                    取消选择
                  </Button>
                </>
              ) : data.kind === "illustration" && selectableItems.length > 0 ? (
                <Button variant="secondary" size="sm" disabled={batchBusy} onClick={toggleSelecting}>
                  批量选择
                </Button>
              ) : null}
            </div>
          </div>

          {followingLoading ? (
            <div className="refreshing-indicator">
              <Spinner /> 正在读取关注作者…
            </div>
          ) : null}

          {filteredItems.length === 0 ? (
            <EmptyState
              icon={<CalendarDays size={28} />}
              title="没有符合条件的热门作品"
              description="可以尝试切换时间、内容分类，或清除筛选条件。"
              action={
                <Button variant="secondary" onClick={clearFilters}>
                  清除筛选
                </Button>
              }
            />
          ) : (
            <>
              <div className="works-grid ranking-grid">
                {filteredItems.map((item) => {
                  if (item.work_kind === "novel") {
                    return (
                      <NovelRankingCard
                        key={`novel-${item.id}`}
                        item={item}
                        blurR18={r18Blur}
                        onOpenExternal={() => openItem(item)}
                      />
                    );
                  }
                  const activeJob = activeJobsByWork.get(item.id);
                  const isUgoira = item.illust_type === 2;
                  return (
                    <WorkCard
                      key={item.id}
                      work={item}
                      activeJob={activeJob}
                      blurR18={r18Blur}
                      onOpen={() => openItem(item)}
                      onDownload={() => void handleDownload(item)}
                      onOpenFolder={() => {
                        if (item.library_folder) {
                          void openFolder(item.library_folder).catch(() => undefined);
                        }
                      }}
                      rank={item.rank}
                      showIndex={false}
                      showAuthor
                      metrics={`${formatCount(item.bookmark_count)} 收藏 · ${formatCount(item.view_count)} 浏览`}
                      selectable={selecting && !isUgoira}
                      selected={selectedIds.has(item.id)}
                      onToggleSelect={() => toggleSelection(item.id)}
                    />
                  );
                })}
              </div>
              <div className="ranking-pager">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!data.previous_page || loading || batchBusy}
                  onClick={() => {
                    if (data.previous_page) {
                      setPage(data.previous_page);
                      setSelectedIds(new Set());
                    }
                  }}
                >
                  <ChevronLeft size={14} /> 上一页
                </Button>
                <span className="ranking-pager-current">第 {data.page} 页</span>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!data.next_page || loading || batchBusy}
                  onClick={() => {
                    if (data.next_page) {
                      setPage(data.next_page);
                      setSelectedIds(new Set());
                    }
                  }}
                >
                  下一页 <ChevronRight size={14} />
                </Button>
              </div>
            </>
          )}

          {selecting ? (
            <BatchDownloadBar
              key={[content, date, page, period, r18, special].join("-")}
              ids={selectedIds}
              visible={selectableItems}
              busy={batchBusy}
              setBusy={setBatchBusy}
              setSelection={setSelectedIds}
              close={toggleSelecting}
            />
          ) : null}
        </>
      ) : null}

      {detailWork ? (
        <WorkDetailDrawer
          workId={detailWork.id}
          initial={detailWork}
          onClose={() => setDetailWork(null)}
        />
      ) : null}
    </div>
  );
}
