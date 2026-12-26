import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  CircleAlert,
  ExternalLink,
  Film,
  FolderOpen,
  Pause,
  Play,
  RefreshCw,
} from "lucide-react";
import { getUgoiraLibrary } from "../api";
import { useApp } from "../context/AppContext";
import { classNames, formatBytes, formatDateTime, getErrorMessage } from "../lib/format";
import type { Job, UgoiraLibraryItem } from "../types";
import {
  Badge,
  Button,
  EmptyState,
  ProgressBar,
  SmartImage,
  Spinner,
} from "../components/ui";

function statusLabel(job: Job): string {
  if (job.status === "queued") return "排队中";
  if (job.status === "running") return "处理中";
  if (job.status === "paused") return "已暂停";
  if (job.status === "completed") return "已完成";
  if (job.status === "cancelled") return "已取消";
  return "失败";
}

function statusTone(job: Job): "default" | "accent" | "success" | "danger" | "warning" {
  if (job.status === "running") return "accent";
  if (job.status === "paused") return "warning";
  if (job.status === "completed") return "success";
  if (job.status === "failed") return "danger";
  return "default";
}

function isActive(job: Job): boolean {
  return job.status === "queued" || job.status === "running" || job.status === "paused";
}

function percentOf(job: Job): number {
  if (!job.total_pages) return 0;
  return Math.min(100, Math.round((job.done_pages / job.total_pages) * 100));
}

function durationText(milliseconds: number): string {
  if (!milliseconds) return "时长未知";
  if (milliseconds >= 1000) return `${(milliseconds / 1000).toFixed(2)} 秒`;
  return `${milliseconds} 毫秒`;
}

export function UgoiraPage() {
  const {
    jobs,
    settings,
    queuePaused,
    libraryRevision,
    refreshJobs,
    retryDownload,
    pauseJob,
    resumeJob,
    cancelJob,
    openFolder,
    openUrl,
  } = useApp();
  const [items, setItems] = useState<UgoiraLibraryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [busyJob, setBusyJob] = useState<string | null>(null);

  const loadLibrary = useCallback(async () => {
    setLoading(true);
    try {
      const result = await getUgoiraLibrary();
      setItems(result.items);
      setLoadError("");
    } catch (error) {
      setLoadError(getErrorMessage(error));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadLibrary();
  }, [libraryRevision, loadLibrary]);

  const activeJobs = useMemo(
    () =>
      jobs
        .filter((job) => job.kind === "ugoira" && isActive(job))
        .sort((left, right) => {
          if (left.status === "running" && right.status !== "running") return -1;
          if (right.status === "running" && left.status !== "running") return 1;
          if (left.status === "paused" && right.status === "queued") return -1;
          if (right.status === "paused" && left.status === "queued") return 1;
          if (left.status === "queued" && right.status === "queued") {
            const order = (left.queue_order || 0) - (right.queue_order || 0);
            if (order !== 0) return order;
          }
          return left.created_at.localeCompare(right.created_at);
        }),
    [jobs],
  );

  const problemJobs = useMemo(
    () =>
      jobs
        .filter(
          (job) =>
            job.kind === "ugoira" &&
            (job.status === "failed" || job.status === "cancelled"),
        )
        .sort((left, right) =>
          (right.finished_at || right.created_at).localeCompare(
            left.finished_at || left.created_at,
          ),
        ),
    [jobs],
  );

  async function jobAction(jobId: string, action: () => Promise<unknown>) {
    if (busyJob) return;
    setBusyJob(jobId);
    try {
      await action();
    } catch {
      // Shared store already showed the error.
    } finally {
      setBusyJob(null);
    }
  }

  function renderJob(job: Job) {
    const active = isActive(job);
    const percent = percentOf(job);
    return (
      <article className="job-card" key={job.id}>
        <div className="job-topline">
          <div className="job-title-wrap">
            <h3 className="job-title">{job.title}</h3>
            <div className="job-subline">
              <span>{formatDateTime(job.created_at)}</span>
              <span>
                {job.total_pages > 0 ? `${job.total_pages} 帧` : "等待读取动图信息"}
              </span>
              {job.total_bytes > 0 ? <span>{formatBytes(job.total_bytes)}</span> : null}
            </div>
          </div>
          <Badge tone={statusTone(job)}>
            {job.status === "running" ? <Spinner className="badge-spinner" /> : null}
            {statusLabel(job)}
          </Badge>
        </div>

        {active ? (
          <div className="job-progress">
            <div className="job-progress-head">
              <span>
                {job.status === "queued"
                  ? "等待前一个任务完成"
                  : job.status === "paused"
                    ? "任务已暂停"
                    : job.total_pages > 0
                      ? `第 ${job.done_pages} / ${job.total_pages} 帧`
                      : "正在读取动图信息"}
              </span>
              <span>
                {job.status === "queued"
                  ? "排队中"
                  : job.status === "paused"
                    ? "已暂停"
                    : `${percent}%`}
              </span>
            </div>
            <ProgressBar value={job.status === "queued" ? 0 : percent} />
          </div>
        ) : null}

        {job.error ? (
          <div className="job-error">
            <CircleAlert size={15} />
            <span>{job.error}</span>
          </div>
        ) : null}

        {job.folder ? (
          <div className="job-folder" title={job.folder}>
            <FolderOpen size={14} />
            <span>{job.folder}</span>
          </div>
        ) : null}

        <div className="job-actions">
          <button
            type="button"
            className="text-link"
            onClick={() => {
              void openUrl(job.work_url).catch(() => undefined);
            }}
          >
            在 Pixiv 打开作品
          </button>
          <div className="job-action-buttons">
            {job.status === "running" ? (
              <Button
                variant="secondary"
                size="sm"
                loading={busyJob === job.id}
                onClick={() => void jobAction(job.id, () => pauseJob(job.id))}
              >
                <Pause size={14} /> 暂停
              </Button>
            ) : null}
            {job.status === "paused" ? (
              <Button
                variant="secondary"
                size="sm"
                loading={busyJob === job.id}
                onClick={() => void jobAction(job.id, () => resumeJob(job.id))}
              >
                <Play size={14} /> 继续
              </Button>
            ) : null}
            {active ? (
              <Button
                variant="ghost"
                size="sm"
                loading={busyJob === job.id}
                onClick={() => void jobAction(job.id, () => cancelJob(job.id))}
              >
                取消
              </Button>
            ) : null}
            {job.folder_exists ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  void openFolder(job.folder).catch(() => undefined);
                }}
              >
                <FolderOpen size={14} /> 打开文件夹
              </Button>
            ) : null}
            {job.status === "failed" || job.status === "cancelled" ? (
              <Button
                variant="primary"
                size="sm"
                loading={busyJob === job.id}
                onClick={() => void jobAction(job.id, () => retryDownload(job.id))}
              >
                <RefreshCw size={14} /> 重试
              </Button>
            ) : null}
          </div>
        </div>
      </article>
    );
  }

  const hasQueue = activeJobs.length > 0 || problemJobs.length > 0;

  return (
    <div className="page-container">
      <div className="page-head">
        <div>
          <h1 className="page-title">动图</h1>
          <p className="page-subtitle">
            动图（ugoira）使用独立的下载与展示区域；从热门榜单或搜索点击动图卡片的下载按钮，任务会出现在这里。
          </p>
        </div>
        <div className="page-head-actions">
          <Link className="btn btn-primary btn-sm" to="/rankings?content=ugoira">
            <Film size={14} /> 找动图
          </Link>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              void refreshJobs();
              void loadLibrary();
            }}
          >
            <RefreshCw size={14} /> 刷新
          </Button>
        </div>
      </div>

      <section className="ugoira-section">
        <div className="section-heading">
          <div>
            <h2>动图下载队列</h2>
            <p>下载会保留原始帧压缩包，并生成可播放的动画 WebP。动图与静态作品共用后台串行队列。</p>
          </div>
          {activeJobs.length > 0 ? (
            <span className="section-heading-count">{activeJobs.length} 个进行中</span>
          ) : null}
        </div>
        {queuePaused && activeJobs.length > 0 ? (
          <div className="queue-paused-note">
            <CircleAlert size={15} /> 下载队列当前已暂停，可在「下载队列」页继续全部任务。
          </div>
        ) : null}
        {hasQueue ? (
          <div className="job-list">
            {activeJobs.map(renderJob)}
            {problemJobs.length > 0 ? (
              <div className="ugoira-problem-label">需要处理的动图任务</div>
            ) : null}
            {problemJobs.map(renderJob)}
          </div>
        ) : (
          <div className="ugoira-queue-empty">
            <Film size={20} />
            <span>暂无动图下载任务。</span>
            <Link className="text-link" to="/rankings?content=ugoira">
              去热门榜单找动图
            </Link>
          </div>
        )}
      </section>

      <section className="ugoira-section">
        <div className="section-heading">
          <div>
            <h2>已下载动图</h2>
            <p>已保存的动图会在这里直接播放。</p>
          </div>
          {items.length > 0 ? (
            <span className="section-heading-count">{items.length} 个</span>
          ) : null}
        </div>
        {loadError && items.length === 0 ? (
          <div className="inline-error">
            <CircleAlert size={15} /> {loadError}
            <button type="button" className="text-link" onClick={() => void loadLibrary()}>
              重试
            </button>
          </div>
        ) : null}
        {loading && items.length === 0 ? (
          <div className="loading-row">
            <Spinner /> 正在读取已下载动图…
          </div>
        ) : null}
        {!loading && !loadError && items.length === 0 ? (
          <EmptyState
            icon={<Film size={30} />}
            title="还没有已下载的动图"
            description="在热门榜单或搜索中打开动图作品并下载，完成后会显示在这里。"
            action={
              <Link className="btn btn-primary" to="/rankings?content=ugoira">
                <Film size={16} /> 去热门榜单找动图
              </Link>
            }
          />
        ) : null}
        {items.length > 0 ? (
          <div className="ugoira-grid">
            {items.map((item) => {
              const blurred = Boolean(settings?.r18_blur && item.x_restrict > 0);
              const imageSrc = item.animation_url || item.thumb_url;
              return (
                <article className="ugoira-card" key={item.work_id}>
                  <div
                    className={classNames(
                      "ugoira-card__media",
                      blurred && "is-blurred",
                    )}
                  >
                    <SmartImage src={imageSrc} alt={item.title} />
                    <div className="ugoira-card__badges">
                      <Badge tone="accent">动图</Badge>
                      {item.x_restrict > 0 ? <Badge tone="r18">R-18</Badge> : null}
                    </div>
                  </div>
                  <div className="ugoira-card__body">
                    <h3 className="ugoira-card__title" title={item.title}>
                      {item.title || "（无标题）"}
                    </h3>
                    <div className="ugoira-card__meta">
                      <span>{item.author_name || "未知作者"}</span>
                      <span>{item.frame_count} 帧</span>
                      <span>{durationText(item.duration_ms)}</span>
                    </div>
                    <div className="ugoira-card__meta">
                      <span>
                        {item.width} × {item.height}
                      </span>
                      <span>{formatBytes(item.bytes)}</span>
                      <span>{formatDateTime(item.completed_at)}</span>
                    </div>
                    <div className="ugoira-card__actions">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          void openFolder(item.folder).catch(() => undefined);
                        }}
                      >
                        <FolderOpen size={14} /> 打开文件夹
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          void openUrl(item.work_url).catch(() => undefined);
                        }}
                      >
                        <ExternalLink size={14} /> Pixiv
                      </Button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        ) : null}
      </section>
    </div>
  );
}
