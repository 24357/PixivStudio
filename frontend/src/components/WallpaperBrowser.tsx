import { FolderTree } from "./FolderTree";
import { useGalleryWindow } from "../hooks/useGalleryWindow";
import { useBoxSelect } from "../hooks/useBoxSelect";
import { useRouteState } from "../hooks/useRouteState";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckSquare,
  CircleAlert,
  Eye,
  EyeOff,
  FolderOpen,
  Image as ImageIcon,
  ListChecks,
  Monitor,
  RefreshCw,
  Save,
  Search,
  Shuffle,
  SlidersHorizontal,
  Square,
  Star,
  Tag,
  Trash2,
  X,
} from "lucide-react";
import {
  batchMedia,
  saveLayout,
  createSavedView,
  deleteSavedView,
  getSavedViews,
  getWallpaperCandidates,
  updateMedia,
} from "../api";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { classNames, formatCount, getErrorMessage } from "../lib/format";
import type {
  GalleryLayout,
  WallpaperBrowseParams,
  WallpaperCandidates,
  WallpaperCollection,
  WallpaperDateFacet,
  WallpaperDesktop,
  WallpaperHiddenFilter,
  WallpaperImage,
  MediaUpdatePayload,
  WallpaperOrientation,
  WallpaperSavedView,
  WallpaperSavedViewFilters,
  WallpaperSeenFilter,
  WallpaperSort,
} from "../types";
import {
  Badge,
  Button,
  EmptyState,
  Segmented,
  SmartImage,
  Spinner,
} from "./ui";
import { Modal } from "./Modal";
import { WallpaperViewer } from "./WallpaperViewer";

type View = "collections" | "images";
import { ImageMenu, type MenuTarget } from "./ImageMenu";

type FlagField = "favorite" | "seen" | "hidden";

const PAGE_SIZE = 60;

const VIEW_OPTIONS: { value: View; label: string }[] = [
  { value: "collections", label: "合集" },
  { value: "images", label: "图片" },
];

const SORT_OPTIONS: { value: WallpaperSort; label: string }[] = [
  { value: "recommended", label: "推荐优先" },
  { value: "newest", label: "最新作品" },
  { value: "oldest", label: "最早作品" },
  { value: "resolution", label: "分辨率最高" },
  { value: "random", label: "随机" },
];

function groupDates(
  dates: WallpaperDateFacet[],
): { month: string; dates: WallpaperDateFacet[] }[] {
  const groups = new Map<string, WallpaperDateFacet[]>();
  for (const item of dates) {
    const month = item.date.slice(0, 7) || "未知日期";
    const list = groups.get(month);
    if (list) list.push(item);
    else groups.set(month, [item]);
  }
  return [...groups.entries()].map(([month, list]) => ({ month, dates: list }));
}

export function WallpaperBrowser({
  mode,
  desktop,
  selectedPath = "",
  refreshKey = 0,
  onPick,
  initialFilters,
  source,
  initialLayout,
}: {
  mode: "desktop" | "pick" | "library";
  desktop: WallpaperDesktop;
  selectedPath?: string;
  refreshKey?: number;
  onPick?: (item: WallpaperImage) => void;
  source?:import("../api").GallerySource;
  initialLayout?: GalleryLayout | null;
  initialFilters?: WallpaperSavedViewFilters;
}) {
  const { settings } = useApp();
  const { toast } = useToast();
  const initial = initialFilters ?? {};
  const library = mode === "library";
  const root = source?.path ?? settings?.library_root ?? "";
  const edit = (payload:MediaUpdatePayload)=>updateMedia(payload,undefined,source?.id);
  const [layout, setLayout] = useState<GalleryLayout>(initialLayout ?? {
    size: 220, masonry: false, left: true, right: true, images: false,
  });
  const [detailPath, setDetailPath] = useState("");
  function configure(changes: Partial<GalleryLayout>) {
    const next = {...layout, ...changes};
    setLayout(next);
    if (library) void saveLayout(next).catch(() => toast("布局未能保存，当前窗口仍可使用","error"));
  }
  const [searchInput, setSearchInput] = useRouteState(mode + root + ":searchInput", initial.q ?? "");
  const [query, setQuery] = useRouteState(mode + root + ":query", initial.q ?? "");
  const [rules,setRules]=useRouteState<WallpaperSavedViewFilters>(mode+root+":rules",{});
  const [authorKey, setAuthorKey] = useRouteState(mode + root + ":authorKey", initial.author ?? "");
  const [authorLabel, setAuthorLabel] = useRouteState(mode + root + ":authorLabel", "");
  const [dateFilter, setDateFilter] = useRouteState(mode + root + ":dateFilter", initial.date ?? "");
  const [collectionKey, setCollectionKey] = useRouteState(mode + root + ":collectionKey", initial.collection ?? "");
  const [collectionLabel, setCollectionLabel] = useRouteState(mode + root + ":collectionLabel", "");
  const [onlyRecommended, setOnlyRecommended] = useRouteState(mode + root + ":onlyRecommended", 
    initial.recommended ?? false,
  );
  const [orientation, setOrientation] = useRouteState<WallpaperOrientation>(mode + root + ":orientation", 
    initial.orientation ?? "",
  );
  const [fitResolution, setFitResolution] = useRouteState(mode + root + ":fitResolution", 
    initial.fitResolution ?? false,
  );
  const [favoriteOnly, setFavoriteOnly] = useRouteState(mode + root + ":favoriteOnly", initial.favorite ?? false);
  const [seenFilter, setSeenFilter] = useRouteState<WallpaperSeenFilter>(mode + root + ":seenFilter", 
    initial.seen ?? "",
  );
  const [hiddenFilter, setHiddenFilter] = useRouteState<WallpaperHiddenFilter>(mode + root + ":hiddenFilter", 
    initial.hidden ?? "exclude",
  );
  const [sort, setSort] = useRouteState<WallpaperSort>(mode + root + ":sort", 
    initial.sort ?? "recommended",
  );
  const [seed, setSeed] = useRouteState(mode + root + ":seed", initial.seed ?? String(Date.now()));
  const [view, setView] = useRouteState<View>(mode + root + ":view", initial.view ?? (layout.images ? "images" : "collections"));
  const [advancedOpen, setAdvancedOpen] = useRouteState(mode + root + ":advancedOpen", false);
  const [items, setItems] = useState<WallpaperImage[]>([]);
  const [result, setResult] = useState<WallpaperCandidates | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [retryCount, setRetryCount] = useState(0);
  const [menu, setMenu] = useState<MenuTarget | null>(null);
  const [viewerIndex, setViewerIndex] = useState<number | null>(null);
  const [updating, setUpdating] = useState(false);
  const [selectionMode, setSelectionMode] = useState(false);
  const [selectedPaths, setSelectedPaths] = useState<Set<string>>(new Set());
  const [editingItem, setEditingItem] = useState<WallpaperImage | null>(null);
  const [tagDraft, setTagDraft] = useState("");
  const [noteDraft, setNoteDraft] = useState("");
  const [infoSaving, setInfoSaving] = useState(false);
  const [views, setViews] = useState<WallpaperSavedView[]>([]);
  const [viewsLoading, setViewsLoading] = useState(false);
  const [viewsOpen, setViewsOpen] = useState(false);
  const [viewName, setViewName] = useState("");
  const [viewSaving, setViewSaving] = useState(false);
  const requestIdRef = useRef(0);
  const lastRefreshKeyRef = useRef(refreshKey);

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(searchInput.trim()), 220);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const requestParams = useMemo<WallpaperBrowseParams>(
    () => ({
      gallery: source?.id, ai:rules.ai, tag:rules.tag,download_days:rules.download_days,
      q: query,
      author: authorKey || undefined,
      date: dateFilter || undefined,
      collection: view === "images" ? collectionKey || undefined : undefined,
      recommended: onlyRecommended || undefined,
      orientation: orientation || undefined,
      min_width: Math.max(fitResolution ? desktop.width : 0,rules.min_width || 0),
      min_height: Math.max(fitResolution ? desktop.height : 0,rules.min_height || 0),
      favorite: favoriteOnly || undefined,
      seen: seenFilter || undefined,
      hidden: hiddenFilter,
      sort,
      seed: sort === "random" ? seed : undefined,
    }),
    [
      source?.id,rules,
      authorKey,
      collectionKey,
      dateFilter,
      desktop.height,
      desktop.width,
      favoriteOnly,
      fitResolution,
      hiddenFilter,
      onlyRecommended,
      orientation,
      query,
      seed,
      seenFilter,
      sort,
      view,
    ],
  );

  useEffect(() => {
    const controller = new AbortController();
    const requestId = ++requestIdRef.current;
    const force = refreshKey !== lastRefreshKeyRef.current;
    lastRefreshKeyRef.current = refreshKey;
    setLoading(true);
    setLoadingMore(false);
    setError("");
    getWallpaperCandidates(
      {
        ...requestParams,
        refresh: force && !library,
        page: 1,
        page_size: view === "collections" ? 0 : PAGE_SIZE,
      },
      controller.signal,
    )
      .then((response) => {
        if (requestId !== requestIdRef.current) return;
        setResult(response);
        setItems(response.items);
        setPage(response.page);
        setViewerIndex(null);
      })
      .catch((failure) => {
        if (controller.signal.aborted || requestId !== requestIdRef.current) return;
        setError(getErrorMessage(failure));
      })
      .finally(() => {
        if (requestId === requestIdRef.current) setLoading(false);
      });
    return () => controller.abort();
  }, [refreshKey, requestParams, retryCount, view]);

  const loadMore = useCallback(async () => {
    if (view !== "images" || loading || loadingMore || !result?.has_more) return;
    const requestId = ++requestIdRef.current;
    setLoadingMore(true);
    setError("");
    try {
      const response = await getWallpaperCandidates({
        ...requestParams,
        refresh: false,
        page: page + 1,
        page_size: PAGE_SIZE,
      });
      if (requestId !== requestIdRef.current) return;
      setItems((current) => [...current, ...response.items]);
      setResult((current) =>
        current
          ? {
              ...current,
              ...response,
              items: current.items,
            }
          : response,
      );
      setPage(response.page);
    } catch (failure) {
      if (requestId === requestIdRef.current) {
        setError(getErrorMessage(failure));
      }
    } finally {
      if (requestId === requestIdRef.current) setLoadingMore(false);
    }
  }, [loading, loadingMore, page, requestParams, result?.has_more, view]);

  const loadViews = useCallback(async () => {
    setViewsLoading(true);
    try {
      const response = await getSavedViews();
      setViews(response.views);
    } catch {
      // Saved views are optional; the browser still works without them.
    } finally {
      setViewsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (mode !== "pick") {
      // Views are available on the dedicated wallpaper and image-library pages.
      void loadViews();
    }
  }, [loadViews, mode, refreshKey]);

  const largeGrid=library && view==="images" && items.length>100 && !layout.masonry;
  const windowed=useGalleryWindow(items.length,layout.size,largeGrid,String(layout.left)+layout.right);
  const detail = items.find(item => item.path === detailPath) ?? items[0];
  const authors = result?.facets.authors ?? [];
  const dates = result?.facets.dates ?? [];
  const collections = result?.facets.collections ?? [];
  const [collectionPage,setCollectionPage] = useState(1);
  const pages = Math.max(1,Math.ceil(collections.length/60));
  const currentPage = Math.min(collectionPage,pages);
  useEffect(()=>setCollectionPage(1),[query,authorKey,dateFilter,sort,rules,onlyRecommended,orientation,
    fitResolution,favoriteOnly,seenFilter,hiddenFilter,source?.id]);
  const dateGroups = useMemo(() => groupDates(dates), [dates]);
  const collectionOptions = collections;
  const advancedCount =
    Number(!!rules.download_days) + Number(!!rules.ai) + Number(!!rules.tag) + Number(!!rules.min_width || !!rules.min_height) +
    Number(favoriteOnly) +
    Number(Boolean(seenFilter)) +
    Number(hiddenFilter !== "exclude");
  const hasActiveFilters = Boolean(advancedCount ||
    query ||
      authorKey ||
      dateFilter ||
      collectionKey ||
      onlyRecommended ||
      orientation ||
      fitResolution ||
      favoriteOnly ||
      seenFilter ||
      hiddenFilter !== "exclude",
  );
  const currentCollection =
    collectionOptions.find((item) => item.key === collectionKey) ?? null;
  const fallbackCollectionOption =
    collectionKey && !currentCollection ? (
      <option value={collectionKey}>{collectionLabel || "当前合集"}</option>
    ) : null;
  const fallbackAuthorOption =
    authorKey && !authors.some((author) => author.key === authorKey) ? (
      <option value={authorKey}>{authorLabel || "当前作者"}</option>
    ) : null;
  const fallbackDateOption =
    dateFilter && !dates.some((item) => item.date === dateFilter) ? (
      <option value={dateFilter}>{dateFilter}</option>
    ) : null;

  function changeAuthor(value: string) {
    setAuthorKey(value);
    setAuthorLabel(authors.find((author) => author.key === value)?.name ?? "");
    setDateFilter("");
    setCollectionKey("");
    setCollectionLabel("");
  }

  function changeDate(value: string) {
    setDateFilter(value);
    setCollectionKey("");
    setCollectionLabel("");
  }

  function changeCollection(value: string) {
    setCollectionKey(value);
    const found = collections.find((item) => item.key === value);
    setCollectionLabel(found?.title ?? "");
  }

  function changeView(next: View) {
    if (library) configure({images:next === "images"});
    if (next === "collections") {
      setCollectionKey("");
      setCollectionLabel("");
      setSelectionMode(false);
      setSelectedPaths(new Set());
    }
    setView(next);
  }

  function openCollection(collection: WallpaperCollection) {
    setCollectionKey(collection.key);
    setCollectionLabel(collection.title);
    setSelectionMode(false);
    setSelectedPaths(new Set());
    setView("images");
  }

  function resetFilters() {
    setRules({});
    setSearchInput("");
    setQuery("");
    setAuthorKey("");
    setAuthorLabel("");
    setDateFilter("");
    setCollectionKey("");
    setCollectionLabel("");
    setOnlyRecommended(false);
    setOrientation("");
    setFitResolution(false);
    setFavoriteOnly(false);
    setSeenFilter("");
    setHiddenFilter("exclude");
    setSort("recommended");
    setSeed(String(Date.now()));
    setAdvancedOpen(false);
    setSelectionMode(false);
    setSelectedPaths(new Set());
  }

  function retry() {
    setRetryCount((value) => value + 1);
  }

  function itemMatchesCurrentFlags(item: WallpaperImage): boolean {
    if (favoriteOnly && !item.favorite) return false;
    if (seenFilter === "unseen" && item.seen) return false;
    if (seenFilter === "seen" && !item.seen) return false;
    if (hiddenFilter === "exclude" && item.hidden) return false;
    if (hiddenFilter === "only" && !item.hidden) return false;
    return true;
  }

  function applyLocalUpdate(updated: WallpaperImage[], removeIfExcluded: boolean) {
    const updatedMap = new Map(updated.map((item) => [item.path, item]));
    setItems((current) =>
      current
        .map((item) => updatedMap.get(item.path) ?? item)
        .filter((item) => !removeIfExcluded || itemMatchesCurrentFlags(item)),
    );
    setResult((current) =>
      current
        ? {
            ...current,
            items: current.items.map((item) => updatedMap.get(item.path) ?? item),
          }
        : current,
    );
    if (removeIfExcluded) {
      setSelectedPaths((current) => {
        if (!current.size) return current;
        const next = new Set(current);
        for (const item of updated) {
          if (!itemMatchesCurrentFlags(item)) next.delete(item.path);
        }
        return next;
      });
    }
  }

  async function updateFlag(item: WallpaperImage, field: FlagField) {
    if (updating) return;
    setUpdating(true);
    try {
      const payload: MediaUpdatePayload = { paths: [item.path] };
      payload[field] = !item[field];
      const response = await edit(payload);
      applyLocalUpdate(response.items, viewerIndex === null);
      return response.items[0];
    } catch (failure) {
      toast(getErrorMessage(failure), "error");
    } finally {
      setUpdating(false);
    }
  }

  const [undoToken,setUndoToken] = useState("");
  const [batchTag,setBatchTag] = useState("");
  const anchor = useRef("");
  const {handlers,box} = useBoxSelect(library, (paths,extend) => {
    setSelectionMode(true);
    setSelectedPaths(prev => new Set([...(extend ? prev : []),...paths]));
    anchor.current=paths[0] ?? "";
  });
  const visibleSelections = items.filter(i=>selectedPaths.has(i.path));
  const outside = selectedPaths.size - visibleSelections.length;
  async function batchUpdate(fields: { favorite?:boolean; seen?:boolean; hidden?:boolean; tags?:string }, token="") {
    if ((!token && !selectedPaths.size) || updating) return;
    setUpdating(true);
    try {
      const [field,value] = Object.entries(fields)[0] ?? ["",false];
      const response = await batchMedia(root,token ? [] : [...selectedPaths],field,value,token,source?.id);
      if (!response.updated) {toast("所选图片已是目标状态","info");return;}
      applyLocalUpdate(response.items,true);
      setUndoToken(response.undo);
      setSelectedPaths(new Set());
      setSelectionMode(false);
      setBatchTag("");
      setRetryCount(n=>n+1);
      toast((token ? "已撤销 " : "已更新 ")+formatCount(response.updated)+" 张图片","success");
    } catch (failure) { toast(getErrorMessage(failure),"error"); }
    finally { setUpdating(false); }
  }

  function toggleSelect(path: string) {
    anchor.current=path;
    setSelectedPaths((current) => {
      const next = new Set(current);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  }

  function openViewer(item: WallpaperImage, index: number) {
    if (selectionMode) {
      toggleSelect(item.path);
      return;
    }
    if (mode === "library" && !item.seen) {
      void edit({ paths: [item.path], seen: true })
        .then((response) => applyLocalUpdate(response.items, false))
        .catch(() => undefined);
    }
    setViewerIndex(index);
  }

  function openInfo(item: WallpaperImage) {
    setEditingItem(item);
    setTagDraft(item.tags.join("，"));
    setNoteDraft(item.note);
  }

  async function saveInfo() {
    if (!editingItem || infoSaving) return;
    setInfoSaving(true);
    try {
      const tags = tagDraft
        .split(/[,，\n]/)
        .map((tag) => tag.trim())
        .filter(Boolean);
      const response = await edit({
        paths: [editingItem.path],
        tags,
        note: noteDraft,
      });
      applyLocalUpdate(response.items, false);
      setEditingItem(null);
      toast("图片标签和备注已保存", "success");
    } catch (failure) {
      toast(getErrorMessage(failure), "error");
    } finally {
      setInfoSaving(false);
    }
  }

  function currentFilters(): WallpaperSavedViewFilters {
    return {
      ...rules,view,
      q: searchInput.trim(),
      author: authorKey || undefined,
      date: dateFilter || undefined,
      collection: view === "images" ? collectionKey || undefined : undefined,
      recommended: onlyRecommended || undefined,
      orientation: orientation || undefined,
      fitResolution: fitResolution || undefined,
      favorite: favoriteOnly || undefined,
      seen: seenFilter || undefined,
      hidden: hiddenFilter,
      sort,
      seed,
    };
  }

  function applySavedView(saved: WallpaperSavedView) {
    const filters = saved.filters || {};
    setRules({download_days:filters.download_days,tag:filters.tag,ai:filters.ai,min_width:filters.min_width,min_height:filters.min_height});
    setAdvancedOpen(true);
    setSearchInput(filters.q ?? "");
    setQuery(filters.q ?? "");
    setAuthorKey(filters.author ?? "");
    setAuthorLabel("");
    setDateFilter(filters.date ?? "");
    setCollectionKey(filters.collection ?? "");
    setCollectionLabel("");
    setOnlyRecommended(Boolean(filters.recommended));
    setOrientation(filters.orientation ?? "");
    setFitResolution(Boolean(filters.fitResolution));
    setFavoriteOnly(Boolean(filters.favorite));
    setSeenFilter(filters.seen ?? "");
    setHiddenFilter(filters.hidden ?? "exclude");
    setSort(filters.sort ?? "recommended");
    setSeed(filters.seed ?? String(Date.now()));
    setView(filters.view ?? "collections");
    setViewerIndex(null);
    setSelectionMode(false);
    setSelectedPaths(new Set());
    setViewsOpen(false);
  }

  async function saveView() {
    const name = viewName.trim();
    if (!name || viewSaving) return;
    setViewSaving(true);
    try {
      await createSavedView(name, currentFilters());
      setViewName("");
      await loadViews();
      toast("筛选视图已保存", "success");
    } catch (failure) {
      toast(getErrorMessage(failure), "error");
    } finally {
      setViewSaving(false);
    }
  }

  async function deleteView(viewId: number) {
    try {
      await deleteSavedView(viewId);
      await loadViews();
      toast("筛选视图已删除", "info");
    } catch (failure) {
      toast(getErrorMessage(failure), "error");
    }
  }

  return (
    <div
      className={classNames(
        "wallpaper-browser",
        mode === "pick" && "is-pick",
        mode === "library" && "is-library",
      )}
    >
      <div className="wallpaper-browser-toolbar">
        <div className="toolbar-search">
          <Search size={16} />
          <input
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="搜索作者、合集名、作品 ID、文件名、标签或备注…"
            aria-label="搜索本地图片、作者、合集或文件名"
          />
          {searchInput ? (
            <button
              type="button"
              className="input-clear"
              onClick={() => {
                setSearchInput("");
                setQuery("");
              }}
              aria-label="清除搜索"
            >
              ×
            </button>
          ) : null}
        </div>

        <select
          className="select"
          value={authorKey}
          onChange={(event) => changeAuthor(event.target.value)}
          aria-label="按作者筛选"
        >
          <option value="">全部作者</option>
          {fallbackAuthorOption}
          {authors.map((author) => (
            <option key={author.key} value={author.key}>
              {author.name}（{formatCount(author.collections)} 合集 /{" "}
              {formatCount(author.images)} 张）
            </option>
          ))}
        </select>

        <select
          className="select"
          value={dateFilter}
          onChange={(event) => changeDate(event.target.value)}
          aria-label="按作品日期筛选"
        >
          <option value="">全部日期</option>
          {fallbackDateOption}
          {dateGroups.map((group) => (
            <optgroup key={group.month} label={group.month}>
              {group.dates.map((item) => (
                <option key={item.date} value={item.date}>
                  {item.date}（{formatCount(item.collections)} 合集 /{" "}
                  {formatCount(item.images)} 张）
                </option>
              ))}
            </optgroup>
          ))}
        </select>

        {view === "images" ? (
          <select
            className="select wallpaper-browser-collection-select"
            value={collectionKey}
            onChange={(event) => changeCollection(event.target.value)}
            aria-label="按合集筛选"
          >
            <option value="">全部合集</option>
            {fallbackCollectionOption}
            {collectionOptions.map((collection) => (
              <option key={collection.key} value={collection.key}>
                {collection.title}
                {collection.date_local ? ` · ${collection.date_local}` : ""} ·{" "}
                {formatCount(collection.images)} 张
              </option>
            ))}
          </select>
        ) : null}

        <div className="toolbar-spacer" />
        <Segmented
          value={view}
          options={VIEW_OPTIONS}
          onChange={changeView}
          ariaLabel="图片浏览方式"
        />
      </div>

      <div className="wallpaper-browser-toolbar wallpaper-browser-toolbar--filters">
        <label className="check-chip" title="只显示适合当前主显示器比例和分辨率的图片">
          <input
            type="checkbox"
            checked={onlyRecommended}
            onChange={(event) => setOnlyRecommended(event.target.checked)}
          />
          <span>只看适合当前桌面</span>
        </label>
        <select
          className="select"
          value={orientation}
          onChange={(event) =>
            setOrientation(event.target.value as WallpaperOrientation)
          }
          aria-label="按图片方向筛选"
        >
          <option value="">全部方向</option>
          <option value="landscape">横屏</option>
          <option value="portrait">竖屏</option>
          <option value="square">方形</option>
        </select>
        <label
          className="check-chip"
          title={`只显示宽度至少 ${desktop.width}、高度至少 ${desktop.height} 的图片`}
        >
          <input
            type="checkbox"
            checked={fitResolution}
            onChange={(event) => setFitResolution(event.target.checked)}
          />
          <span>分辨率≥主显示器</span>
        </label>
        <select
          className="select"
          value={sort}
          onChange={(event) => setSort(event.target.value as WallpaperSort)}
          aria-label="排序方式"
        >
          {SORT_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        {sort === "random" ? (
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setSeed(`${Date.now()}-${Math.random()}`)}
          >
            <Shuffle size={14} /> 换一批
          </Button>
        ) : null}
        <Button
          variant={advancedOpen || advancedCount > 0 ? "primary" : "secondary"}
          size="sm"
          onClick={() => setAdvancedOpen((value) => !value)}
        >
          <SlidersHorizontal size={14} /> 更多筛选
          {advancedCount > 0 ? ` (${advancedCount})` : ""}
        </Button>
        <div className="toolbar-spacer" />
        {hasActiveFilters ? (
          <button type="button" className="text-link" onClick={resetFilters}>
            清除筛选
          </button>
        ) : null}
      </div>

      {advancedOpen ? (
        <div className="wallpaper-browser-toolbar wallpaper-browser-toolbar--advanced">
          {library && <>
            <select className="select" aria-label="下载时间" value={rules.download_days||0}
              title="按本机下载完成时间滚动计算，不含没有下载记录的导入文件"
              onChange={e=>setRules({...rules,download_days:Number(e.target.value)})}>
              <option value={0}>全部下载时间</option>
              {[1,7,30,90].map(n=><option key={n} value={n}>最近 {n} 天下载</option>)}
            </select>
            <select className="select" aria-label="AI 标记" value={rules.ai ?? ""}
              onChange={e=>setRules({...rules,ai:e.target.value})}>
              <option value="">全部 AI 标记</option><option value="ai">标记为 AI</option>
              <option value="human">标记为非 AI</option><option value="unknown">未标记</option>
            </select>
            <input className="input" style={{width:138}} aria-label="精确标签" placeholder="精确标签" value={rules.tag??""}
              onChange={e=>setRules({...rules,tag:e.target.value})}/>
            {(["min_width","min_height"] as const).map((field,i)=>
              <input key={field} type="number" min="0" max="99999" className="input" style={{width:116}}
                placeholder={i?"最小高度":"最小宽度"} aria-label={i?"最小高度":"最小宽度"}
                value={rules[field]||""} onChange={e=>setRules({...rules,[field]:Math.max(0,Math.min(99999,Number(e.target.value)))})}/>)}
          </>}
          <label className="check-chip">
            <input
              type="checkbox"
              checked={favoriteOnly}
              onChange={(event) => setFavoriteOnly(event.target.checked)}
            />
            <span>仅收藏</span>
          </label>
          <select
            className="select"
            value={seenFilter}
            onChange={(event) =>
              setSeenFilter(event.target.value as WallpaperSeenFilter)
            }
            aria-label="按观看状态筛选"
          >
            <option value="">观看状态：全部</option>
            <option value="unseen">未看过</option>
            <option value="seen">已看过</option>
          </select>
          <select
            className="select"
            value={hiddenFilter}
            onChange={(event) =>
              setHiddenFilter(event.target.value as WallpaperHiddenFilter)
            }
            aria-label="隐藏图片筛选"
          >
            <option value="exclude">隐藏图片：不显示</option>
            <option value="include">隐藏图片：包含</option>
            <option value="only">隐藏图片：只看隐藏</option>
          </select>
        </div>
      ) : null}

      <div className="wallpaper-browser-summary">
        <span>
          {loading ? (
            <Spinner className="wallpaper-browser-spinner" />
          ) : result && view === "collections" ? (
            <>
              <strong>{formatCount(collections.length)}</strong> 个合集 ·{" "}
              <strong>{formatCount(result.filtered_count)}</strong> 张图片
            </>
          ) : result ? (
            <>
              <strong>{formatCount(result.filtered_count)}</strong> 张图片
              {currentCollection
                ? ` · 合集「${currentCollection.title}」`
                : collectionLabel
                  ? ` · 合集「${collectionLabel}」`
                  : ""}
              {items.length > 0 ? ` · 已显示 ${formatCount(items.length)} 张` : ""}
            </>
          ) : null}
        </span>
        <div className="wallpaper-browser-summary-actions">
          {onlyRecommended ? (
            <Badge tone="success">
              已按 {desktop.width} × {desktop.height} 筛选
            </Badge>
          ) : null}
          {mode !== "pick" ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setViewsOpen(true);
                void loadViews();
              }}
            >
              <FolderOpen size={14} /> 智能合集
            </Button>
          ) : null}
          {mode === "library" && view === "images" ? (
            <Button
              variant={selectionMode ? "primary" : "ghost"}
              size="sm"
              onClick={() => {
                setSelectionMode((current) => !current);
                setSelectedPaths(new Set());
              }}
            >
              <ListChecks size={14} /> {selectionMode ? "退出批量" : "批量选择"}
            </Button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="inline-error wallpaper-browser-error">
          <CircleAlert size={16} />
          <span>{error}</span>
          <Button variant="secondary" size="sm" onClick={retry}>
            <RefreshCw size={14} /> 重试
          </Button>
        </div>
      ) : null}

      {!result && loading ? (
        <div className="loading-row">
          <Spinner /> 正在读取图片索引…
        </div>
      ) : null}

      {result && !error && view === "collections" && collections.length === 0 ? (
        <EmptyState
          icon={<ImageIcon size={28} />}
          title={hasActiveFilters ? "没有符合条件的合集" : "还没有可用于壁纸的图片"}
          description={
            hasActiveFilters
              ? "换一个关键词或清除筛选条件再试试。"
              : "下载或放入静态图片后，这里会按作者、日期和合集显示。"
          }
          action={
            hasActiveFilters ? (
              <Button variant="secondary" onClick={resetFilters}>
                清除筛选
              </Button>
            ) : undefined
          }
        />
      ) : null}

      {result && !error && view === "images" && items.length === 0 && !loading ? (
        <EmptyState
          icon={<ImageIcon size={28} />}
          title={hasActiveFilters ? "没有符合条件的图片" : "还没有可用于壁纸的图片"}
          description={
            hasActiveFilters
              ? "可以放宽分辨率、方向、收藏或观看状态筛选，或者换一个合集查看。"
              : "下载或放入静态图片后，这里会显示可设置为壁纸的图片。"
          }
          action={
            hasActiveFilters ? (
              <Button variant="secondary" onClick={resetFilters}>
                清除筛选
              </Button>
            ) : undefined
          }
        />
      ) : null}

      {result && view === "collections" && collections.length > 0 ? (
        <>
        {pages>1 && <div className="layout-controls" role="group" aria-label="合集分页">
          <button className="btn btn-secondary btn-sm" disabled={currentPage===1} onClick={()=>setCollectionPage(currentPage-1)}>上一页</button>
          <select className="select" aria-label="跳到合集页" value={currentPage} onChange={e=>setCollectionPage(Number(e.target.value))}>
            {Array.from({length:pages},(_,i)=><option key={i} value={i+1}>第 {i+1} 页 / 共 {pages} 页</option>)}
          </select>
          <button className="btn btn-secondary btn-sm" disabled={currentPage===pages} onClick={()=>setCollectionPage(currentPage+1)}>下一页</button>
        </div>}
        <div className="wallpaper-collection-grid">
          {collections.slice((currentPage-1)*60,currentPage*60).map((collection) => {
            const blurred = Boolean(
              settings?.r18_blur && collection.x_restrict > 0,
            );
            return (
              <article className="wallpaper-collection-card" key={collection.key}>
                <button
                  type="button"
                  className={classNames(
                    "wallpaper-collection-card__cover",
                    blurred && "is-blurred",
                  )}
                  onClick={() => openCollection(collection)}
                  title={`${collection.title}\n${collection.folder}`}
                  aria-label={`查看合集 ${collection.title}`}
                >
                  <SmartImage
                    src={collection.cover_thumb_url}
                    alt={collection.title}
                  />
                  <div className="wallpaper-collection-card__badges">
                    <Badge tone="default">{formatCount(collection.images)} 张</Badge>
                    <Badge tone={collection.recommended > 0 ? "success" : "default"}>
                      {formatCount(collection.recommended)} 张适合
                    </Badge>
                    {collection.x_restrict > 0 ? (
                      <Badge tone="r18">R-18</Badge>
                    ) : null}
                  </div>
                </button>
                <div className="wallpaper-collection-card__body">
                  <h3
                    className="wallpaper-collection-card__title"
                    title={collection.title}
                  >
                    {collection.title}
                  </h3>
                  <div className="wallpaper-collection-card__meta">
                    <span>{collection.author_name || "未知作者"}</span>
                    <span>{collection.date_local || "日期未知"}</span>
                  </div>
                  <div className="wallpaper-collection-card__actions">
                    <span>{formatCount(collection.images)} 张图片</span>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => openCollection(collection)}
                    >
                      查看图片
                    </Button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
        </>
      ) : null}

      {library && view === "images" && <div className="layout-controls">
        <button className="btn btn-secondary btn-sm" aria-pressed={layout.left}
          onClick={() => configure({left:!layout.left})}>分类栏</button>
        <button className="btn btn-secondary btn-sm" aria-pressed={layout.right}
          onClick={() => configure({right:!layout.right})}>详情栏</button>
        <Segmented value={layout.masonry ? "water" : "grid"} ariaLabel="图片布局"
          options={[{value:"grid",label:"网格"},{value:"water",label:"瀑布流"}]}
          onChange={value => configure({masonry:value === "water"})}/>
      </div>}
      {result && view === "images" && items.length > 0 ? (
        <>
          <div className={library ? "gallery-layout" : undefined}>
          {library && layout.left && <aside className="gallery-facets" aria-label="图库分类">
            <FolderTree source={source?.id??""} revision={refreshKey} selected={collectionKey}
              onChoose={key=>{resetFilters();changeCollection(key);}}/>
            <details open><summary>作者 · {authors.length}</summary>
              <button onClick={() => changeAuthor("")}>全部作者</button>
              {authors.slice(0,40).map(a => <button key={a.key} aria-pressed={a.key === authorKey} onClick={() => changeAuthor(a.key)}>{a.name} · {a.images}</button>)}
            </details>
            <details open><summary>合集 · {collections.length}</summary>
              <button onClick={() => changeCollection("")}>全部合集</button>
              {collections.slice(0,40).map(c => <button key={c.key} aria-pressed={c.key === collectionKey} onClick={() => changeCollection(c.key)}>{c.title}</button>)}
            </details>
            <details open><summary>标签</summary>
              {result.facets.tags?.map(t => <button key={t} onClick={() => {setRules({...rules,tag:t});setAdvancedOpen(true);}}>#{t}</button>)}
              {!result.facets.tags?.length && <span>暂无标签</span>}
            </details>
          </aside>}
          <div ref={windowed.grid} {...handlers} className={classNames("wallpaper-grid",library && layout.masonry && "masonry",largeGrid && "windowed")}
            style={library ? { "--tile":layout.size+"px",paddingTop:4+windowed.top,paddingBottom:4+windowed.bottom } as React.CSSProperties : undefined}>
            {items.slice(windowed.start,windowed.end).map((item, localIndex) => {
              const index=windowed.start+localIndex;
              const blurred = Boolean(settings?.r18_blur && item.x_restrict > 0);
              const isCurrent = Boolean(selectedPath && item.path === selectedPath);
              const isSelected = selectionMode
                ? selectedPaths.has(item.path)
                : isCurrent;
              return (
                <article
                  className={classNames(
                    "wallpaper-card",
                    isSelected && "is-selected",
                    selectionMode && "is-selectable",
                  )}
                  key={item.path} data-image-path={item.path}
                  onFocus={() => setDetailPath(item.path)}
                  onPointerDown={() => setDetailPath(item.path)}
                  onContextMenu={event => {
                    if (mode !== "library") return;
                    event.preventDefault();
                    const trigger = event.currentTarget.querySelector("button")!;
                    setMenu({item, x:event.clientX, y:event.clientY, trigger});
                  }}
                >
                  <button
                    type="button"
                    className={classNames(
                      "wallpaper-card__thumb",
                      blurred && "is-blurred",
                    )}
                    style={library && layout.masonry && item.width && item.height ? {aspectRatio:item.width+"/"+item.height} : undefined}
                    aria-haspopup={mode === "library" ? "menu" : undefined}
                    onKeyDown={event => {
                      if (mode !== "library" || event.nativeEvent.isComposing) return;
                      if (event.key === " " && !selectionMode) {
                        event.preventDefault(); openViewer(item,index); return;
                      }
                      if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
                        event.preventDefault();
                        const rect = event.currentTarget.getBoundingClientRect();
                        setMenu({item, x:rect.left+12, y:rect.top+16, trigger:event.currentTarget});
                      }
                    }}
                    onClick={e => {
                      if (library && (e.ctrlKey || e.shiftKey)) {
                        setSelectionMode(true);
                        const start = items.findIndex(i=>i.path===anchor.current);
                        if (e.shiftKey && start>=0) {
                          const range = items.slice(Math.min(start,index),Math.max(start,index)+1);
                          setSelectedPaths(prev=>new Set([...prev,...range.map(i=>i.path)]));
                        } else toggleSelect(item.path);
                      } else openViewer(item,index);
                    }}
                    title={
                      selectionMode
                        ? "点击选择图片"
                        : "查看大图（左右方向键翻图）"
                    }
                  >
                    <SmartImage src={library ? item.thumb_url.replace("max_size=420",
                      "max_size="+(layout.size<=200?320:layout.size<=280?480:720)) : item.thumb_url} alt={item.title} />
                    {selectionMode ? (
                      <span className="wallpaper-card__check">
                        {isSelected ? (
                          <CheckSquare size={22} />
                        ) : (
                          <Square size={22} />
                        )}
                      </span>
                    ) : null}
                    <div className="wallpaper-card__badges">
                      {item.suitability.recommended ? (
                        <Badge tone="success">推荐</Badge>
                      ) : null}
                      {item.x_restrict > 0 ? <Badge tone="r18">R-18</Badge> : null}
                      {isCurrent && !selectionMode ? (
                        <Badge tone="accent">当前背景</Badge>
                      ) : null}
                    </div>
                  </button>
                  <div className="wallpaper-card__body">
                    <h3 className="wallpaper-card__title" title={item.title}>
                      {item.title || "未命名合集"}
                    </h3>
                    <div className="wallpaper-card__meta">
                      <span>{item.author_name || "未知作者"}</span>
                      <span>{item.date_local || "日期未知"}</span>
                      <span>
                        {item.width} × {item.height}
                      </span>
                    </div>
                    <div
                      className="wallpaper-card__file"
                      title={item.file_name}
                    >
                      {item.file_name}
                    </div>
                    {item.tags.length > 0 ? (
                      <div className="wallpaper-card__tags">
                        {item.tags.slice(0, 3).map((tag) => (
                          <span className="wallpaper-card__tag" key={tag}>
                            {tag}
                          </span>
                        ))}
                        {item.tags.length > 3 ? (
                          <span className="wallpaper-card__tag">
                            +{item.tags.length - 3}
                          </span>
                        ) : null}
                      </div>
                    ) : null}
                    <div className="wallpaper-card__match">
                      <Monitor size={14} />
                      <span>{item.suitability.label}</span>
                    </div>
                    {mode === "library" ? (
                      <div className="wallpaper-card__manage">
                        <button
                          type="button"
                          className={classNames(
                            "wallpaper-icon-action",
                            item.favorite && "is-on",
                          )}
                          disabled={updating}
                          onClick={() => void updateFlag(item, "favorite")}
                          title={item.favorite ? "取消收藏" : "收藏"}
                          aria-label={item.favorite ? "取消收藏" : "收藏"}
                        >
                          <Star
                            size={15}
                            fill={item.favorite ? "currentColor" : "none"}
                          />
                        </button>
                        <button
                          type="button"
                          className={classNames(
                            "wallpaper-icon-action",
                            item.seen && "is-on",
                          )}
                          disabled={updating}
                          onClick={() => void updateFlag(item, "seen")}
                          title={item.seen ? "标记为未看" : "标记为已看"}
                          aria-label={item.seen ? "标记为未看" : "标记为已看"}
                        >
                          <Eye size={15} />
                        </button>
                        <button
                          type="button"
                          className={classNames(
                            "wallpaper-icon-action",
                            item.hidden && "is-on",
                          )}
                          disabled={updating}
                          onClick={() => void updateFlag(item, "hidden")}
                          title={item.hidden ? "取消隐藏" : "隐藏图片"}
                          aria-label={item.hidden ? "取消隐藏" : "隐藏图片"}
                        >
                          <EyeOff size={15} />
                        </button>
                        <button
                          type="button"
                          className="wallpaper-icon-action"
                          disabled={updating}
                          onClick={() => openInfo(item)}
                          title="编辑标签和备注"
                          aria-label="编辑标签和备注"
                        >
                          <Tag size={15} />
                        </button>
                      </div>
                    ) : (
                      <div className="wallpaper-card__actions">
                        {onPick ? (
                          <Button
                            variant="primary"
                            size="sm"
                            onClick={() => onPick(item)}
                          >
                            {mode === "desktop" ? "设为桌面壁纸" : "应用为背景"}
                          </Button>
                        ) : null}
                      </div>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
          {library && layout.right && detail && <aside className="gallery-detail" aria-label="图片详情">
            <strong>{detail.title || detail.file_name}</strong>
            <span>{detail.author_name || "未知作者"} · {detail.width} × {detail.height}</span>
            <span>{detail.source === "library" ? "下载作品" : "本机目录"}</span>
            <span>{detail.path}</span>
            {detail.work_id > 0 && <span>作品 ID {detail.work_id}</span>}
            <span>{detail.tags.map(tag => "#"+tag).join(" ") || "暂无标签"}</span>
            <p>{detail.note || "暂无备注"}</p>
            <button className="text-link" onClick={() => openInfo(detail)}>编辑标签和备注</button>
          </aside>}
          </div>
          {result.has_more ? (
            <div className="wallpaper-load-more">
              <Button
                variant="secondary"
                loading={loadingMore}
                onClick={() => void loadMore()}
              >
                加载更多（剩余{" "}
                {formatCount(
                  Math.max(0, result.filtered_count - items.length),
                )}{" "}
                张）
              </Button>
            </div>
          ) : null}
        </>
      ) : null}

      {result && view === "images" && items.length > 0 && !result.has_more ? (
        <div className="wallpaper-load-more wallpaper-load-more--done">
          已显示全部 {formatCount(items.length)} 张
        </div>
      ) : null}

      {library && view==="images" && !selectionMode && <div className="size-dock">
        <label>缩略图 <input type="range" min="180" max="360" step="20" value={layout.size}
          aria-label="缩略图宽度" onChange={e => configure({size:Number(e.target.value)})}/> {layout.size} px</label>
      </div>}
      {box && <div className="selection-rect" style={{left:box.x,top:box.y,width:box.width,height:box.height}}/>}
      {!!undoToken && !selectionMode && <div className="media-selection-bar" role="status">
        已更新图片信息
        <button className="text-link" disabled={updating} onClick={()=>void batchUpdate({},undoToken)}>撤销上次批量操作</button>
        <button onClick={()=>setUndoToken("")}>关闭</button>
      </div>}
      {selectionMode && mode === "library" ? (
        <div className="media-selection-bar">
          <span>
            已选 <strong>{selectedPaths.size}</strong> 张
            {outside>0 && <>含 {outside} 张未显示
              <button className="text-link" onClick={()=>setSelectedPaths(new Set(visibleSelections.map(i=>i.path)))}>只保留可见</button></>}
            <Button
              variant="ghost"
              size="sm"
              onClick={() =>
                setSelectedPaths(new Set(items.map((item) => item.path)))
              }
            >
              全选已显示
            </Button>
          </span>
          <div className="media-selection-actions">
            <input className="input" style={{width:115}} value={batchTag} maxLength={32} placeholder="追加标签" aria-label="追加标签"
              onChange={e=>setBatchTag(e.target.value)}/>
            <Button variant="secondary" size="sm" disabled={!selectedPaths.size || !batchTag.trim() || updating}
              onClick={()=>void batchUpdate({tags:batchTag})}>添加标签</Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={!selectedPaths.size || updating}
              onClick={() => void batchUpdate({ favorite: true })}
            >
              <Star size={14} /> 收藏
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={!selectedPaths.size || updating}
              onClick={() => void batchUpdate({ favorite: false })}
            >
              取消收藏
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={!selectedPaths.size || updating}
              onClick={() => void batchUpdate({ seen: true })}
            >
              <Eye size={14} /> 标记已看
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={!selectedPaths.size || updating}
              onClick={() => void batchUpdate({ hidden: true })}
            >
              <EyeOff size={14} /> 隐藏
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setSelectionMode(false);
                setSelectedPaths(new Set());
              }}
            >
              退出批量
            </Button>
          </div>
        </div>
      ) : null}

      {menu && <ImageMenu batch={selectionMode && selectedPaths.has(menu.item.path) && !updating ?
        {count:selectedPaths.size, apply:key=>void batchUpdate({[key]:true})}:undefined} root={root} target={menu} close={() => setMenu(null)}
        favorite={() => void updateFlag(menu.item, "favorite")} />}
      {viewerIndex !== null && items[viewerIndex] ? (
        <WallpaperViewer source={source}
          items={items}
          index={viewerIndex}
          mode={mode}
          hasMore={Boolean(result?.has_more) && view === "images"}
          loadingMore={loadingMore}
          onIndexChange={setViewerIndex}
          onFavorite={library ? item=>updateFlag(item,"favorite") : undefined}
          onClose={path => {
            setDetailPath(path);
            requestAnimationFrame(()=>{
              const card=Array.from(document.querySelectorAll<HTMLElement>("[data-image-path]")).find(el=>el.dataset.imagePath===path);
              card?.querySelector("button")?.focus({preventScroll:true});
              card?.scrollIntoView({block:"nearest"});
            });
            setViewerIndex(null);
            setItems(all=>all.filter(itemMatchesCurrentFlags));
          }}
          onPick={
            mode === "library"
              ? undefined
              : (item) => {
                  setViewerIndex(null);
                  onPick?.(item);
                }
          }
          onLoadMore={() => void loadMore()}
        />
      ) : null}

      <Modal
        open={viewsOpen}
        onClose={() => setViewsOpen(false)}
        className="saved-views-modal"
        ariaLabel="保存的筛选视图"
      >
        <div className="modal-head">
          <div>
            <h2>智能合集 · 已保存的筛选视图</h2>
            <p>只保存规则，不复制图片。每次打开按当前来源的最新索引重新筛选。</p>
          </div>
          <button
            type="button"
            className="icon-btn modal-close"
            aria-label="关闭"
            onClick={() => setViewsOpen(false)}
          >
            <X size={18} />
          </button>
        </div>
        <div className="saved-views-body">
          {viewsLoading ? (
            <div className="loading-row">
              <Spinner /> 正在读取视图…
            </div>
          ) : views.length === 0 ? (
            <div className="saved-views-empty">还没有保存过筛选视图。</div>
          ) : (
            <div className="saved-views-list">
              {views.map((saved) => (
                <div className="saved-view-row" key={saved.id}>
                  <div>
                    <strong>{saved.name}</strong>
                    <span>
                      {saved.filters.q
                        ? `关键词：${saved.filters.q}`
                        : "按保存时的筛选条件"}
                    </span>
                  </div>
                  <div className="saved-view-actions">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => applySavedView(saved)}
                    >
                      应用
                    </Button>
                    <button
                      type="button"
                      className="icon-btn"
                      aria-label={`删除视图 ${saved.name}`}
                      title="删除视图"
                      onClick={() => void deleteView(saved.id)}
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
          <div className="saved-view-save">
            <input
              className="input"
              value={viewName}
              onChange={(event) => setViewName(event.target.value)}
              placeholder="新视图名称"
              maxLength={60}
              aria-label="新视图名称"
            />
            <Button
              variant="primary"
              loading={viewSaving}
              disabled={!viewName.trim()}
              onClick={() => void saveView()}
            >
              <Save size={14} /> 保存当前筛选
            </Button>
          </div>
        </div>
      </Modal>

      <Modal
        open={editingItem !== null}
        onClose={() => {
          if (!infoSaving) setEditingItem(null);
        }}
        className="media-info-modal"
        ariaLabel="编辑图片标签和备注"
      >
        {editingItem ? (
          <>
            <div className="modal-head">
              <div>
                <h2>标签与备注</h2>
                <p title={editingItem.file_name}>
                  {editingItem.title || editingItem.file_name}
                </p>
              </div>
              <button
                type="button"
                className="icon-btn modal-close"
                aria-label="关闭"
                onClick={() => setEditingItem(null)}
                disabled={infoSaving}
              >
                <X size={18} />
              </button>
            </div>
            <div className="media-info-body">
              <label>
                <span>标签（用逗号分隔，最多 20 个）</span>
                <input
                  className="input"
                  value={tagDraft}
                  onChange={(event) => setTagDraft(event.target.value)}
                  placeholder="例如：卡芙卡，夜景，横屏"
                />
              </label>
              <label>
                <span>备注</span>
                <textarea
                  className="input media-info-note"
                  value={noteDraft}
                  onChange={(event) => setNoteDraft(event.target.value)}
                  placeholder="记录这张图片的用途或印象"
                  rows={4}
                  maxLength={500}
                />
              </label>
              <div className="media-info-actions">
                <Button
                  variant="secondary"
                  onClick={() => setEditingItem(null)}
                  disabled={infoSaving}
                >
                  取消
                </Button>
                <Button
                  variant="primary"
                  loading={infoSaving}
                  onClick={() => void saveInfo()}
                >
                  保存
                </Button>
              </div>
            </div>
          </>
        ) : null}
      </Modal>
    </div>
  );
}
