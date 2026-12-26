import { useEffect, useMemo, useState } from "react";
import { Bookmark, LogIn, RefreshCw } from "lucide-react";
import { getBookmarks } from "../api";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { formatCount, getErrorMessage } from "../lib/format";
import type { BookmarkResponse, WorkSummary } from "../types";
import { WorkCard } from "../components/WorkCard";
import { WorkDetailDrawer } from "../components/WorkDetailDrawer";
import {
  Button,
  EmptyState,
  Spinner,
  Toggle,
} from "../components/ui";

function isActiveStatus(status: string): boolean {
  return status === "queued" || status === "running" || status === "paused";
}

export function BookmarksPage() {
  const {
    auth,
    settings,
    jobs,
    libraryRevision,
    requestDownload,
    openFolder,
    openLogin,
  } = useApp();
  const { toast } = useToast();
  const loggedIn = Boolean(auth?.logged_in);
  const [data, setData] = useState<BookmarkResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tag, setTag] = useState("");
  const [page, setPage] = useState(1);
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [detailWork, setDetailWork] = useState<WorkSummary | null>(null);
  const r18Blur = Boolean(settings?.r18_blur);

  async function load(currentTag: string, currentPage: number, isRefresh = false) {
    if (!loggedIn) return;
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const response = await getBookmarks(currentTag, currentPage);
      setData(response);
    } catch (err) {
      const message = getErrorMessage(err);
      setError(message);
      if (isRefresh) toast(message, "error");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }

  useEffect(() => {
    if (!loggedIn) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }
    void load(tag, page);
  }, [libraryRevision, loggedIn, page, tag]);

  const activeJobsByWork = useMemo(() => {
    const map = new Map<number, typeof jobs[number]>();
    for (const job of jobs) {
      if (isActiveStatus(job.status) && !map.has(job.work_id)) {
        map.set(job.work_id, job);
      }
    }
    return map;
  }, [jobs]);

  const items = useMemo(() => {
    const source = data?.items ?? [];
    return onlyMissing ? source.filter((item) => !item.is_downloaded) : source;
  }, [data?.items, onlyMissing]);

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

  return (
    <div className="page-container bookmarks-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">我的收藏</h1>
          <p className="page-subtitle">
            只读同步你在 Pixiv 收藏的插画和漫画；本页不会修改 Pixiv 上的收藏状态。
          </p>
        </div>
        <div className="page-head-actions">
          <Button
            variant="secondary"
            size="sm"
            loading={refreshing}
            disabled={!loggedIn}
            onClick={() => void load(tag, page, true)}
          >
            <RefreshCw size={14} /> 刷新
          </Button>
        </div>
      </div>

      {!loggedIn ? (
        <EmptyState
          icon={<Bookmark size={28} />}
          title="登录后查看我的收藏"
          description="登录后可以只读同步 Pixiv 收藏列表，并直接下载其中的作品。"
          action={
            <Button variant="primary" onClick={openLogin}>
              <LogIn size={15} /> 登录 Pixiv
            </Button>
          }
        />
      ) : loading && !data ? (
        <div className="library-loading">
          <Spinner /> 正在读取收藏…
        </div>
      ) : error && !data ? (
        <EmptyState
          icon={<Bookmark size={26} />}
          title="无法读取收藏"
          description={error}
          action={
            <Button variant="primary" loading={refreshing} onClick={() => void load(tag, page, true)}>
              <RefreshCw size={15} /> 重试
            </Button>
          }
        />
      ) : data ? (
        <>
          {data.tags.length > 0 ? (
            <div className="bookmark-tags">
              <button
                type="button"
                className={`bookmark-tag${tag === "" ? " is-active" : ""}`}
                onClick={() => {
                  setTag("");
                  setPage(1);
                }}
              >
                全部
              </button>
              {data.tags.map((item) => (
                <button
                  key={item.tag}
                  type="button"
                  className={`bookmark-tag${tag === item.tag ? " is-active" : ""}`}
                  onClick={() => {
                    setTag(item.tag);
                    setPage(1);
                  }}
                >
                  {item.tag} <span>{item.count}</span>
                </button>
              ))}
            </div>
          ) : null}

          <div className="bookmark-toolbar">
            <span className="works-summary">
              共 {formatCount(data.total)} 个收藏
              {tag ? ` · 标签：${tag}` : ""}
            </span>
            <div className="feed-filters">
              <Toggle
                checked={onlyMissing}
                onChange={setOnlyMissing}
                ariaLabel="只看未下载的收藏"
              />
              <span>只看未下载</span>
            </div>
          </div>

          {items.length === 0 ? (
            <EmptyState
              icon={<Bookmark size={28} />}
              title={data.items.length === 0 ? "收藏夹是空的" : "没有未下载的收藏"}
              description={
                data.items.length === 0
                  ? "在 Pixiv 收藏喜欢的作品后，它们会出现在这里。"
                  : "当前收藏中的作品都已下载。"
              }
            />
          ) : (
            <>
              <div className="works-grid bookmark-grid">
                {items.map((work) => (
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
                  disabled={page <= 1 || loading}
                  onClick={() => setPage((value) => Math.max(1, value - 1))}
                >
                  上一页
                </Button>
                <span className="ranking-pager-current">第 {data.page} 页</span>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!data.has_next || loading}
                  onClick={() => setPage((value) => value + 1)}
                >
                  下一页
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
