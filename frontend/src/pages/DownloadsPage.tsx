import { PendingDownloads } from "../components/PendingDownloads";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowDown,
  ArrowUp,
  CircleAlert,
  Download,
  FolderOpen,
  Pause,
  Play,
  RefreshCw,
} from "lucide-react";
import { useRouteState } from "../hooks/useRouteState";
import { retryDownload as retryJob } from "../api";
import { useApp } from "../context/AppContext";
import { formatBytes, formatDateTime } from "../lib/format";
import type { Job } from "../types";
import { Badge, Button, EmptyState, ProgressBar, Spinner } from "../components/ui";

const reasons=[
  ["请求限流",/限流|429|过于频繁|too many requests/i,"等待一段时间，并在下载设置中降低并发。"],
  ["登录失效",/登录|401|cookie|unauthorized/i,"请先重新登录，再重试。"],
  ["磁盘或权限",/磁盘|写入|空间不足|只读|winerror (5|112)\b|permission denied|no space/i,"检查可用空间和输出目录写入权限。"],
  ["作品不可用",/403|404|删除|无权|不可见|不存在/i,"请确认作品仍存在且当前账号有权查看。"],
  ["网络异常",/网络|断开|超时|代理|timeout|connection|proxy|dns|5\d\d\b/i,"检查网络和代理，恢复连接后重试。"],
  ["文件校验",/损坏|校验|解压|大小不一致|格式|不是图片/i,"检查下载内容与磁盘，重试未完成页。"],
  ["其他错误",/.*/,"请查看错误详情，排除问题后重试。"],
] as const;
function reason(job:Job){return reasons.find(([,pattern])=>pattern.test(job.error||""))!;}

function statusLabel(job: Job): string {
  if (job.status === "queued") return "排队中";
  if (job.status === "running") return "下载中";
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

export function DownloadsPage() {
  const {
    jobs,
    settings,
    queuePaused,
    refreshJobs,
    retryDownload,
    pauseAllDownloads,
    resumeAllDownloads,
    pauseJob,
    resumeJob,
    cancelJob,
    moveJob,
    openFolder,
    openUrl,
  } = useApp();
  const [busyJob, setBusyJob] = useState<string | null>(null);
  const [queueBusy, setQueueBusy] = useState(false);
  const [kind,setKind]=useRouteState("kind","all");
  const [cause,setCause]=useRouteState("failureReason","all");
  const [status,setStatus]=useRouteState("status","all");
  const [result,setResult]=useState("");
  const filtered = useMemo(()=>jobs.filter(job=>
    (kind==="all" || (job.kind || "illust")===kind) &&
    (status==="all" || status===job.status) &&
    (cause==="all" || (job.status==="failed" && reason(job)[0]===cause))),[jobs,kind,status,cause]);
  const failed = filtered.filter(job=>job.status==="failed");
  async function retryVisible(){
    if (queueBusy || busyJob) return;
    setQueueBusy(true);
    let ok=0;
    try {
      for(const job of failed) {
        try {await retryJob(job.id);ok++;} catch { /* preserve failed job for another attempt */ }
      }
      setResult("重新入队 "+ok+" 项，未成功 "+(failed.length-ok)+" 项");
      await refreshJobs();
    } finally {setQueueBusy(false);}
  }

  const activeJobs = useMemo(
    () =>
      [...filtered]
        .filter(isActive)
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
    [filtered],
  );
  const history = useMemo(
    () =>
      filtered
        .filter(
          (job) =>
            job.status === "completed" ||
            job.status === "failed" ||
            job.status === "cancelled",
        )
        .sort((left, right) =>
          (right.finished_at || right.created_at).localeCompare(
            left.finished_at || left.created_at,
          ),
        ),
    [filtered],
  );

  async function handleRetry(job: Job) {
    setBusyJob(job.id);
    try {
      await retryDownload(job.id);
    } catch {
      // Shared store already showed the error.
    } finally {
      setBusyJob(null);
    }
  }

  const queuedIds = useMemo(
    () =>
      activeJobs
        .filter((job) => job.status === "queued")
        .sort((left, right) => (left.queue_order || 0) - (right.queue_order || 0))
        .map((job) => job.id),
    [activeJobs],
  );

  async function jobAction(jobId: string, action: () => Promise<void>) {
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

  async function toggleQueue() {
    if (queueBusy) return;
    setQueueBusy(true);
    try {
      if (queuePaused) await resumeAllDownloads();
      else await pauseAllDownloads();
    } catch {
      // Shared store already showed the error.
    } finally {
      setQueueBusy(false);
    }
  }

  function renderJob(job: Job) {
    const active = isActive(job);
    const percent = percentOf(job);
    const queueIndex = queuedIds.indexOf(job.id);
    return (
      <article className="job-card" key={job.id}>
        <div className="job-topline">
          <div className="job-title-wrap">
            <h3 className="job-title">{job.title}</h3>
            <div className="job-subline">
              <span>{job.kind==="ugoira"?"动图":"静图"}</span>
              <span>{formatDateTime(job.created_at)}</span>
              <span>{job.total_pages ? `${job.total_pages} ${job.kind==="ugoira"?"帧":"张"}` : "等待读取页数"}</span>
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
                  : job.total_pages ? `已完成 ${job.done_pages} / ${job.total_pages} ${job.kind==="ugoira"?"帧":"页"}` : "正在读取任务信息"}
              </span>
              <span>
                {job.status === "queued"
                  ? "排队中"
                  : job.status === "paused"
                    ? "已暂停"
                    : job.total_pages ? `${percent}%` : "总量未知"}
              </span>
            </div>
            <ProgressBar
              value={job.status === "queued" ? 0 : percent}
              tone={job.status === "paused" ? "accent" : "accent"}
            />
            {job.status==="running" && <div className="job-subline">
              <span>{job.bytes_per_second ? formatBytes(job.bytes_per_second)+"/s · 近 5 秒" : "等待传输或处理中"}</span>
              <span>{job.eta_seconds && job.total_pages ? "预计剩余 "+(job.eta_seconds>=60?Math.ceil(job.eta_seconds/60)+" 分钟":job.eta_seconds+" 秒") : "剩余时间待估算"}</span>
            </div>}
            {job.failed_pages > 0 ? (
              <div className="job-warning">
                <CircleAlert size={14} /> 有 {job.failed_pages} 页失败，任务结束后可重试
              </div>
            ) : null}
          </div>
        ) : null}

        {job.status==="failed" && <p className="job-warning"><strong>{reason(job)[0]}</strong> {reason(job)[2]}</p>}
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
            {job.status === "queued" ? (
              <>
                <Button
                  variant="ghost"
                  iconOnly
                  size="sm"
                  title="上移"
                  aria-label="上移"
                  disabled={queueIndex <= 0 || busyJob === job.id}
                  onClick={() =>
                    void jobAction(job.id, () => moveJob(job.id, "up"))
                  }
                >
                  <ArrowUp size={16} />
                </Button>
                <Button
                  variant="ghost"
                  iconOnly
                  size="sm"
                  title="下移"
                  aria-label="下移"
                  disabled={queueIndex < 0 || queueIndex >= queuedIds.length - 1 || busyJob === job.id}
                  onClick={() =>
                    void jobAction(job.id, () => moveJob(job.id, "down"))
                  }
                >
                  <ArrowDown size={16} />
                </Button>
              </>
            ) : null}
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
            {job.status === "queued" || job.status === "running" || job.status === "paused" ? (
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
                disabled={queueBusy}
                loading={busyJob === job.id}
                onClick={() => {
                  void handleRetry(job);
                }}
              >
                <RefreshCw size={14} /> 重试
              </Button>
            ) : null}
          </div>
        </div>
      </article>
    );
  }

  return (
    <div className="page-container">
      <div className="page-head">
        <div>
          <h1 className="page-title">下载队列</h1>
          <p className="page-subtitle">
            静图和动图共用队列，最多同时运行 {settings?.max_parallel_jobs ?? 1} 个任务。
          </p>
        </div>
        <div className="page-head-actions">
          {activeJobs.length > 0 || queuePaused ? (
            <Button
              variant={queuePaused ? "primary" : "secondary"}
              size="sm"
              loading={queueBusy}
              onClick={() => void toggleQueue()}
            >
              {queuePaused ? <Play size={14} /> : <Pause size={14} />}
              {queuePaused ? "继续全部" : "暂停全部"}
            </Button>
          ) : null}
          <Button variant="secondary" size="sm" onClick={() => void refreshJobs()}>
            <RefreshCw size={14} /> 刷新
          </Button>
          <Link className="btn btn-ghost btn-sm" to="/settings?category=downloads">
            下载设置
          </Link>
          <Link className="btn btn-ghost btn-sm" to="/ugoira">
            动图任务
          </Link>
        </div>
      </div>

      <PendingDownloads/>
      <div className="layout-controls">
        <select className="select" aria-label="任务类型" value={kind} onChange={e=>setKind(e.target.value)}>
          <option value="all">全部类型</option><option value="illust">静图</option><option value="ugoira">动图</option>
        </select>
        <select className="select" aria-label="任务状态" value={status} onChange={e=>{setStatus(e.target.value);setCause("all");setResult("");}}>
          <option value="all">全部状态</option>
          {["running","queued","paused","failed","cancelled","completed"].map(v=>
            <option key={v} value={v}>{statusLabel({status:v} as Job)}</option>)}
        </select>
        <select className="select" aria-label="失败原因" value={cause}
          onChange={e=>{setCause(e.target.value);setStatus(e.target.value==="all"?"all":"failed");setResult("");}}>
          <option value="all">全部原因</option>
          {reasons.map(([name])=><option key={name} value={name}>{name}（{jobs.filter(j=>j.status==="failed"&&(kind==="all"||j.kind===kind)&&reason(j)[0]===name).length}）</option>)}
        </select>
        <span>当前显示 {filtered.length} 项</span>
        {!!failed.length && <Button size="sm" variant="secondary" disabled={queueBusy || !!busyJob}
          onClick={retryVisible}>重试筛选内失败项（{failed.length}）</Button>}
        <span role="status">{result}</span>
      </div>
      {activeJobs.length > 0 || queuePaused ? (
        <div className="queue-banner">
          <span className="queue-pulse" />
          <span>
            {queuePaused
              ? "下载队列已暂停"
              : activeJobs.some((job) => job.status === "running")
              ? `正在处理：${activeJobs.find((job) => job.status === "running")?.title}`
              : activeJobs.some((job) => job.status === "paused")
                ? "有已暂停的任务，等待继续"
                : "队列正在等待执行"}
          </span>
          <span className="queue-banner-count">{activeJobs.length} 个进行中</span>
        </div>
      ) : null}

      {activeJobs.length > 0 ? (
        <section className="job-section">
          <h2 className="section-title">进行中</h2>
          <div className="job-list">{activeJobs.map(renderJob)}</div>
        </section>
      ) : null}

      {history.length > 0 ? (
        <section className="job-section">
          <h2 className="section-title">历史记录</h2>
          <div className="job-list">{history.map(renderJob)}</div>
        </section>
      ) : null}

      {filtered.length === 0 ? (
        <EmptyState
          icon={<Download size={28} />}
          title={jobs.length?"当前筛选没有任务":"还没有下载任务"}
          description="在作者作品中点击下载按钮，任务会出现在这里。下载完成后可以打开文件夹。"
          action={
            <Link className="btn btn-primary" to="/">
              去作者浏览
            </Link>
          }
        />
      ) : null}
    </div>
  );
}
