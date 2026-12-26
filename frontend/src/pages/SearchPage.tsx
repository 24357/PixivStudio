import { useRouteState } from "../hooks/useRouteState";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Clock,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import { searchWorks } from "../api";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { formatCount, getErrorMessage } from "../lib/format";
import type { SearchResponse, WorkSummary } from "../types";
import { WorkCard } from "../components/WorkCard";
import { WorkDetailDrawer } from "../components/WorkDetailDrawer";
import {
  Button,
  EmptyState,
  Segmented,
  Spinner,
} from "../components/ui";

const HISTORY_KEY = "pixiv-studio-search-history";
const SEARCH_SCOPES = [
  { value: "s_tag", label: "标签" },
  { value: "s_tc", label: "标题/简介" },
];
const SEARCH_MODES = [
  { value: "safe", label: "全年龄" },
  { value: "all", label: "包含 R18" },
  { value: "r18", label: "仅 R18" },
];
const ORDER_OPTIONS = [
  { value: "date_d", label: "最新发布" },
  { value: "popular_d", label: "热门" },
  { value: "popular_male_d", label: "男性向热门" },
  { value: "popular_female_d", label: "女性向热门" },
  { value: "date", label: "最早发布" },
];

function loadHistory(): string[] {
  try {
    const raw = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
    return Array.isArray(raw) ? raw.filter((item) => typeof item === "string").slice(0, 8) : [];
  } catch {
    return [];
  }
}

function isActiveStatus(status: string): boolean {
  return status === "queued" || status === "running" || status === "paused";
}

export function SearchPage() {
  const { auth, settings, jobs, requestDownload, openFolder } = useApp();
  const { toast } = useToast();
  const loggedIn = Boolean(auth?.logged_in);
  const [input, setInput] = useRouteState("input", "");
  const [query, setQuery] = useRouteState("query", "");
  const [scope, setScope] = useRouteState("scope", "s_tag");
  const [mode, setMode] = useRouteState("mode", "safe");
  const [order, setOrder] = useRouteState("order", "date_d");
  const [page, setPage] = useRouteState("page", 1);
  const [data, setData] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [history, setHistory] = useState<string[]>(loadHistory);
  const [detailWork, setDetailWork] = useState<WorkSummary | null>(null);
  const r18Blur = Boolean(settings?.r18_blur);
  const modeOptions = useMemo(
    () => (loggedIn ? SEARCH_MODES : SEARCH_MODES.filter((item) => item.value !== "r18")),
    [loggedIn],
  );

  useEffect(() => {
    if (!loggedIn && mode === "r18") {
      setMode("safe");
    }
  }, [loggedIn, mode]);

  useEffect(() => {
    if (!query) {
      setData(null);
      setLoading(false);
      setError(null);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    searchWorks(
      { q: query, page, order, mode, search_mode: scope },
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
  }, [mode, order, page, query, scope]);

  function remember(value: string) {
    const next = [value, ...history.filter((item) => item !== value)].slice(0, 8);
    setHistory(next);
    try {
      localStorage.setItem(HISTORY_KEY, JSON.stringify(next));
    } catch {
      // Search history is optional.
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const value = input.trim();
    if (!value) {
      toast("请输入搜索关键词", "info");
      return;
    }
    setQuery(value);
    setPage(1);
    remember(value);
  }

  function applyHistory(value: string) {
    setInput(value);
    setQuery(value);
    setPage(1);
    setScope("s_tag");
  }

  async function refresh() {
    if (!query) return;
    setLoading(true);
    setError(null);
    try {
      const response = await searchWorks({
        q: query,
        page,
        order,
        mode,
        search_mode: scope,
      });
      setData(response);
    } catch (err) {
      setError(getErrorMessage(err));
      toast(getErrorMessage(err), "error");
    } finally {
      setLoading(false);
    }
  }

  async function handleDownload(work: WorkSummary) {
    try {
      const result = await requestDownload(work.id);
      if (result.already_downloaded && result.library?.folder) {
        await openFolder(result.library.folder);
      }
    } catch {
      // Shared store already showed the error.
    }
  }

  const activeJobsByWork = useMemo(() => {
    const map = new Map<number, typeof jobs[number]>();
    for (const job of jobs) {
      if (isActiveStatus(job.status) && !map.has(job.work_id)) {
        map.set(job.work_id, job);
      }
    }
    return map;
  }, [jobs]);

  return (
    <div className="page-container search-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">搜索</h1>
          <p className="page-subtitle">
            按标签或标题搜索 Pixiv 作品；可以按热度、发布时间和 R-18 范围筛选，并直接下载搜索结果。
          </p>
        </div>
        <div className="page-head-actions">
          <Button
            variant="secondary"
            size="sm"
            loading={loading}
            disabled={!query}
            onClick={() => void refresh()}
          >
            <RefreshCw size={14} /> 刷新
          </Button>
        </div>
      </div>

      <section className="search-panel">
        <form className="search-form" onSubmit={submit}>
          <div className="toolbar-search search-main-input">
            <Search size={17} />
            <input
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="输入标签或标题关键词，例如：卡芙卡"
              aria-label="搜索 Pixiv 作品"
              spellCheck={false}
            />
            {input ? (
              <button
                type="button"
                className="input-clear"
                onClick={() => setInput("")}
                aria-label="清除关键词"
              >
                ×
              </button>
            ) : null}
          </div>
          <Button type="submit" variant="primary" loading={loading}>
            <Search size={15} /> 搜索
          </Button>
        </form>
        <div className="search-controls">
          <div className="search-control-row">
            <span>搜索范围</span>
            <Segmented
              value={scope}
              options={SEARCH_SCOPES}
              onChange={(value) => {
                setScope(value);
                setPage(1);
              }}
              ariaLabel="搜索范围"
            />
          </div>
          <div className="search-control-row">
            <span>R18 模式</span>
            <Segmented
              value={mode}
              options={modeOptions}
              onChange={(value) => {
                setMode(value);
                setPage(1);
              }}
              ariaLabel="搜索 R18 范围"
            />
          </div>
          <div className="search-control-row">
            <span>排序</span>
            <select
              className="input search-order"
              value={order}
              onChange={(event) => {
                setOrder(event.target.value);
                setPage(1);
              }}
              aria-label="搜索结果排序"
            >
              {ORDER_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {!query ? (
        <section className="search-intro">
          <EmptyState
            icon={<Search size={28} />}
            title="搜索 Pixiv 作品"
            description="输入标签或标题关键词开始搜索。搜索结果会打开现有详情抽屉，并可以直接加入下载队列。"
          />
          {history.length > 0 ? (
            <div className="search-history">
              <div className="search-history-label">
                <Clock size={14} /> 最近搜索
              </div>
              <div className="search-history-list">
                {history.map((value) => (
                  <button
                    key={value}
                    type="button"
                    className="search-history-chip"
                    onClick={() => applyHistory(value)}
                  >
                    {value}
                  </button>
                ))}
                <button
                  type="button"
                  className="text-link"
                  onClick={() => {
                    setHistory([]);
                    try {
                      localStorage.removeItem(HISTORY_KEY);
                    } catch {
                      // Optional storage.
                    }
                  }}
                >
                  <X size={13} /> 清空
                </button>
              </div>
            </div>
          ) : null}
        </section>
      ) : loading && !data ? (
        <div className="library-loading">
          <Spinner /> 正在搜索「{query}」…
        </div>
      ) : error && !data ? (
        <EmptyState
          icon={<Search size={26} />}
          title="搜索失败"
          description={error}
          action={
            <Button variant="primary" loading={loading} onClick={() => void refresh()}>
              <RefreshCw size={15} /> 重试
            </Button>
          }
        />
      ) : data ? (
        <>
          {loading ? (
            <div className="refreshing-indicator">
              <Spinner /> 正在搜索…
            </div>
          ) : null}
          <div className="search-result-head">
            <div>
              <span className="works-summary">
                「{data.query}」共 {formatCount(data.total)} 条结果
              </span>
              {data.page > 1 ? <span className="search-page-number">第 {data.page} 页</span> : null}
            </div>
            <div className="search-pager">
              <Button
                variant="secondary"
                size="sm"
                disabled={data.page <= 1 || loading}
                onClick={() => setPage((value) => Math.max(1, value - 1))}
              >
                <ChevronLeft size={14} /> 上一页
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={data.page >= data.last_page || loading}
                onClick={() => setPage((value) => value + 1)}
              >
                下一页 <ChevronRight size={14} />
              </Button>
            </div>
          </div>

          {data.related_tags.length > 0 ? (
            <div className="search-related-tags">
              <span>相关标签：</span>
              {data.related_tags.slice(0, 18).map((tag) => (
                <button
                  key={tag}
                  type="button"
                  className="search-tag-chip"
                  onClick={() => applyHistory(tag)}
                >
                  {tag}
                </button>
              ))}
            </div>
          ) : null}

          {data.items.length === 0 ? (
            <EmptyState
              icon={<Search size={28} />}
              title="没有找到相关作品"
              description="尝试更换关键词或搜索范围。"
            />
          ) : (
            <>
              <div className="works-grid search-grid">
                {data.items.map((work) => (
                  <WorkCard
                    key={work.id}
                    work={work}
                    activeJob={activeJobsByWork.get(work.id)}
                    blurR18={r18Blur}
                    onOpen={() => setDetailWork(work)}
                    onDownload={() => void handleDownload(work)}
                    onOpenFolder={() => {
                      if (work.library_folder) {
                        void openFolder(work.library_folder).catch(() => undefined);
                      }
                    }}
                    showAuthor
                    showIndex={false}
                  />
                ))}
              </div>
              <div className="ranking-pager">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={data.page <= 1 || loading}
                  onClick={() => setPage((value) => Math.max(1, value - 1))}
                >
                  <ChevronLeft size={14} /> 上一页
                </Button>
                <span className="ranking-pager-current">
                  第 {data.page} / {data.last_page} 页
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={data.page >= data.last_page || loading}
                  onClick={() => setPage((value) => value + 1)}
                >
                  下一页 <ChevronRight size={14} />
                </Button>
              </div>
            </>
          )}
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
