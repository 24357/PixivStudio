import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ChevronLeft, ChevronRight, Image as ImageIcon, X } from "lucide-react";
import { imageUrl } from "../api";
import type { PageInfo } from "../types";
import { Spinner } from "./ui";

function pageSource(page: PageInfo): string {
  return page.urls.regular || page.urls.original || page.urls.small || page.urls.thumb;
}

export function ImageReader({
  pages,
  index,
  title,
  onIndexChange,
  onClose,
}: {
  pages: PageInfo[];
  index: number;
  title: string;
  onIndexChange: (index: number) => void;
  onClose: () => void;
}) {
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const page = pages[index];

  useEffect(() => {
    setLoaded(false);
    setFailed(false);
  }, [index]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        onClose();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        if (index > 0) onIndexChange(index - 1);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        if (index < pages.length - 1) onIndexChange(index + 1);
      }
    };
    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [index, onClose, onIndexChange, pages.length]);

  useEffect(() => {
    for (const neighbor of [index - 1, index + 1]) {
      const adjacent = pages[neighbor];
      if (!adjacent) continue;
      const preload = new Image();
      preload.src = imageUrl(pageSource(adjacent));
    }
  }, [index, pages]);

  return createPortal(
    <div className="reader-layer" role="dialog" aria-modal="true" aria-label="全屏阅读">
      <div className="reader-header">
        <div className="reader-heading">
          <strong>{title || "作品预览"}</strong>
          <span>
            第 {index + 1} / {pages.length} 页
          </span>
        </div>
        <button type="button" className="reader-icon-button" onClick={onClose} aria-label="关闭全屏阅读">
          <X size={20} />
        </button>
      </div>
      <button
        type="button"
        className="reader-nav reader-prev"
        disabled={index <= 0}
        onClick={() => onIndexChange(index - 1)}
        aria-label="上一页"
      >
        <ChevronLeft size={28} />
      </button>
      <div className="reader-stage">
        {page ? (
          <>
            {!loaded && !failed ? (
              <div className="reader-loading">
                <Spinner /> 正在加载第 {index + 1} 页…
              </div>
            ) : null}
            {failed ? (
              <div className="reader-loading">
                <ImageIcon size={28} />
                <span>图片加载失败</span>
              </div>
            ) : (
              <img
                key={`${index}-${pageSource(page)}`}
                className={`reader-image${loaded ? " is-loaded" : ""}`}
                src={imageUrl(pageSource(page))}
                alt={`${title} 第 ${index + 1} 页`}
                loading="eager"
                decoding="async"
                draggable={false}
                onLoad={() => setLoaded(true)}
                onError={() => setFailed(true)}
              />
            )}
          </>
        ) : (
          <div className="reader-loading">
            <ImageIcon size={28} />
            <span>没有可显示的页面</span>
          </div>
        )}
      </div>
      <button
        type="button"
        className="reader-nav reader-next"
        disabled={index >= pages.length - 1}
        onClick={() => onIndexChange(index + 1)}
        aria-label="下一页"
      >
        <ChevronRight size={28} />
      </button>
      <div className="reader-hint">← → 翻页 · Esc 关闭</div>
    </div>,
    document.body,
  );
}
