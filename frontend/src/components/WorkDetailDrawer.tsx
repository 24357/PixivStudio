import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import {
  Download,
  ExternalLink,
  FolderOpen,
  Image as ImageIcon,
  Maximize2,
  RefreshCw,
  X,
} from "lucide-react";
import { getWorkDetail, getWorkPages } from "../api";
import { useApp } from "../context/AppContext";
import { getErrorMessage } from "../lib/format";
import type { PageInfo, WorkDetail, WorkSummary } from "../types";
import { Badge, Button, SmartImage, Spinner } from "./ui";
import { ImageReader } from "./ImageReader";

export function WorkDetailDrawer({
  workId,
  initial,
  onClose,
}: {
  workId: number;
  initial: WorkSummary | null;
  onClose: () => void;
}) {
  const {
    auth,
    settings,
    jobs,
    requestDownload,
    openFolder,
    openUrl,
  } = useApp();
  const navigate = useNavigate();
  const [detail, setDetail] = useState<WorkDetail | null>(null);
  const [pages, setPages] = useState<PageInfo[]>([]);
  const [detailLoading, setDetailLoading] = useState(true);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [pagesLoading, setPagesLoading] = useState(false);
  const [pagesError, setPagesError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [pageRefresh, setPageRefresh] = useState(0);
  const [readerIndex, setReaderIndex] = useState<number | null>(null);
  const bodyRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && readerIndex === null) onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose, readerIndex]);

  useEffect(() => {
    const previous = document.body.classList.contains("modal-open");
    document.body.classList.add("modal-open");
    return () => {
      if (!previous) document.body.classList.remove("modal-open");
    };
  }, []);

  useEffect(() => {
    bodyRef.current?.scrollTo({ top: 0 });
    setDetail(null);
    setPages([]);
    setDetailError(null);
    setPagesError(null);
    setReaderIndex(null);
    setDetailLoading(true);
    setPagesLoading(false);
    const controller = new AbortController();
    let alive = true;
    getWorkDetail(workId, controller.signal)
      .then((value) => {
        if (!alive) return;
        setDetail(value);
        setDetailLoading(false);
      })
      .catch((error) => {
        if (!alive || controller.signal.aborted) return;
        setDetailError(getErrorMessage(error));
        setDetailLoading(false);
      });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [workId]);

  useEffect(() => {
    if (!detail) return;
    if (detail.x_restrict > 0 && !auth?.logged_in) {
      setPages([]);
      setPagesLoading(false);
      return;
    }
    const controller = new AbortController();
    let alive = true;
    setPagesLoading(true);
    setPagesError(null);
    getWorkPages(workId, controller.signal)
      .then((response) => {
        if (!alive) return;
        setPages(response.pages);
        setPagesLoading(false);
      })
      .catch((error) => {
        if (!alive || controller.signal.aborted) return;
        setPagesError(getErrorMessage(error));
        setPagesLoading(false);
      });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [auth?.logged_in, detail, pageRefresh, workId]);

  useEffect(() => {
    if (readerIndex !== null && readerIndex >= pages.length) {
      setReaderIndex(null);
    }
  }, [pages.length, readerIndex]);

  const activeJob = jobs.find(
    (job) =>
      job.work_id === workId &&
      (job.status === "queued" || job.status === "running" || job.status === "paused"),
  );
  const completedJob = jobs.find(
    (job) => job.work_id === workId && job.status === "completed",
  );
  const isDownloaded = Boolean(detail?.is_downloaded || completedJob);
  const folder = detail?.folder || completedJob?.folder || null;
  const progress =
    activeJob && activeJob.total_pages > 0
      ? Math.round((activeJob.done_pages / activeJob.total_pages) * 100)
      : 0;
  const blurR18 = Boolean(settings?.r18_blur && (detail?.x_restrict ?? 0) > 0);
  const coverUrl = detail?.urls?.regular || detail?.urls?.small || detail?.thumb_url || "";

  async function handleDownload() {
    setDownloading(true);
    try {
      const result = await requestDownload(workId);
      if (result.already_downloaded) {
        const folderPath = result.library?.folder;
        if (folderPath) {
          await openFolder(folderPath);
        }
      }
    } catch {
      // The shared store has already surfaced the error.
    } finally {
      setDownloading(false);
    }
  }

  function openPixiv() {
    void openUrl(`https://www.pixiv.net/artworks/${workId}`);
  }

  function renderDetail() {
    if (detailLoading) {
      return (
        <div className="drawer-placeholder">
          <div className="drawer-cover-skeleton" />
          <div className="skeleton-line skeleton-line-lg" />
          <div className="skeleton-line skeleton-line-md" />
          <div className="skeleton-grid">
            {Array.from({ length: 4 }).map((_, index) => (
              <div className="drawer-page-skeleton" key={index} />
            ))}
          </div>
        </div>
      );
    }
    if (detailError) {
      return (
        <div className="inline-error inline-error-large">
          {detailError}
          <Button variant="secondary" size="sm" onClick={onClose}>
            关闭
          </Button>
        </div>
      );
    }
    if (!detail) return null;
    return (
      <>
        <div className={`detail-cover${blurR18 ? " is-blurred" : ""}`}>
          <SmartImage src={coverUrl} alt={detail.title} eager />
          {detail.x_restrict > 0 ? <Badge tone="r18" className="detail-cover-badge">R-18</Badge> : null}
        </div>
        <div className="detail-title-row">
          <h2>{detail.title}</h2>
          {detail.ai_type === 2 ? <Badge tone="ai">AI</Badge> : null}
        </div>
        <div className="detail-meta-row">
          <span>{detail.date_local}</span>
          <span>
            {detail.illust_type === 2 ? "动图" : `${detail.page_count} 张原图`}
          </span>
          <span>作品 ID {detail.id}</span>
        </div>
        {detail.description ? (
          <p className="detail-description">{detail.description}</p>
        ) : null}
        {detail.tags.length > 0 ? (
          <div className="tag-row">
            {detail.tags.map((tag) => (
              <span className="tag" key={tag}>
                #{tag}
              </span>
            ))}
          </div>
        ) : null}
        <div className="detail-section-title">
          <span>页面预览</span>
          <span className="detail-section-count">
            {pagesLoading ? "读取中…" : `${pages.length} 页`}
          </span>
        </div>
        {pagesError ? (
          <div className="preview-error">
            <span>{pagesError}</span>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setPageRefresh((value) => value + 1)}
            >
              <RefreshCw size={13} /> 重试
            </Button>
          </div>
        ) : pagesLoading ? (
          <div className="detail-pages-grid">
            {Array.from({ length: 6 }).map((_, index) => (
              <div className="drawer-page-skeleton" key={index} />
            ))}
          </div>
        ) : pages.length > 0 ? (
          <div className="detail-pages-grid">
            {pages.map((page, index) => (
              <div
                key={`${detail.id}-${index}`}
                className={`detail-page${blurR18 ? " is-blurred" : ""}`}
                role="button"
                tabIndex={0}
                title={`全屏阅读第 ${index + 1} 页`}
                aria-label={`全屏阅读第 ${index + 1} 页`}
                onClick={() => setReaderIndex(index)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    setReaderIndex(index);
                  }
                }}
              >
                <SmartImage
                  src={page.urls.small || page.urls.thumb || page.urls.mini}
                  alt={`第 ${index + 1} 页`}
                />
                <span className="detail-page-number">{index + 1}</span>
                <span className="detail-page-expand">
                  <Maximize2 size={14} />
                </span>
              </div>
            ))}
          </div>
        ) : (
          <div className="detail-preview-empty">
            <ImageIcon size={22} />
            <span>{detail.x_restrict > 0 && !auth?.logged_in ? "登录后可查看页面预览" : "没有可显示的页面"}</span>
          </div>
        )}
      </>
    );
  }

  return createPortal(
    <div className="drawer-layer">
      <div className="drawer-backdrop" onMouseDown={onClose} />
      <aside
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-label="作品详情"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="drawer-header">
          <div>
            <div className="drawer-eyebrow">作品详情</div>
            <div className="drawer-header-title" title={detail?.title || initial?.title || ""}>
              {detail?.title || initial?.title || `作品 ${workId}`}
            </div>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="关闭详情">
            <X size={18} />
          </button>
        </div>
        <div className="drawer-body" ref={bodyRef}>
          {renderDetail()}
        </div>
        <div className="drawer-footer">
          <div className="drawer-footer-info">
            {activeJob ? (
              <span>
                <Spinner />{" "}
                {activeJob.status === "queued"
                  ? "排队中"
                  : activeJob.status === "paused"
                    ? "已暂停"
                    : `下载中 ${progress}%`}
              </span>
            ) : isDownloaded ? (
              <span>已下载到本地</span>
            ) : (
              <span>
                {detail?.illust_type === 2
                  ? "动图下载，自动生成动画文件"
                  : "原图下载，自动建立文件夹"}
              </span>
            )}
          </div>
          <div className="drawer-footer-actions">
            {activeJob ? (
              <Button
                variant="secondary"
                onClick={() => {
                  onClose();
                  navigate(detail?.illust_type === 2 ? "/ugoira" : "/downloads");
                }}
              >
                查看下载队列
              </Button>
            ) : (
              <Button variant="secondary" onClick={openPixiv}>
                <ExternalLink size={15} /> 在 Pixiv 打开
              </Button>
            )}
            {activeJob ? (
              <Button variant="primary" loading disabled>
                <Download size={16} /> {progress}%
              </Button>
            ) : isDownloaded ? (
              <Button
                variant="primary"
                onClick={() => {
                  if (folder) void openFolder(folder);
                }}
                disabled={!folder}
              >
                <FolderOpen size={16} /> 打开文件夹
              </Button>
            ) : (
              <Button
                variant="primary"
                loading={downloading}
                onClick={handleDownload}
              >
                <Download size={16} /> {detail?.illust_type === 2 ? "下载动图" : "下载本期"}
              </Button>
            )}
          </div>
        </div>
      </aside>
      {readerIndex !== null && pages.length > 0 ? (
        <ImageReader
          pages={pages}
          index={readerIndex}
          title={detail?.title || initial?.title || `作品 ${workId}`}
          onIndexChange={setReaderIndex}
          onClose={() => setReaderIndex(null)}
        />
      ) : null}
    </div>,
    document.body,
  );
}
