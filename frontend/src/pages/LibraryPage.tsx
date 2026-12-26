import { useRouteState } from "../hooks/useRouteState";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ExternalLink,
  FolderOpen,
  HardDrive,
  Images,
  RefreshCw,
  Search,
} from "lucide-react";
import { getLibrary } from "../api";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import {
  formatBytes,
  formatCount,
  formatDateTime,
  getErrorMessage,
} from "../lib/format";
import type { LibraryResponse, R18Filter } from "../types";
import {
  Badge,
  Button,
  EmptyState,
  Segmented,
  SmartImage,
  Spinner,
} from "../components/ui";

type LibrarySort = "newest" | "oldest" | "pages_desc" | "bytes_desc" | "title";

export function LibraryPage() {
  const { settings, libraryRevision, openFolder, openUrl } = useApp();
  const { toast } = useToast();
  const [data, setData] = useState<LibraryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useRouteState("search", "");
  const [r18Filter, setR18Filter] = useRouteState<R18Filter>("r18Filter", "all");
  const [sortBy, setSortBy] = useRouteState<LibrarySort>("sortBy", "newest");

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    getLibrary(controller.signal)
      .then((response) => {
        setData(response);
        setLoading(false);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setError(getErrorMessage(err));
        setLoading(false);
      });
    return () => controller.abort();
  }, [libraryRevision]);

  async function refresh() {
    setRefreshing(true);
    try {
      const response = await getLibrary();
      setData(response);
      setError(null);
    } catch (err) {
      toast(getErrorMessage(err), "error");
    } finally {
      setRefreshing(false);
    }
  }

  const filtered = useMemo(() => {
    let items = data?.items ?? [];
    const query = search.trim().toLocaleLowerCase();
    if (query) {
      items = items.filter(
        (item) =>
          item.title.toLocaleLowerCase().includes(query) ||
          item.author_name.toLocaleLowerCase().includes(query),
      );
    }
    if (r18Filter !== "all") {
      items = items.filter((item) =>
        r18Filter === "r18" ? item.x_restrict > 0 : item.x_restrict === 0,
      );
    }
    return [...items].sort((left, right) => {
      if (sortBy === "oldest") return left.completed_at.localeCompare(right.completed_at);
      if (sortBy === "pages_desc") return right.page_count - left.page_count;
      if (sortBy === "bytes_desc") return right.bytes - left.bytes;
      if (sortBy === "title") return left.title.localeCompare(right.title, "zh-Hans-CN");
      return right.completed_at.localeCompare(left.completed_at);
    });
  }, [data?.items, r18Filter, search, sortBy]);

  function clearLibraryFilters() {
    setSearch("");
    setR18Filter("all");
  }

  const summary = data?.summary ?? { items: 0, pages: 0, bytes: 0 };
  const r18Blur = Boolean(settings?.r18_blur);

  return (
    <div className="page-container">
      <div className="page-head">
        <div>
          <h1 className="page-title">本地作品</h1>
          <p className="page-subtitle">
            这里记录的是通过 Pixiv Studio 下载并校验完成的作品。
          </p>
        </div>
        <div className="page-head-actions">
          <Button variant="secondary" size="sm" loading={refreshing} onClick={refresh}>
            <RefreshCw size={14} /> 刷新
          </Button>
        </div>
      </div>

      {!data && loading ? (
        <div className="library-loading">
          <Spinner /> 正在读取本地作品…
        </div>
      ) : !data && error ? (
        <EmptyState
          icon={<HardDrive size={26} />}
          title="无法读取本地作品"
          description={error}
          action={
            <Button variant="primary" onClick={() => void refresh()}>
              <RefreshCw size={15} /> 重新加载
            </Button>
          }
        />
      ) : (
        <>
          <div className="stat-cards">
            <div className="stat-card">
              <div className="stat-card-icon">
                <Images size={19} />
              </div>
              <div>
                <span>作品</span>
                <strong>{formatCount(summary.items)} 期</strong>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-card-icon">
                <HardDrive size={19} />
              </div>
              <div>
                <span>图片</span>
                <strong>{formatCount(summary.pages)} 张</strong>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-card-icon">
                <FolderOpen size={19} />
              </div>
              <div>
                <span>占用</span>
                <strong>{formatBytes(summary.bytes)}</strong>
              </div>
            </div>
          </div>

          {data && data.items.length === 0 ? (
            <EmptyState
              icon={<FolderOpen size={28} />}
              title="还没有本地作品"
              description="在作者作品页面点击下载按钮，下载完成的每一期作品都会出现在这里。"
              action={
                <Link className="btn btn-primary" to="/">
                  去作者浏览
                </Link>
              }
            />
          ) : (
            <>
              <div className="library-toolbar">
                <div className="toolbar-search">
                  <Search size={16} />
                  <input
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="搜索标题或作者…"
                    aria-label="搜索本地作品"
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
                <span className="works-summary">
                  显示 {formatCount(filtered.length)} / {formatCount(data?.items.length ?? 0)} 期
                </span>
              </div>

              <div className="library-filter-row">
                <div className="library-filter-group">
                  <span>内容</span>
                  <Segmented
                    value={r18Filter}
                    onChange={setR18Filter}
                    ariaLabel="按 R-18 标记筛选本地作品"
                    options={[
                      { value: "all", label: "全部" },
                      { value: "r18", label: "R-18" },
                      { value: "safe", label: "非 R-18" },
                    ]}
                  />
                </div>
                <div className="library-filter-group">
                  <span>排序</span>
                  <select
                    className="select"
                    value={sortBy}
                    onChange={(event) => setSortBy(event.target.value as LibrarySort)}
                    aria-label="本地作品排序"
                  >
                    <option value="newest">最新完成</option>
                    <option value="oldest">最早完成</option>
                    <option value="pages_desc">页数最多</option>
                    <option value="bytes_desc">占用空间最大</option>
                    <option value="title">标题</option>
                  </select>
                </div>
                {search || r18Filter !== "all" ? (
                  <button type="button" className="text-link" onClick={clearLibraryFilters}>
                    清除筛选
                  </button>
                ) : null}
              </div>

              {filtered.length === 0 ? (
                <EmptyState
                  icon={<Search size={26} />}
                  title="没有匹配的本地作品"
                  description="换一个关键词，或者清除筛选条件试试。"
                  action={
                    <Button variant="secondary" onClick={clearLibraryFilters}>
                      清除筛选
                    </Button>
                  }
                />
              ) : (
                <div className="library-list">
                  {filtered.map((item) => (
                    <article className="library-item" key={item.work_id}>
                      <div
                        className={`library-thumb${
                          r18Blur && item.x_restrict > 0 ? " is-blurred" : ""
                        }`}
                      >
                        <SmartImage src={item.thumb_url} alt={item.title} />
                      </div>
                      <div className="library-main">
                        <div className="library-title-row">
                          <h3>{item.title}</h3>
                          {item.x_restrict > 0 ? <Badge tone="r18">R-18</Badge> : null}
                        </div>
                        <div className="library-meta">
                          <span>{item.author_name}</span>
                          <span>{item.date_local}</span>
                          <span>{item.page_count} 张</span>
                          <span>{formatBytes(item.bytes)}</span>
                        </div>
                        <div className="library-folder" title={item.folder}>
                          {item.folder}
                        </div>
                        <div className="library-subline">
                          完成于 {formatDateTime(item.completed_at)}
                          {!item.folder_exists ? (
                            <span className="inline-warning">文件夹不存在或已移动</span>
                          ) : null}
                        </div>
                      </div>
                      <div className="library-actions">
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={!item.folder_exists}
                          onClick={() => {
                            void openFolder(item.folder).catch(() => undefined);
                          }}
                        >
                          <FolderOpen size={14} /> 打开文件夹
                        </Button>
                        <Button
                          variant="ghost"
                          iconOnly
                          size="sm"
                          title="在 Pixiv 打开"
                          aria-label="在 Pixiv 打开"
                          onClick={() => {
                            void openUrl(item.work_url).catch(() => undefined);
                          }}
                        >
                          <ExternalLink size={15} />
                        </Button>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
