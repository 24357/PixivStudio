import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  CircleAlert,
  Image as ImageIcon,
  LayoutTemplate,
  Monitor,
  PanelLeft,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import {
  getWallpaperOverview,
  localImageUrl,
  setDesktopWallpaper,
} from "../api";
import { RotationPanel } from "../components/RotationPanel";
import { WallpaperBrowser } from "../components/WallpaperBrowser";
import { Modal } from "../components/Modal";
import { Badge, Button, Segmented, Spinner } from "../components/ui";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { classNames, formatCount, getErrorMessage } from "../lib/format";
import type {
  WallpaperDesktop,
  WallpaperImage,
  WallpaperOverview,
  WallpaperStyle,
} from "../types";

type PickerMode = "app" | "sidebar";
type WallpaperTab = "desktop" | "app";

const WALLPAPER_TAB_OPTIONS: { value: WallpaperTab; label: string }[] = [
  { value: "desktop", label: "桌面壁纸" },
  { value: "app", label: "软件背景" },
];

const STYLE_OPTIONS: {
  value: Exclude<WallpaperStyle, "span">;
  label: string;
  description: string;
}[] = [
  {
    value: "fill",
    label: "填充",
    description: "保持比例放大铺满，裁掉多余边缘，不变形。",
  },
  {
    value: "fit",
    label: "完整显示",
    description: "保持比例完整显示，可能留下黑边。",
  },
  {
    value: "stretch",
    label: "拉伸",
    description: "铺满桌面，但宽高比不一致时画面会被拉长或压扁。",
  },
  {
    value: "center",
    label: "居中",
    description: "按原始像素居中显示；小图周围会留出背景。",
  },
  {
    value: "tile",
    label: "平铺",
    description: "按原图重复铺满；适合图案、纹理类图片。",
  },
];

function styleWarnings(item: WallpaperImage, style: WallpaperStyle): string[] {
  const suitability = item.suitability;
  const warnings: string[] = [];
  if (style === "stretch") {
    warnings.push(
      suitability.will_distort_if_stretched
        ? "图片与桌面的宽高比不同，拉伸会改变画面比例，造成明显变形。建议改用「填充」或「完整显示」。"
        : "宽高比与桌面一致，拉伸不会变形。",
    );
    if (suitability.needs_upscale) {
      warnings.push("图片分辨率低于桌面，放大后可能变模糊。");
    }
    return warnings;
  }
  if (style === "fill") {
    if (suitability.will_crop) {
      warnings.push("会保持比例铺满并裁剪边缘，不会变形；裁切位置由 Windows 居中决定。");
    }
    if (suitability.needs_upscale) {
      warnings.push("图片分辨率低于桌面，铺满会放大，可能变模糊。");
    }
    return warnings;
  }
  if (style === "fit") {
    if (suitability.will_crop) {
      warnings.push("完整显示不会裁剪，但宽高比不同时会出现留边。");
    }
    if (suitability.needs_upscale) {
      warnings.push("图片分辨率低于桌面，完整显示时也会放大，可能变模糊。");
    }
    return warnings;
  }
  if (style === "center") {
    if (suitability.needs_upscale) {
      warnings.push("图片分辨率低于桌面；居中模式不会自动放大，周围会留出较大背景区域。");
    }
    return warnings;
  }
  if (style === "tile") {
    warnings.push("Windows 会按图片原始像素重复平铺；大图可能只显示局部。");
  }
  return warnings;
}

function DesktopPreview({
  item,
  style,
  desktop,
}: {
  item: WallpaperImage;
  style: WallpaperStyle;
  desktop: WallpaperDesktop;
}) {
  const source = localImageUrl(item.path, 1600);
  const aspectRatio = `${desktop.width} / ${desktop.height}`;
  if (style === "tile") {
    return (
      <div
        className="desktop-preview desktop-preview--tile"
        style={{
          aspectRatio,
          backgroundImage: `url("${source}")`,
        }}
      />
    );
  }
  const objectFit =
    style === "fill" ? "cover" : style === "stretch" ? "fill" : "contain";
  return (
    <div className="desktop-preview" style={{ aspectRatio }}>
      <img src={source} alt={item.title} style={{ objectFit }} />
    </div>
  );
}

export function WallpaperPage() {
  const { settings, updateSettings, libraryRevision } = useApp();
  const { toast } = useToast();
  const [overview, setOverview] = useState<WallpaperOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [pickerMode, setPickerMode] = useState<PickerMode | null>(null);
  const [desktopItem, setDesktopItem] = useState<WallpaperImage | null>(null);
  const [desktopStyle, setDesktopStyle] = useState<WallpaperStyle>("fill");
  const [busy, setBusy] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [activeTab, setActiveTab] = useState<WallpaperTab>("desktop");
  const requestSeq = useRef(0);
  const lastRevision = useRef(libraryRevision);

  const loadOverview = useCallback(async (refresh = false) => {
    const sequence = ++requestSeq.current;
    setLoading(true);
    try {
      const next = await getWallpaperOverview(refresh);
      if (sequence !== requestSeq.current) return;
      setOverview(next);
      setError(next.unreadable ? "有 "+next.unreadable+" 张图片无法读取，已保留已有索引和标注。请检查占用或损坏后重试。" : "");
    } catch (loadFailure) {
      if (sequence !== requestSeq.current) return;
      setError(getErrorMessage(loadFailure));
    } finally {
      if (sequence === requestSeq.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOverview(false);
  }, [loadOverview]);

  useEffect(() => {
    if (lastRevision.current === libraryRevision) return;
    lastRevision.current = libraryRevision;
    setRefreshKey((value) => value + 1);
    void loadOverview(true);
  }, [libraryRevision, loadOverview]);

  async function refreshAll() {
    setRefreshKey((value) => value + 1);
    await loadOverview(true);
  }

  async function applySoftwareWallpaper(mode: PickerMode, item: WallpaperImage) {
    if (busy) return;
    setBusy("picker");
    try {
      await updateSettings(
        mode === "app"
          ? { app_wallpaper: item.path }
          : { sidebar_wallpaper: item.path },
      );
      toast(
        mode === "app" ? "已应用主界面壁纸" : "已应用左侧边栏壁纸",
        "success",
      );
      setPickerMode(null);
    } catch (applyFailure) {
      toast(getErrorMessage(applyFailure), "error");
    } finally {
      setBusy(null);
    }
  }

  async function clearSoftwareWallpaper(mode: PickerMode) {
    if (busy) return;
    setBusy(mode === "app" ? "app-clear" : "sidebar-clear");
    try {
      await updateSettings(
        mode === "app" ? { app_wallpaper: "" } : { sidebar_wallpaper: "" },
      );
      toast(
        mode === "app" ? "已清除主界面壁纸" : "已清除左侧边栏壁纸",
        "success",
      );
    } catch (clearFailure) {
      toast(getErrorMessage(clearFailure), "error");
    } finally {
      setBusy(null);
    }
  }

  function openDesktopDialog(item: WallpaperImage) {
    setDesktopStyle(item.suitability.recommended_style || "fill");
    setDesktopItem(item);
  }

  async function applyDesktopWallpaper() {
    if (!desktopItem || busy) return;
    setBusy("desktop");
    try {
      const result = await setDesktopWallpaper(desktopItem.path, desktopStyle);
      toast(`桌面壁纸已设置：${result.style_label}`, "success");
      setDesktopItem(null);
    } catch (setFailure) {
      toast(getErrorMessage(setFailure), "error");
    } finally {
      setBusy(null);
    }
  }

  const appWallpaper = settings?.app_wallpaper || "";
  const sidebarWallpaper = settings?.sidebar_wallpaper || "";
  const appPreview = appWallpaper ? localImageUrl(appWallpaper, 1600) : "";
  const sidebarPreview = sidebarWallpaper
    ? localImageUrl(sidebarWallpaper, 1280)
    : "";
  const currentPickerWallpaper =
    pickerMode === "app"
      ? appWallpaper
      : pickerMode === "sidebar"
        ? sidebarWallpaper
        : "";
  const desktop = overview?.desktop;
  const hasImages = (overview?.total_count ?? 0) > 0;

  return (
    <div className="page-container">
      <div className="page-head">
        <div>
          <h1 className="page-title">壁纸</h1>
          <p className="page-subtitle">
            从下载目录中的已下载图片选择软件背景；按作者、作品日期和合集检索，再按主显示器分辨率挑选桌面壁纸。
          </p>
        </div>
        <div className="page-head-actions">
          <Button
            variant="secondary"
            size="sm"
            loading={loading}
            onClick={() => void refreshAll()}
          >
            <RefreshCw size={14} /> 刷新图片
          </Button>
          <Link className="btn btn-ghost btn-sm" to="/library">
            本地作品
          </Link>
        </div>
      </div>

      {overview && <RotationPanel desktop={overview.desktop}/>}
      {error && !overview ? (
        <div className="inline-error inline-error-large">
          <CircleAlert size={16} />
          <span>{error}</span>
          <Button variant="secondary" size="sm" onClick={() => void refreshAll()}>
            重试
          </Button>
        </div>
      ) : null}

      {!overview && loading ? (
        <div className="loading-row">
          <Spinner /> 正在读取图片索引…
        </div>
      ) : null}

      {error && overview ? (
        <div className="callout callout-warning author-callout">
          <span>刷新图片索引失败：{error}</span>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void refreshAll()}
          >
            重试
          </Button>
        </div>
      ) : null}

      <div className="wallpaper-page-tabs">
        <Segmented
          value={activeTab}
          options={WALLPAPER_TAB_OPTIONS}
          onChange={setActiveTab}
          ariaLabel="壁纸类型"
        />
      </div>

      <section
        className="wallpaper-section"
        style={{ display: activeTab === "app" ? undefined : "none" }}
      >
        <div className="section-heading">
          <div>
            <h2>软件背景</h2>
            <p>主界面和左侧边栏分别设置；只读扫描下载目录，不导入本地作品库。</p>
          </div>
        </div>
        <div className="wallpaper-slots">
          <div className="wallpaper-slot">
            <div className="wallpaper-slot__head">
              <div className="wallpaper-slot__label">
                <span className="wallpaper-slot__icon">
                  <LayoutTemplate size={17} />
                </span>
                <div>
                  <h3>主界面背景</h3>
                  <p>页面内容区与顶栏</p>
                </div>
              </div>
              <div className="wallpaper-slot__actions">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!hasImages}
                  onClick={() => setPickerMode("app")}
                >
                  选择图片
                </Button>
                {appWallpaper ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={busy === "app-clear"}
                    onClick={() => void clearSoftwareWallpaper("app")}
                  >
                    <Trash2 size={14} /> 清除
                  </Button>
                ) : null}
              </div>
            </div>
            <div
              className={classNames(
                "wallpaper-slot__preview",
                "wallpaper-slot__preview--main",
                !appPreview && "is-empty",
              )}
              style={
                appPreview
                  ? { backgroundImage: `url("${appPreview}")` }
                  : undefined
              }
            >
              {!appPreview ? (
                <div className="wallpaper-slot__placeholder">
                  <LayoutTemplate size={26} />
                  <span>未设置主界面壁纸</span>
                </div>
              ) : null}
            </div>
          </div>

          <div className="wallpaper-slot wallpaper-slot--sidebar">
            <div className="wallpaper-slot__head">
              <div className="wallpaper-slot__label">
                <span className="wallpaper-slot__icon">
                  <PanelLeft size={17} />
                </span>
                <div>
                  <h3>左侧边栏</h3>
                  <p>独立背景</p>
                </div>
              </div>
              <div className="wallpaper-slot__actions">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!hasImages}
                  onClick={() => setPickerMode("sidebar")}
                >
                  选择图片
                </Button>
                {sidebarWallpaper ? (
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={busy === "sidebar-clear"}
                    onClick={() => void clearSoftwareWallpaper("sidebar")}
                  >
                    <Trash2 size={14} /> 清除
                  </Button>
                ) : null}
              </div>
            </div>
            <div
              className={classNames(
                "wallpaper-slot__preview",
                "wallpaper-slot__preview--sidebar",
                !sidebarPreview && "is-empty",
              )}
              style={
                sidebarPreview
                  ? { backgroundImage: `url("${sidebarPreview}")` }
                  : undefined
              }
            >
              {!sidebarPreview ? (
                <div className="wallpaper-slot__placeholder">
                  <PanelLeft size={26} />
                  <span>未设置侧边栏壁纸</span>
                </div>
              ) : null}
            </div>
          </div>
        </div>
        {overview && !hasImages ? (
          <div className="wallpaper-empty-note">
            下载目录里还没有静态图片。先在“作者浏览”下载作品，壁纸会出现在这里。
            <Link className="text-link" to="/">
              去下载作品
            </Link>
          </div>
        ) : null}
      </section>

      <section
        className="wallpaper-section"
        style={{ display: activeTab === "desktop" ? undefined : "none" }}
      >
        <div className="section-heading">
          <div>
            <h2>按作者、日期和合集挑选</h2>
            <p>
              {desktop
                ? `按主显示器 ${desktop.width} × ${desktop.height} 标注适合度；先按作者、日期和合集缩小范围，再筛选图片。`
                : "正在读取桌面分辨率…"}
            </p>
          </div>
          {overview ? (
            <span className="section-heading-count">
              {formatCount(overview.total_count)} 张图片 ·{" "}
              {formatCount(overview.recommended_count)} 张推荐
            </span>
          ) : null}
        </div>

        {overview ? (
          <div className="wallpaper-scan-note">
            已为 {formatCount(overview.total_count)} 张图片保存持久索引，共{" "}
            {formatCount(overview.authors_count)} 位作者、{" "}
            {formatCount(overview.dates_count)} 个日期、{" "}
            {formatCount(overview.collections_count)} 个合集；索引保存在本机，下次打开可直接使用。只读扫描，不导入本地作品库。
          </div>
        ) : null}

        {overview && desktop ? (
          <WallpaperBrowser
            mode="desktop"
            desktop={desktop}
            refreshKey={refreshKey}
            onPick={openDesktopDialog}
          />
        ) : loading ? (
          <div className="loading-row">
            <Spinner /> 正在读取图片索引…
          </div>
        ) : null}
      </section>

      <Modal
        open={pickerMode !== null}
        onClose={() => {
          if (!busy) setPickerMode(null);
        }}
        className="wallpaper-picker-modal"
        ariaLabel={pickerMode === "app" ? "选择主界面壁纸" : "选择侧边栏壁纸"}
      >
        <div className="modal-head">
          <div>
            <h2>{pickerMode === "app" ? "选择主界面壁纸" : "选择侧边栏壁纸"}</h2>
            <p>按作者、日期和合集查找图片；点击图片查看大图，应用后立即生效。</p>
          </div>
          <button
            type="button"
            className="icon-btn modal-close"
            aria-label="关闭"
            onClick={() => setPickerMode(null)}
            disabled={Boolean(busy)}
          >
            <X size={18} />
          </button>
        </div>
        <div className="wallpaper-picker-body">
          {pickerMode && overview && desktop ? (
            <WallpaperBrowser
              mode="pick"
              desktop={desktop}
              selectedPath={currentPickerWallpaper}
              refreshKey={refreshKey}
              onPick={(item) => {
                void applySoftwareWallpaper(pickerMode, item);
              }}
            />
          ) : (
            <div className="loading-row">
              <Spinner /> 正在读取图片索引…
            </div>
          )}
        </div>
      </Modal>

      <Modal
        open={desktopItem !== null}
        onClose={() => {
          if (!busy) setDesktopItem(null);
        }}
        className="wallpaper-dialog"
        ariaLabel="设置桌面壁纸"
      >
        {desktopItem && desktop ? (
          <>
            <div className="modal-head">
              <div>
                <h2>设为桌面壁纸</h2>
                <p>确认尺寸、比例和填充方式后再应用。</p>
              </div>
              <button
                type="button"
                className="icon-btn modal-close"
                aria-label="关闭"
                onClick={() => setDesktopItem(null)}
                disabled={Boolean(busy)}
              >
                <X size={18} />
              </button>
            </div>
            <div className="wallpaper-dialog__body">
              <div className="wallpaper-dialog__preview">
                <DesktopPreview
                  item={desktopItem}
                  style={desktopStyle}
                  desktop={desktop}
                />
                <div className="wallpaper-dialog__desktop-label">
                  主显示器 {desktop.width} × {desktop.height}
                </div>
              </div>
              <div className="wallpaper-dialog__info">
                <h3 title={desktopItem.title}>
                  {desktopItem.title || "（无标题）"}
                </h3>
                <p className="wallpaper-dialog__author">
                  {desktopItem.author_name || "未知作者"}
                  {desktopItem.date_local ? ` · ${desktopItem.date_local}` : ""}
                </p>
                <div className="wallpaper-facts">
                  <span>
                    <ImageIcon size={14} /> {desktopItem.width} ×{" "}
                    {desktopItem.height}
                  </span>
                  <span>{desktopItem.suitability.label}</span>
                </div>
                <div className="wallpaper-style-grid">
                  {STYLE_OPTIONS.map((option) => {
                    const active = desktopStyle === option.value;
                    const recommended =
                      desktopItem.suitability.recommended_style === option.value;
                    const risky =
                      option.value === "stretch" &&
                      desktopItem.suitability.will_distort_if_stretched;
                    return (
                      <button
                        type="button"
                        key={option.value}
                        className={classNames(
                          "wallpaper-style-option",
                          active && "active",
                        )}
                        onClick={() => setDesktopStyle(option.value)}
                      >
                        <span className="wallpaper-style-option__head">
                          <strong>{option.label}</strong>
                          {recommended ? <Badge tone="success">推荐</Badge> : null}
                          {risky ? <Badge tone="danger">可能变形</Badge> : null}
                        </span>
                        <span className="wallpaper-style-option__desc">
                          {option.description}
                        </span>
                      </button>
                    );
                  })}
                </div>
                {styleWarnings(desktopItem, desktopStyle).map((warning) => (
                  <div className="wallpaper-warning" key={warning}>
                    <CircleAlert size={15} />
                    <span>{warning}</span>
                  </div>
                ))}
                <div className="wallpaper-dialog__actions">
                  <Button
                    variant="primary"
                    loading={busy === "desktop"}
                    onClick={() => void applyDesktopWallpaper()}
                  >
                    <Monitor size={16} /> 设为桌面壁纸
                  </Button>
                </div>
              </div>
            </div>
          </>
        ) : null}
      </Modal>
    </div>
  );
}
