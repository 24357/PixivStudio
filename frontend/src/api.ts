import type {
  AuthStatus,
  AuthorResponse,
  BookmarkResponse,
  CacheInfo,
  DownloadBatchResponse,
  DownloadResult,
  FeedResponse,
  FollowingResponse,
  GlobalSearchResponse,
  Job,
  LibraryResponse,
  MediaUpdatePayload,
  NetworkStatus,
  LoginState,
  PageResponse,
  PrivacyStatus,
  RankingCapabilities,
  RankingResponse,
  SearchResponse,
  Settings,
  SettingsResponse,
  UgoiraLibraryResponse,
  WallpaperBrowseParams,
  WallpaperCandidates,
  WallpaperImage,
  WallpaperOverview,
  WallpaperSavedView,
  WallpaperSavedViewFilters,
  WallpaperStyle,
  WorkDetail,
} from "./types";

const API_BASE = "/api/v1";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status = 0, code = "error") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, options);
  } catch (error) {
    throw new ApiError("无法连接到本地服务，请确认应用仍在运行", 0, "network_error");
  }
  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!response.ok) {
    const payload = (data ?? {}) as { detail?: string; code?: string };
    throw new ApiError(
      payload.detail || `请求失败（HTTP ${response.status}）`,
      response.status,
      payload.code || "error",
    );
  }
  return data as T;
}

function jsonBody(value: unknown): RequestInit {
  return {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(value),
  };
}

function postJson(value: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(value),
  };
}

export function imageUrl(url: string): string {
  if (!url) return "";
  return `${API_BASE}/image?url=${encodeURIComponent(url)}`;
}

export async function getAuthStatus(force = false, signal?: AbortSignal): Promise<AuthStatus> {
  return request<AuthStatus>(`/auth/status?force=${force ? "true" : "false"}`, { signal });
}

export async function startEdgeLogin(): Promise<{ login: LoginState }> {
  return request<{ login: LoginState }>("/auth/login/start", { method: "POST" });
}

export async function cancelEdgeLogin(): Promise<{ login: LoginState }> {
  return request<{ login: LoginState }>("/auth/login/cancel", { method: "POST" });
}

export async function logout(): Promise<AuthStatus> {
  return request<AuthStatus>("/auth/logout", { method: "POST" });
}

export async function resolveAuthor(input: string): Promise<{ author_id: number; input_type: string; work_id?: number }> {
  return request("/authors/resolve", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ input }),
  });
}

export async function getAuthor(
  authorId: number,
  refresh = false,
  signal?: AbortSignal,
): Promise<AuthorResponse> {
  return request<AuthorResponse>(
    `/authors/${authorId}?refresh=${refresh ? "true" : "false"}`,
    { signal },
  );
}

export async function getWorkDetail(workId: number, signal?: AbortSignal): Promise<WorkDetail> {
  return request<WorkDetail>(`/works/${workId}`, { signal });
}

export async function getWorkPages(workId: number, signal?: AbortSignal): Promise<PageResponse> {
  return request<PageResponse>(`/works/${workId}/pages`, { signal });
}

export async function createDownload(workId: number): Promise<DownloadResult> {
  return request<DownloadResult>("/downloads", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ work_id: workId }),
  });
}

export async function getDownloads(
  signal?: AbortSignal,
): Promise<{ jobs: Job[]; queue_paused: boolean }> {
  return request<{ jobs: Job[]; queue_paused: boolean }>("/downloads", { signal });
}

export async function retryDownload(jobId: string): Promise<{ job: Job }> {
  return request<{ job: Job }>(`/downloads/${jobId}/retry`, { method: "POST" });
}

export async function batchDownload(workIds: number[]): Promise<DownloadBatchResponse> {
  return request<DownloadBatchResponse>("/downloads/batch", postJson({ work_ids: workIds, staged: true }));
}

export async function pauseAllDownloads(): Promise<{ queue_paused: boolean }> {
  return request<{ queue_paused: boolean }>("/downloads/queue/pause", { method: "POST" });
}

export async function resumeAllDownloads(): Promise<{ queue_paused: boolean }> {
  return request<{ queue_paused: boolean }>("/downloads/queue/resume", { method: "POST" });
}

export async function pauseDownload(jobId: string): Promise<{ job: Job }> {
  return request<{ job: Job }>(`/downloads/${jobId}/pause`, { method: "POST" });
}

export async function resumeDownload(jobId: string): Promise<{ job: Job }> {
  return request<{ job: Job }>(`/downloads/${jobId}/resume`, { method: "POST" });
}

export async function cancelDownload(jobId: string): Promise<{ job: Job }> {
  return request<{ job: Job }>(`/downloads/${jobId}/cancel`, { method: "POST" });
}

export async function moveDownload(jobId: string, direction: "up" | "down"): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>(`/downloads/${jobId}/move`, postJson({ direction }));
}

export async function getLibrary(signal?: AbortSignal): Promise<LibraryResponse> {
  return request<LibraryResponse>("/library", { signal });
}

export async function getFollowing(
  refresh = false,
  signal?: AbortSignal,
): Promise<FollowingResponse> {
  return request<FollowingResponse>(
    `/following?refresh=${refresh ? "true" : "false"}`,
    { signal },
  );
}

export interface RankingQuery {
  period: string;
  content: string;
  special: string;
  r18: boolean;
  page: number;
  date?: string;
  refresh?: boolean;
}

export async function getRankings(
  query: RankingQuery,
  signal?: AbortSignal,
): Promise<RankingResponse> {
  const params = new URLSearchParams({
    period: query.period,
    content: query.content,
    special: query.special,
    r18: query.r18 ? "true" : "false",
    page: String(query.page),
    refresh: query.refresh ? "true" : "false",
  });
  if (query.date) params.set("date", query.date);
  return request<RankingResponse>(`/rankings?${params.toString()}`, { signal });
}

export async function getRankingCapabilities(signal?: AbortSignal): Promise<RankingCapabilities> {
  return request<RankingCapabilities>("/rankings/capabilities", { signal });
}

export interface SearchQuery {
  q: string;
  page: number;
  order: string;
  mode: string;
  search_mode: string;
}

export async function searchWorks(query: SearchQuery, signal?: AbortSignal): Promise<SearchResponse> {
  const params = new URLSearchParams({
    q: query.q,
    page: String(query.page),
    order: query.order,
    mode: query.mode,
    search_mode: query.search_mode,
  });
  return request<SearchResponse>(`/search?${params.toString()}`, { signal });
}

export async function getBookmarks(
  tag = "",
  page = 1,
  signal?: AbortSignal,
): Promise<BookmarkResponse> {
  const params = new URLSearchParams({ tag, page: String(page) });
  return request<BookmarkResponse>(`/bookmarks?${params.toString()}`, { signal });
}

export async function getFeed(
  refresh = false,
  signal?: AbortSignal,
): Promise<FeedResponse> {
  return request<FeedResponse>(`/feed?refresh=${refresh ? "true" : "false"}`, { signal });
}

export async function getFeedUnread(signal?: AbortSignal): Promise<{ unread: number; account_id: number }> {
  return request<{ unread: number; account_id: number }>("/feed/unread", { signal });
}

export async function markFeedRead(workIds?: number[]): Promise<{ marked: number; unread: number }> {
  return request<{ marked: number; unread: number }>(
    "/feed/read",
    postJson({ work_ids: workIds ?? null }),
  );
}

export async function getSettings(signal?: AbortSignal): Promise<SettingsResponse> {
  return request<SettingsResponse>("/settings", { signal });
}

export async function updateSettings(patch: Partial<Settings>): Promise<SettingsResponse> {
  return request<SettingsResponse>("/settings", jsonBody(patch));
}

export async function getNetworkStatus(signal?: AbortSignal): Promise<NetworkStatus> {
  return request<NetworkStatus>("/network/status", { signal });
}

export async function refreshNetwork(): Promise<NetworkStatus> {
  return request<NetworkStatus>("/network/refresh", { method: "POST" });
}

export function localImageUrl(path: string, maxSize?: number): string {
  const params = new URLSearchParams({ path });
  if (maxSize) params.set("max_size", String(maxSize));
  return `/api/v1/library/image?${params.toString()}`;
}

export async function getWallpaperOverview(
  refresh = false,
  signal?: AbortSignal, gallery="",
): Promise<WallpaperOverview> {
  return request<WallpaperOverview>(
    `/wallpaper/overview?gallery=${encodeURIComponent(gallery)}&refresh=${refresh ? "true" : "false"}`,
    { signal },
  );
}

export async function getWallpaperCandidates(
  params: WallpaperBrowseParams = {},
  signal?: AbortSignal,
): Promise<WallpaperCandidates> {
  const query = new URLSearchParams();
  if (params.ai) query.set("ai",params.ai);
  if (params.tag) query.set("tag",params.tag);
  if (params.gallery) query.set("gallery",params.gallery);
  if (params.refresh) query.set("refresh", "true");
  if (params.q) query.set("q", params.q);
  if (params.author) query.set("author", params.author);
  if (params.date) query.set("date", params.date);
  if (params.collection) query.set("collection", params.collection);
  if (params.recommended) query.set("recommended", "true");
  if (params.orientation) query.set("orientation", params.orientation);
  if (params.download_days) query.set("download_days",String(params.download_days));
  if (params.min_width) query.set("min_width", String(params.min_width));
  if (params.min_height) query.set("min_height", String(params.min_height));
  if (params.source) query.set("source", params.source);
  if (params.favorite) query.set("favorite", "true");
  if (params.seen) query.set("seen", params.seen);
  if (params.hidden && params.hidden !== "exclude") {
    query.set("hidden", params.hidden);
  }
  if (params.sort) query.set("sort", params.sort);
  if (params.seed) query.set("seed", params.seed);
  query.set("page", String(params.page ?? 1));
  query.set("page_size", String(params.page_size ?? 60));
  return request<WallpaperCandidates>(
    `/wallpaper/candidates?${query.toString()}`,
    { signal },
  );
}

export async function updateMedia(
  payload: MediaUpdatePayload,
  signal?: AbortSignal, gallery="",
): Promise<{ updated: number; items: WallpaperImage[] }> {
  return request<{ updated: number; items: WallpaperImage[] }>(
    "/media/update?gallery="+encodeURIComponent(gallery),
    { ...postJson(payload), signal },
  );
}

export async function getGlobalSearch(
  q: string,
  signal?: AbortSignal,
): Promise<GlobalSearchResponse> {
  const params = new URLSearchParams({ q });
  return request<GlobalSearchResponse>(`/search/global?${params.toString()}`, {
    signal,
  });
}

export async function getSavedViews(
  signal?: AbortSignal,
): Promise<{ views: WallpaperSavedView[] }> {
  return request<{ views: WallpaperSavedView[] }>("/media/views", { signal });
}

export async function createSavedView(
  name: string,
  filters: WallpaperSavedViewFilters,
): Promise<{ view: WallpaperSavedView }> {
  return request<{ view: WallpaperSavedView }>(
    "/media/views",
    postJson({ name, filters }),
  );
}

export async function deleteSavedView(viewId: number): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>(`/media/views/${viewId}`, { method: "DELETE" });
}

export async function getPrivacyStatus(signal?: AbortSignal): Promise<PrivacyStatus> {
  return request<PrivacyStatus>("/privacy/status", { signal });
}

export async function verifyPrivacyPin(pin: string): Promise<{ ok: boolean; pin_set: boolean }> {
  return request<{ ok: boolean; pin_set: boolean }>("/privacy/verify", postJson({ pin }));
}

export async function setPrivacyPin(
  pin: string,
  currentPin = "",
): Promise<{ ok: boolean; pin_set: boolean; settings: Settings }> {
  return request<{ ok: boolean; pin_set: boolean; settings: Settings }>(
    "/privacy/pin",
    postJson({ pin, current_pin: currentPin }),
  );
}

export async function removePrivacyPin(
  currentPin: string,
): Promise<{ ok: boolean; pin_set: boolean; settings: Settings }> {
  return request<{ ok: boolean; pin_set: boolean; settings: Settings }>(
    "/privacy/remove",
    postJson({ current_pin: currentPin }),
  );
}

export async function setDesktopWallpaper(
  path: string,
  style: WallpaperStyle,
): Promise<{ ok: boolean; style: WallpaperStyle; style_label: string }> {
  return request<{ ok: boolean; style: WallpaperStyle; style_label: string }>(
    "/wallpaper/set",
    postJson({ path, style }),
  );
}

export async function getUgoiraLibrary(
  signal?: AbortSignal,
): Promise<UgoiraLibraryResponse> {
  return request<UgoiraLibraryResponse>("/ugoira/library", { signal });
}

export async function selectFolder(initial: string): Promise<{ path: string | null }> {
  return request<{ path: string | null }>("/system/select-folder", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ initial }),
  });
}

export async function openFolder(path: string): Promise<{ opened: boolean }> {
  return request<{ opened: boolean }>("/system/open-folder", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path }),
  });
}

export async function openUrl(url: string): Promise<{ opened: boolean }> {
  return request<{ opened: boolean }>("/system/open-url", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });
}

export async function getCacheInfo(): Promise<CacheInfo> {
  return request<CacheInfo>("/system/cache");
}

export async function clearCache(): Promise<CacheInfo> {
  return request<CacheInfo>("/system/cache/clear", { method: "POST" });
}

let viewedHistory:string[]=[];
let lastViewed = { root: "", path: "" };
export function rememberViewed(root: string, path: string) {
  viewedHistory=[path,...(root===lastViewed.root?viewedHistory.filter(p=>p!==path):[])].slice(0,5);
  lastViewed = { root, path };
}

export interface Dashboard {
  downloads?: string[]; indexed?: string[]; viewed_paths?: string[]; feed_cards?: {title:string;url:string}[];
  recent: string[]; viewed: string; failed: number;
  works: number; images: number; bytes: number; measured: number; active: number; online: boolean;
}
export function getDashboard(root: string | undefined, signal: AbortSignal) {
  return request<Dashboard>("/media/dashboard", { ...postJson({ previews:true,history:lastViewed.root===root?viewedHistory:[], viewed: lastViewed.root === root ? lastViewed.path : "" }), signal });
}

let layoutSave = Promise.resolve();
export function saveLayout(value: import("./types").GalleryLayout) {
  layoutSave = layoutSave.catch(() => undefined).then(() => request<void>("/media/layout", postJson(value)));
  return layoutSave;
}

export function batchMedia(root: string, paths: string[], field: string, value: string | boolean, token: string, gallery="") {
  return request<{updated:number;items:WallpaperImage[];undo:string}>("/media/batch?gallery="+encodeURIComponent(gallery),
    postJson({root,paths,field,value,token}));
}

export function readingPages(path: string, gallery="") {
  return request<{items:WallpaperImage[]}>("/media/pages?gallery="+encodeURIComponent(gallery),postJson({path}));
}

export type GallerySource = {id:string;path:string;online:boolean;paused:boolean};
export function gallerySources(action="",id="") {
  return request<{sources:GallerySource[];added?:string}>("/media/sources",action ? postJson({action,id}) : {});
}

type Compared = Pick<WallpaperImage,"path"|"width"|"height"|"bytes"|"thumb_url">;
export type Pair = {exact:boolean; a:Compared; b:Compared};
export function compareGallery(gallery:string,token:string,cancel=false) {
  return request<{token:string;offset:number;total:number;errors:number;pairs:Pair[]}>(
    "/media/duplicates?gallery="+encodeURIComponent(gallery),postJson({token,cancel}));
}

export function pendingDownloads(action:"list"|"stage"|"discard"="list",ids:number[]=[]){
  return request<{ids:number[]}>("/downloads/pending/"+action, action==="list"?{}:postJson({work_ids:ids}));
}

export function changeFeedState(account_id:number,work_id:number,state:string){
  return request<{unread:number}>("/feed/state",postJson({account_id,work_id,state}));
}

export type AuthorRule={enabled:boolean;ignore:string[];skip_ai:boolean;ugoira:boolean};
export function authorRule(account_id:number,author_id:number,action:string,rule?:AuthorRule){
  return request<{rule:AuthorRule|null;matches:number[];sample:number;enabled:boolean}>("/feed/rule",
    postJson({account_id,author_id,action,...rule}));
}

export interface RestoreSummary {
  roots:string[];targets:Record<string,string>;destinations:string[];changes:number;
  missing:number;conflicts:number;views:number;jobs:number;rules:number;skipped:number;
}
export const saveBackup=()=>request<{path:string}>("/media/backup/export",postJson({}));
export function restoreBackup(text:string,mapping:Record<string,string>,apply=false){
  return request<RestoreSummary>("/media/backup/restore",postJson({text,mapping,apply}));
}

export type HealthReport={cache:{bytes:number;files:number};results:{root:string;state:string;
  groups:Record<string,{count:number;examples:string[]}>}[]};
export const checkLibrary=()=>request<HealthReport>("/media/health",postJson({}));

export function cancelGalleryScan(gallery=""){
  return request<{cancelled:boolean}>("/wallpaper/cancel?gallery="+encodeURIComponent(gallery),postJson({}));
}

export type Display={id:string;width:number;height:number};
export type RotationStatus={devices?:Display[];styles?:Record<string,string>;restore_exit?:boolean;
  protected?:boolean;presenting?:boolean;pending?:string[];paused:boolean;restore:boolean;history:string[];message:string;
  session_guard?:boolean;session_ready?:boolean;sources?:Record<string,number>;previews?:Record<string,string>;remaining:number;count:number;preview?:string};
export function rotation(action="",options={}){
  return request<RotationStatus>("/wallpaper/rotation",action?postJson({...options,action}):{});
}

export const indexFolders=(gallery:string)=>request<string[]>("/media/folders?gallery="+encodeURIComponent(gallery));

export type PatrolState={days:number;threshold:number;report:HealthReport|null;busy:boolean;last:number;error:string};
export const patrol=(options?:{days:number;threshold:number})=>request<PatrolState>("/media/patrol",options?postJson(options):{});
export interface UpdateInfo {
  latest_version: string | null;
  available: boolean;
  skipped: boolean;
  compatible?: boolean;
  install_supported: boolean;
  notes: string;
  checked_at_iso: string;
  size: number;
  error: string | null;
  download: {
    state: "idle" | "downloading" | "ready" | "error";
    version: string | null;
    percent: number;
    message: string;
  };
}

export const updateApi = {
  state: () => request<UpdateInfo>("/update/state"),
  check: (force = false) => request<UpdateInfo>("/update/check?force=" + force),
  download: () => request<UpdateInfo>("/update/download", { method: "POST" }),
  install: () => request<{ started: boolean }>("/update/install", { method: "POST" }),
  skip: (version: string) => request<UpdateInfo>("/update/skip", postJson({ version })),
  clearSkip: () => request<UpdateInfo>("/update/skip/clear", { method: "POST" }),
};
