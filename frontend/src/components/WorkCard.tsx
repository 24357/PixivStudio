import { Ban, Check, Download, FolderOpen } from "lucide-react";
import type { Job, RankingItem, WorkSummary } from "../types";
import { classNames } from "../lib/format";
import { Badge, SmartImage, Spinner } from "./ui";

export function WorkCard({
  work,
  activeJob,
  blurR18,
  onOpen,
  onDownload,
  onOpenFolder,
  selectable = false,
  selected = false,
  onToggleSelect,
  rank,
  showIndex = true,
  showAuthor = false,
  metrics,
  downloadDisabledReason,
  isNew = false,
}: {
  work: WorkSummary | RankingItem;
  activeJob?: Job;
  blurR18: boolean;
  onOpen: () => void;
  onDownload: () => void;
  onOpenFolder: () => void;
  selectable?: boolean;
  selected?: boolean;
  onToggleSelect?: () => void;
  rank?: number | null;
  showIndex?: boolean;
  showAuthor?: boolean;
  metrics?: string;
  downloadDisabledReason?: string;
  isNew?: boolean;
}) {
  const r18 = work.x_restrict > 0;
  const blurred = r18 && blurR18;
  const downloaded = work.is_downloaded;
  const active = Boolean(activeJob);
  const progress =
    activeJob && activeJob.total_pages > 0
      ? Math.round((activeJob.done_pages / activeJob.total_pages) * 100)
      : 0;
  const activeLabel =
    activeJob?.status === "paused"
      ? "已暂停"
      : activeJob?.status === "queued"
        ? "排队中"
        : "下载中";
  const activeKind = activeJob?.kind === "ugoira" ? "动图" : "";
  const rankDelta =
    rank && "previous_rank" in work
      ? work.previous_rank > 0
        ? work.previous_rank - rank
        : null
      : null;

  return (
    <article
      className={classNames(
        "work-card",
        active && "is-active",
        selectable && "is-selecting",
        selected && "is-selected",
      )}
    >
      {selectable ? (
        <button
          type="button"
          className={classNames("work-card__select", selected && "is-checked")}
          onClick={onToggleSelect}
          aria-label={selected ? "取消选择" : "选择作品"}
          aria-pressed={selected}
        >
          {selected ? <Check size={15} /> : null}
        </button>
      ) : null}
      <button
        type="button"
        className="work-card__open"
        onClick={onOpen}
        aria-label={`查看第 ${work.index} 期：${work.title}`}
      >
        <div className={classNames("work-card__cover", blurred && "is-blurred")}>
          <SmartImage src={work.thumb_url} alt={work.title} />
          <div className="work-card__badge-row">
            {isNew ? <Badge tone="success">新</Badge> : null}
            {work.illust_type === 2 ? <Badge tone="default">动图</Badge> : null}
            {r18 ? <Badge tone="r18">R-18</Badge> : null}
            {work.ai_type === 2 ? <Badge tone="ai">AI</Badge> : null}
          </div>
          {rank ? (
            <span className="work-card__index work-card__rank">
              #{rank}
              {rankDelta !== null && rankDelta !== 0 ? (
                <span
                  className={classNames(
                    "work-card__rank-delta",
                    rankDelta > 0 ? "is-up" : "is-down",
                  )}
                >
                  {rankDelta > 0 ? `↑${rankDelta}` : `↓${Math.abs(rankDelta)}`}
                </span>
              ) : "previous_rank" in work && work.previous_rank === 0 ? (
                <span className="work-card__rank-delta is-new">NEW</span>
              ) : null}
            </span>
          ) : showIndex ? (
            <span className="work-card__index">#{String(work.index).padStart(3, "0")}</span>
          ) : null}
          {active ? (
            <div className="work-card__progress">
              <span>
                {activeKind}
                {activeLabel}
                {activeJob?.status === "running" ? ` ${progress}%` : ""}
              </span>
              <div className="work-card__progress-track">
                <div
                  className="work-card__progress-fill"
                  style={{ width: `${Math.max(2, progress)}%` }}
                />
              </div>
            </div>
          ) : downloaded ? (
            <span className="work-card__local">已下载</span>
          ) : null}
        </div>
        <div className="work-card__info">
          <h3 className="work-card__title" title={work.title}>
            {work.title}
          </h3>
          {showAuthor ? (
            <div className="work-card__author" title={work.author_name}>
              {work.author_name}
            </div>
          ) : null}
          <div className="work-card__meta">
            <span>{work.date_local}</span>
            <span>{work.illust_type === 2 ? "动图" : `${work.page_count} 张`}</span>
          </div>
          {metrics ? <div className="work-card__metrics">{metrics}</div> : null}
        </div>
      </button>

      <div className="work-card__action">
        {active ? (
          <span className="work-card__action-disabled" title="正在下载">
            <Spinner />
          </span>
        ) : downloaded && work.library_folder ? (
          <button
            type="button"
            className="work-card__download work-card__download-done"
            onClick={onOpenFolder}
            title="打开本地文件夹"
            aria-label="打开本地文件夹"
          >
            <FolderOpen size={16} />
          </button>
        ) : downloadDisabledReason ? (
          <span
            className="work-card__action-disabled"
            title={downloadDisabledReason}
            aria-label={downloadDisabledReason}
          >
            <Ban size={15} />
          </span>
        ) : (
          <button
            type="button"
            className="work-card__download"
            onClick={onDownload}
            title="下载本期"
            aria-label="下载本期"
          >
            <Download size={16} />
          </button>
        )}
      </div>
    </article>
  );
}
