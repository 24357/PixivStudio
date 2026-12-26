import { useRouteState } from "../hooks/useRouteState";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import {
  CheckSquare,
  Compass,
  Tags,
  Download,
  ExternalLink,
  FolderOpen,
  Images,
  RefreshCw,
  Search,
} from "lucide-react";
import { getAuthor } from "../api";
import { WorkCard } from "../components/WorkCard";
import { WorkDetailDrawer } from "../components/WorkDetailDrawer";
import {
  Badge,
  Button,
  EmptyState,
  Segmented,
  SmartImage,
  Spinner,
} from "../components/ui";
import { BatchDownloadBar } from "../components/BatchDownloadBar";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { formatCount, getErrorMessage } from "../lib/format";
import type {
  AuthorResponse,
  R18Filter,
  SortMode,
  WorkSummary,
} from "../types";

function matchesQuery(work: WorkSummary, query: string): boolean {
  if (!query || String(work.id) === query) return true;
  const title = work.title.toLocaleLowerCase();
  if (title.includes(query)) return true;
  return work.tags.some((tag) => tag.toLocaleLowerCase().includes(query));
}

function WorkGridSkeleton() {
  return (
    <div className="works-grid">
      {Array.from({ length: 10 }).map((_, index) => (
        <div className="work-skeleton" key={index}>
          <div className="work-skeleton-cover" />
          <div className="skeleton-line skeleton-line-md" />
          <div className="skeleton-line skeleton-line-sm" />
        </div>
      ))}
    </div>
  );
}

function AuthorPageSkeleton() {
  return (
    <div className="page-container">
      <div className="hero-skeleton">
        <div className="hero-skeleton-avatar" />
        <div className="hero-skeleton-lines">
          <div className="skeleton-line skeleton-line-lg" />
          <div className="skeleton-line skeleton-line-md" />
          <div className="skeleton-line skeleton-line-sm" />
        </div>
      </div>
      <div className="skeleton-line skeleton-line-sm toolbar-skeleton" />
      <WorkGridSkeleton />
    </div>
  );
}

import { DashboardPanel } from "../components/DashboardPanel";

function AuthorsLanding() {
  const { pathname } = useLocation();
  const { auth, openLogin, openCommand, settings } = useApp();
  return (
    <div className="page-container">
      {pathname === "/" && <DashboardPanel />}
      <section className="landing">
        <div className="landing-copy">
          <div className="landing-eyebrow">
            <span className="landing-dot" />
            PIXIV STUDIO
          </div>
          <h1>
            P 站图片下载与整理
            <br />
            <span>快捷浏览画师新作</span>
          </h1>
          <p className="landing-subtitle">
            粘贴作品链接下载原图或动图，输入画师 ID 批量选图。<br />
            逛榜单、看关注动态，用标签和收藏整理下载的图片。
          </p>
          <div className="landing-actions">
            <Button variant="primary" onClick={openCommand}>
              <Search size={16} /> 查找画师或作品 <kbd>Ctrl K</kbd>
            </Button>
            {auth && !auth.logged_in ? (
              <Button variant="secondary" onClick={openLogin}>登录 Pixiv</Button>
            ) : null}
            <Link className="btn btn-ghost" to="/author/30837811">
              <Images size={16} /> 查看示例画师
            </Link>
          </div>
          <div className="landing-storage">
            <FolderOpen size={16} aria-hidden />
            <span>保存到</span>
            <span className="storage-path" title={settings?.library_root}>
              {settings?.library_root || "正在读取下载目录…"}
            </span>
            <Link className="text-link" to="/settings?category=downloads">下载设置</Link>
          </div>
        </div>
        <div className="landing-art" aria-hidden="true">
          <div className="landing-orbit orbit-one" />
          <div className="landing-orbit orbit-two" />
          <div className="landing-art-card card-a">
            <div className="art-thumb"><Download size={50} strokeWidth={1.7} /></div>
            <div className="art-line" />
            <div className="art-line short" />
          </div>
          <div className="landing-art-card card-b">
            <div className="art-thumb warm"><Compass size={50} strokeWidth={1.7} /></div>
            <div className="art-line" />
            <div className="art-line short" />
          </div>
          <div className="landing-art-card card-c">
            <div className="art-thumb cool"><Tags size={50} strokeWidth={1.7} /></div>
            <div className="art-line" />
            <div className="art-line short" />
          </div>
        </div>
      </section>
      <section className="landing-features" aria-label="常用入口">
        <Link className="landing-feature" to="/rankings">
          <div className="landing-feature-icon"><Images size={19} /></div>
          <h3>逛 P 站榜单</h3>
          <p>按日期和类型浏览热门作品，勾选喜欢的原图批量下载。</p>
        </Link>
        <Link className="landing-feature" to="/downloads">
          <div className="landing-feature-icon"><Download size={19} /></div>
          <h3>管理下载任务</h3>
          <p>查看原图和动图的下载进度，暂停、继续或重试失败的任务。</p>
        </Link>
        <Link className="landing-feature" to="/library/images">
          <div className="landing-feature-icon"><FolderOpen size={19} /></div>
          <h3>整理已下载的图片</h3>
          <p>按画师筛选图片，批量收藏、添加标签，把常用筛选保存为智能合集。</p>
        </Link>
      </section>
    </div>
  );
}

export function AuthorsPage() {
  const { authorId } = useParams();
  return <AuthorScreen key={authorId || "home"} />;
}

function AuthorScreen() {
  const params = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const {
    auth,
    settings,
    jobs,
    libraryRevision,
    requestDownload,
    openFolder,
    openUrl,
    openLogin,
  } = useApp();
  const { toast } = useToast();
  const [data, setData] = useState<AuthorResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useRouteState("search", "");
  const [r18Filter, setR18Filter] = useRouteState<R18Filter>("r18Filter", "all");
  const [aiFilter, setAiFilter] = useRouteState("aiFilter", "all");
  const [onlyMissing, setOnlyMissing] = useRouteState("onlyMissing", false);
  const [sort, setSort] = useRouteState<SortMode>("sort", "newest");
  const [openWorkId, setOpenWorkId] = useState<number | null>(null);
  const [selecting, setSelecting] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [batchBusy, setBatchBusy] = useState(false);
  const requestSeq = useRef(0);

  const rawId = params.authorId;
  const validId = Boolean(rawId && /^\d+$/.test(rawId));
  const authorId = validId ? Number(rawId) : null;
  const loggedIn = Boolean(auth?.logged_in);
  const focusedWorkId = useMemo(() => {
    const value = new URLSearchParams(location.search).get("work");
    return value && /^\d+$/.test(value) ? Number(value) : null;
  }, [location.search]);

  useEffect(() => {
    setOpenWorkId(null);
    setSelecting(false);
    setBatchBusy(false);
    setSelectedIds(new Set());
    setData(null);
    setError(null);
  }, [authorId]);

  // Preserve direct links even when a work is missing from the author's cached list.
  useEffect(() => {
    setOpenWorkId(focusedWorkId);
  }, [location.key, focusedWorkId, authorId]);

  useEffect(() => {
    if (!authorId) {
      requestSeq.current += 1;
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    const sequence = ++requestSeq.current;
    setLoading(true);
    setError(null);
    getAuthor(authorId, false, controller.signal)
      .then((response) => {
        if (sequence !== requestSeq.current) return;
        setData(response);
        document.title = `${response.author.name} · Pixiv Studio`;
      })
      .catch((err) => {
        if (controller.signal.aborted || sequence !== requestSeq.current) return;
        setError(getErrorMessage(err));
      })
      .finally(() => {
        if (sequence === requestSeq.current) setLoading(false);
      });
    return () => controller.abort();
  }, [authorId, location.key, loggedIn, libraryRevision]);

  const refreshAuthor = async () => {
    if (!authorId) return;
    const sequence = ++requestSeq.current;
    setRefreshing(true);
    setError(null);
    try {
      const response = await getAuthor(authorId, true);
      if (sequence !== requestSeq.current) return;
      setData(response);
      document.title = `${response.author.name} · Pixiv Studio`;
    } catch (err) {
      if (sequence === requestSeq.current) {
        const message = getErrorMessage(err);
        setError(message);
        toast(message, "error");
      }
    } finally {
      if (sequence === requestSeq.current) setRefreshing(false);
    }
  };

  const activeJobsByWork = useMemo(() => {
    const map = new Map<number, typeof jobs[number]>();
    for (const job of jobs) {
      if (
        (job.status === "queued" || job.status === "running" || job.status === "paused") &&
        !map.has(job.work_id)
      ) {
        map.set(job.work_id, job);
      }
    }
    return map;
  }, [jobs]);

  const filteredWorks = useMemo(() => {
    const source = data?.works ?? [];
    const query = search.trim().toLocaleLowerCase();
    let list = source.filter((work) => {
      if (!matchesQuery(work, query)) return false;
      if (r18Filter === "r18" && work.x_restrict <= 0) return false;
      if (r18Filter === "safe" && work.x_restrict > 0) return false;
      if (aiFilter === "ai" && work.ai_type !== 2) return false;
      if (aiFilter === "exclude" && work.ai_type === 2) return false;
      if (onlyMissing && work.is_downloaded) return false;
      return true;
    });
    list = [...list];
    list.sort((left, right) => {
      if (sort === "oldest") {
        return left.date_utc.localeCompare(right.date_utc) || left.id - right.id;
      }
      if (sort === "pages_desc") return right.page_count - left.page_count || right.id - left.id;
      if (sort === "pages_asc") return left.page_count - right.page_count || right.id - left.id;
      return right.date_utc.localeCompare(left.date_utc) || right.id - left.id;
    });
    return list;
  }, [data?.works, onlyMissing, r18Filter, search, sort, aiFilter]);

  const localCount = useMemo(
    () => (data?.works ?? []).filter((work) => work.is_downloaded).length,
    [data?.works],
  );

  const selectableWorks = useMemo(
    () => filteredWorks.filter((work) => work.illust_type !== 2),
    [filteredWorks],
  );

  async function handleDownload(work: WorkSummary) {
    try {
      const result = await requestDownload(work.id);
      if (result.already_downloaded && result.library?.folder) {
        await openFolder(result.library.folder);
      }
    } catch {
      // The shared store has already shown an error toast.
    }
  }

  function clearFilters() {
    setSearch("");
    setR18Filter("all");
    setOnlyMissing(false);
    setAiFilter("all");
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
    setSelectedIds((current) => new Set([...current, ...selectableWorks.map(item => item.id)]));
  }

  if (!rawId) {
    return <AuthorsLanding />;
  }

  if (!validId) {
    return (
      <div className="page-container">
        <EmptyState
          icon={<Search size={28} />}
          title="无法识别这个作者地址"
          description="请在上方搜索框输入 Pixiv 作者 ID，或作者主页 / 作品页链接。"
          action={
            <Link className="btn btn-primary" to="/">
              返回首页
            </Link>
          }
        />
      </div>
    );
  }

  const drawer = openWorkId ? (
    <WorkDetailDrawer
      key={openWorkId}
      workId={openWorkId}
      initial={data?.works.find((work) => work.id === openWorkId) ?? null}
      onClose={() => {
        setOpenWorkId(null);
        if (focusedWorkId) {
          const query = new URLSearchParams(location.search);
          query.delete("work");
          navigate({ pathname: location.pathname, search: query.toString() }, { replace: true });
        }
      }}
    />
  ) : null;

  if (!data && loading) {
    return <div>{drawer}<AuthorPageSkeleton /></div>;
  }

  if (!data) {
    return (
      <div className="page-container">
        {drawer}
        <EmptyState
          icon={<Search size={28} />}
          title="没有加载到作者作品"
          description={error || "请检查网络连接后重试。"}
          action={
            <Button variant="primary" loading={refreshing} onClick={refreshAuthor}>
              <RefreshCw size={15} /> 重新加载
            </Button>
          }
        />
      </div>
    );
  }

  const author = data.author;
  const hiddenCount = Math.max(
    0,
    (data.discovered_work_count ?? author.works_count) - data.works.length,
  );
  const r18Blur = Boolean(settings?.r18_blur);

  return (
    <div className="page-container author-page">
      {drawer}
      {loading && data ? (
        <div className="refreshing-indicator">
          <Spinner /> 正在刷新作者作品…
        </div>
      ) : null}

      <section className="author-hero">
        <div className="author-hero-body">
          <div className="author-avatar">
            <SmartImage src={author.avatar_url} alt={author.name} eager />
          </div>
          <div className="author-main">
            <div className="author-name-row">
              <h1 className="author-name">{author.name}</h1>
              <Badge tone="accent">作者 ID {author.id}</Badge>
            </div>
            {author.description ? (
              <p className="author-desc" title={author.description}>
                {author.description}
              </p>
            ) : null}
            <div className="author-stats">
              <span className="stat-chip">
                <strong>{formatCount(author.works_count)}</strong> 期作品
              </span>
              <span className="stat-chip">
                <strong>{formatCount(author.total_pages)}</strong> 张图片
              </span>
              <span className="stat-chip">
                <strong>{formatCount(author.r18_count)}</strong> 期 R-18
              </span>
              {localCount > 0 ? (
                <span className="stat-chip stat-chip-success">
                  <strong>{formatCount(localCount)}</strong> 期已下载
                </span>
              ) : null}
            </div>
          </div>
          <div className="author-actions">
            <Button
              variant="secondary"
              size="sm"
              loading={refreshing}
              onClick={refreshAuthor}
            >
              <RefreshCw size={14} /> 刷新
            </Button>
            <Button
              variant="ghost"
              iconOnly
              size="sm"
              title="在 Pixiv 打开作者主页"
              aria-label="在 Pixiv 打开作者主页"
              onClick={() => {
                void openUrl(`https://www.pixiv.net/users/${author.id}`).catch(() => undefined);
              }}
            >
              <ExternalLink size={16} />
            </Button>
          </div>
        </div>
      </section>

      {error && data ? (
        <div className="callout callout-warning author-callout">
          <span>后台刷新失败：{error}</span>
          <Button variant="secondary" size="sm" onClick={refreshAuthor} loading={refreshing}>
            重试
          </Button>
        </div>
      ) : null}

      {data.warning ? (
        <div className="callout callout-warning author-callout">
          <span>{data.warning}</span>
        </div>
      ) : null}

      {data.logged_in ? (
        auth?.user && !(auth.user.is_sensitive_viewable && auth.user.x_restrict >= 2) ? (
          <div className="callout callout-warning author-callout">
            <span>
              当前账号的 R-18 显示未开启，R-18 作品可能不会出现在列表中。请先在 Pixiv 显示设置中开启。
            </span>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                void openUrl("https://www.pixiv.net/settings/viewing").catch(() => undefined);
              }}
            >
              打开设置
            </Button>
          </div>
        ) : null
      ) : (
        <div className="callout callout-info author-callout">
          <div className="callout-content">
            <strong>当前未登录</strong>
            <span>
              只显示公开作品{hiddenCount > 0 ? `，另有 ${formatCount(hiddenCount)} 期需要登录后查看` : ""}。登录后可查看 R-18 内容并下载完整作品。
            </span>
          </div>
          <Button variant="primary" size="sm" onClick={openLogin}>
            登录 Pixiv
          </Button>
        </div>
      )}

      <div className="works-toolbar">
        <div className="toolbar-search">
          <Search size={16} />
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索标题、标签、作品 ID…"
            aria-label="搜索作品标题、标签或作品 ID"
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
        <Segmented
          value={r18Filter}
          onChange={setR18Filter}
          ariaLabel="按 R-18 标记筛选"
          options={[
            { value: "all", label: "全部" },
            { value: "r18", label: "R-18" },
            { value: "safe", label: "非 R-18" },
          ]}
        />
        <select className="select ai-filter" aria-label="按 AI 标记筛选"
          value={aiFilter} onChange={(event) => setAiFilter(event.target.value)}>
          <option value="all">AI 标记不限</option>
          <option value="exclude">排除 AI</option>
          <option value="ai">仅 AI</option>
        </select>
        <label className="check-chip">
          <input
            type="checkbox"
            checked={onlyMissing}
            onChange={(event) => setOnlyMissing(event.target.checked)}
          />
          <span>仅未下载</span>
        </label>
        <div className="toolbar-spacer" />
        <select
          className="select"
          value={sort}
          onChange={(event) => setSort(event.target.value as SortMode)}
          aria-label="排序方式"
        >
          <option value="newest">最新发布</option>
          <option value="oldest">最早发布</option>
          <option value="pages_desc">页数最多</option>
          <option value="pages_asc">页数最少</option>
        </select>
        {selectableWorks.length > 0 ? (
          <Button
            variant={selecting ? "primary" : "secondary"}
            size="sm"
            disabled={batchBusy} onClick={toggleSelecting}
          >
            <CheckSquare size={14} /> {selecting ? "退出选择" : "批量选择"}
          </Button>
        ) : null}
      </div>

      <div className="works-summary">
        <span>
          显示 {formatCount(filteredWorks.length)} / {formatCount(data.works.length)} 期
        </span>
        {search || r18Filter !== "all" || onlyMissing || aiFilter !== "all" ? (
          <button type="button" className="text-link" onClick={clearFilters}>
            清除筛选
          </button>
        ) : null}
        {selecting ? (
          <span className="selection-inline">
            已选 {selectedIds.size} 项
            <button type="button" className="text-link" disabled={batchBusy} onClick={selectAll}>
              全选筛选结果
            </button>
          </span>
        ) : null}
      </div>

      {filteredWorks.length > 0 ? (
        <div className="works-grid">
          {filteredWorks.map((work) => (
            <WorkCard
              key={work.id}
              work={work}
              activeJob={activeJobsByWork.get(work.id)}
              blurR18={r18Blur}
              onOpen={() => setOpenWorkId(work.id)}
              onDownload={() => {
                void handleDownload(work);
              }}
              onOpenFolder={() => {
                if (work.library_folder) {
                  void openFolder(work.library_folder).catch(() => undefined);
                }
              }}
              selectable={selecting && work.illust_type !== 2}
              selected={selectedIds.has(work.id)}
              onToggleSelect={() => toggleSelection(work.id)}
            />
          ))}
        </div>
      ) : (
        <EmptyState
          icon={<Search size={26} />}
          title="没有符合条件的作品"
          description="换一个关键词，或者清除筛选条件再看看。"
          action={
            <Button variant="secondary" onClick={clearFilters}>
              清除筛选
            </Button>
          }
        />
      )}

      {selecting ? (
        <BatchDownloadBar
          key={authorId}
          ids={selectedIds}
          visible={selectableWorks}
          busy={batchBusy}
          setBusy={setBatchBusy}
          setSelection={setSelectedIds}
          close={toggleSelecting}
        />
      ) : null}


    </div>
  );
}
