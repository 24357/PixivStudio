import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import {
  ChevronLeft,
  ChevronRight,
  Image as ImageIcon,
  Monitor,
  X,
} from "lucide-react";
import type { WallpaperImage } from "../types";
import { Spinner } from "./ui";

import { useImageControls } from "../hooks/useImageControls";
import { rememberViewed, readingPages } from "../api";
import { ContinuousReader, resumePage, savePage } from "./ContinuousReader";
import { useApp } from "../context/AppContext";

export function WallpaperViewer({
  source,
  items: gallery,
  index: galleryIndex,
  mode,
  hasMore = false,
  loadingMore = false,
  onIndexChange: moveGallery,
  onClose: closeGallery,
  onPick,
  onFavorite,
  onLoadMore,
}: {
  source?:import("../api").GallerySource;
  items: WallpaperImage[];
  index: number;
  mode: "desktop" | "pick" | "library";
  hasMore?: boolean;
  loadingMore?: boolean;
  onIndexChange: (index: number) => void;
  onClose: (path: string) => void;
  onFavorite?: (item:WallpaperImage)=>Promise<WallpaperImage | undefined>;
  onPick?: (item: WallpaperImage) => void;
  onLoadMore?: () => void;
}) {
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const [pages,setPages]=useState<WallpaperImage[]|null>(null);
  const [page,setPage]=useState(0);
  const [vertical,setVertical]=useState(false);
  const [message,setMessage]=useState("");
  const items=pages ?? gallery;
  const index=pages ? page : galleryIndex;
  const onIndexChange=pages ? setPage : moveGallery;
  const current = items[index];
  const onClose=()=>closeGallery(current.path);
  if(pages) hasMore=false;
  const controls = useImageControls(current?.path ?? "");
  const [attempt,retry] = useState(0);
  const { settings } = useApp();
  const root=source?.path ?? settings?.library_root ?? "";
  function favorite() {
    if (!onFavorite) return;
    void onFavorite(current).then(updated=>{
      if(updated) setPages(prev=>prev?.map(i=>i.path===updated.path ? updated : i) ?? null);
    });
  }
  async function toggleReading() {
    if(pages){setVertical(!vertical);return;}
    setMessage("正在读取作品页码…");
    try {
      const response=await readingPages(current.path,source?.id);
      if(response.items.length<2){setMessage("当前目录只有一张可阅读图片");return;}
      setPage(resumePage(root,response.items,current));
      setPages(response.items);
      setVertical(true);
      setMessage("");
    } catch { setMessage("无法读取作品，请刷新索引后重试"); }
  }
  useEffect(()=>{if(pages && current)savePage(root,current);},[pages,current,root]);
  useEffect(() => {
    if (!source && mode === "library" && current && settings?.library_root && !current.hidden) {
      rememberViewed(settings.library_root, current.path);
    }
  }, [current, mode, settings?.library_root]);

  useEffect(() => {
    setLoaded(false);
    setFailed(false);
  }, [index,current?.path,vertical]);

  useEffect(() => {
    const trigger = document.activeElement as HTMLElement;
    controls.layer.current?.focus({preventScroll:true});
    const previous = document.body.classList.contains("modal-open");
    document.body.classList.add("modal-open");
    return () => {
      trigger?.focus?.({preventScroll:true});
      if (!previous) document.body.classList.remove("modal-open");
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.isComposing || event.keyCode===229 || event.altKey ||
          (event.target instanceof HTMLElement && event.target.closest("input,textarea,[contenteditable=true]"))) return;
      const key=event.key.toLowerCase();
      if (!vertical && (event.ctrlKey || event.metaKey) && key==="c") {
        event.preventDefault(); void controls.copy(); return;
      }
      if(event.ctrlKey || event.metaKey) return;
      if (key==="i") controls.toggleInfo();
      if (key==="1") controls.actualSize();
      if (key==="0") controls.reset();
      if (key==="f" && !event.repeat) favorite();
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopImmediatePropagation();
        onClose();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        event.stopImmediatePropagation();
        if (index > 0) onIndexChange(index - 1);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        event.stopImmediatePropagation();
        if (index < items.length - 1) onIndexChange(index + 1);
        else if (hasMore) onLoadMore?.();
      }
    };
    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [hasMore, index, items.length, onClose, onIndexChange, onLoadMore, controls, current, onFavorite]);

  useEffect(() => {
    if(vertical)return;
    for (const offset of [-1, 1]) {
      const neighbor = items[index + offset];
      if (!neighbor) continue;
      const preload = new Image();
      preload.src = neighbor.url;
    }
  }, [index, items, vertical]);

  if (!current) return null;

  const atEnd = index >= items.length - 1;
  const nextDisabled = atEnd && (!hasMore || loadingMore);
  const showLoadMore = atEnd && hasMore;

  return createPortal(
    <div
      className="reader-layer wallpaper-viewer-layer"
      role="dialog"
      aria-modal="true"
      aria-label={mode==="library" ? "图片预览" : "壁纸预览"}
      ref={controls.layer} tabIndex={-1}
    >
      <div className="reader-header">
        <div className="reader-heading">
          <strong>{current.title || "未命名合集"}</strong>
          <span>
            {current.author_name || "未知作者"}
            {current.date_local ? ` · ${current.date_local}` : ""} ·{" "}
            {current.width} × {current.height}
          </span>
          <span>
            {current.suitability.label}
            {current.x_restrict > 0 ? " · R-18" : ""}
          </span>
        </div>
        <button
          type="button"
          className="reader-icon-button"
          onClick={onClose}
          aria-label="关闭预览"
        >
          <X size={20} />
        </button>
      </div>

      <button
        type="button"
        className="reader-nav reader-prev"
        disabled={index <= 0}
        onClick={() => onIndexChange(index - 1)}
        aria-label="上一张"
      >
        <ChevronLeft size={28} />
      </button>

      {vertical ? <ContinuousReader pages={items} index={index} change={onIndexChange}/> :
      <div className="reader-stage">
        {!loaded && !failed ? (
          <div className="reader-loading">
            <Spinner /> 正在加载大图…
          </div>
        ) : null}
        {failed ? (
          <div className="reader-loading">
            <ImageIcon size={28} />
            <span>图片加载失败，可用左右键跳过</span>
            <button className="btn btn-secondary" onClick={()=>{retry(n=>n+1);setFailed(false);}}>重新载入</button>
          </div>
        ) : (
          <img
            key={index+"-"+current.path+"-"+attempt}
            ref={controls.image} style={controls.style} {...controls.events}
            className={`reader-image${loaded ? " is-loaded" : ""}`}
            src={current.url}
            alt={`${current.title || "壁纸"} 第 ${index + 1} 张`}
            loading="eager"
            decoding="async"
            draggable={false}
            onLoad={() => setLoaded(true)}
            onError={() => setFailed(true)}
          />
        )}
      </div>}

      <button
        type="button"
        className="reader-nav reader-next"
        disabled={nextDisabled}
        onClick={() => {
          if (!atEnd) onIndexChange(index + 1);
          else if (hasMore) onLoadMore?.();
        }}
        aria-label={atEnd && hasMore ? "加载更多图片" : "下一张"}
      >
        <ChevronRight size={28} />
      </button>

      {controls.info && <aside className="viewer-info"><strong>{current.file_name}</strong>
        <p>{current.path}</p><p>{current.width} × {current.height}</p><p>{current.tags.join(" · ")}</p>
        <p>{current.note || "暂无备注"}</p></aside>}
      {message && <div className="viewer-notice" role="status">{message}</div>}
      {controls.notice && <div className="viewer-notice" role="status">{controls.notice}</div>}
      <div className="wallpaper-viewer-footer">
        {mode==="library" && current.work_id>0 && !current.hidden &&
          <button onClick={toggleReading}>{vertical ? "单页阅读" : "连续阅读"}</button>}
        {!vertical && <><button onClick={controls.reset}>适应 0</button>
        <button onClick={controls.actualSize}>原尺寸 1</button>
        </>}
        {onFavorite && <button onClick={favorite}>{current.favorite?"取消收藏":"收藏"} F</button>}
        <button onClick={controls.toggleInfo}>信息 I</button>
        <button onClick={controls.fullscreen}>全屏</button>
        {!vertical && <button onClick={controls.copy}>复制图片</button>}
        <span className="wallpaper-viewer-count">
          第 {index + 1} / {items.length} 张
        </span>
        {showLoadMore ? (
          <button
            type="button"
            className="btn btn-secondary btn-sm wallpaper-viewer-load"
            disabled={loadingMore}
            onClick={onLoadMore}
          >
            {loadingMore ? "正在加载…" : "加载更多"}
          </button>
        ) : null}
        {mode !== "library" && onPick ? (
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => onPick(current)}
          >
            <Monitor size={14} />
            {mode === "desktop" ? "设为桌面壁纸" : "应用为背景"}
          </button>
        ) : null}
        <span className="wallpaper-viewer-hint">← → 翻图 · Esc 关闭</span>
      </div>
    </div>,
    document.body,
  );
}
