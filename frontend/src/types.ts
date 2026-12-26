export type ThemePreference = "light" | "dark" | "system";
export type R18Filter = "all" | "r18" | "safe";
export type SortMode = "newest" | "oldest" | "pages_desc" | "pages_asc";
export type CloseBehavior = "ask" | "tray" | "exit";
export type ProxyMode = "auto" | "direct" | "manual";

export interface LoginState {
  state: "idle" | "waiting" | "success" | "failed" | "cancelled";
  error: string | null;
  message: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface UserInfo {
  id: string;
  pixiv_id: string;
  name: string;
  profile_img: string;
  profile_img_big: string;
  premium: boolean;
  x_restrict: number;
  hide_ai_works: boolean;
  is_sensitive_viewable: boolean;
}

export interface AuthStatus {
  logged_in: boolean;
  user: UserInfo | null;
  warning: string | null;
  login: LoginState;
}

export interface RecentAuthor {
  id: number;
  name: string;
}

export interface Settings {
  library_root: string;
  author_subfolder: boolean;
  work_folder_template: string;
  image_concurrency: number;
  max_parallel_jobs: number;
  theme: ThemePreference;
  font_size: "small" | "standard" | "large";
  auto_check_updates: boolean;
  r18_blur: boolean;
  close_behavior: CloseBehavior;
  notifications_enabled: boolean;
  feed_refresh_minutes: number;
  proxy_mode: ProxyMode;
  proxy_url: string;
  app_wallpaper: string;
  sidebar_wallpaper: string;
  auto_download_enabled: boolean;
  auto_download_scope: "all" | "selected";
  auto_download_authors: number[];
  auto_download_r18: "all" | "r18" | "safe";
  auto_download_skip_ai: boolean;
  auto_download_include_ugoira: boolean;
  privacy_lock: boolean;
  privacy_pin_set: boolean;
  recent_authors: RecentAuthor[];
  last_author_id: number | null;
}

export interface SettingsMeta {
  defaults: Settings;
  tokens: string[];
  max_image_concurrency: number;
  max_parallel_jobs: number;
  app_version: string;
  data_dir: string;
  library_root_exists: boolean;
}

export interface NetworkStatus {
  mode: ProxyMode;
  mode_label: string;
  active_proxy: string | null;
  source: "system" | "environment" | "manual" | "direct";
  source_label: string;
  proxy_reachable: boolean | null;
  pixiv_reachable: boolean | null;
  checked_at: string | null;
  pixiv_checked_at: string | null;
  system_proxy_enabled: boolean;
  system_proxy_url: string | null;
  system_proxy_configured: boolean;
  environment_proxy_url: string | null;
  manual_proxy_url: string | null;
  auto_config_url: string | null;
  message: string;
}

export type WallpaperStyle = "fill" | "fit" | "stretch" | "center" | "tile" | "span";

export interface WallpaperSuitability {
  code: string;
  label: string;
  recommended: boolean;
  recommended_style: WallpaperStyle;
  aspect_delta: number;
  cover_scale: number;
  fit_scale: number;
  will_crop: boolean;
  needs_upscale: boolean;
  will_distort_if_stretched: boolean;
}

export interface WallpaperImage {
  gallery_id?: string;
  gallery_label?: string;
  path: string;
  url: string;
  thumb_url: string;
  source: "library" | "download_root";
  file_name: string;
  folder: string;
  collection_key: string;
  work_id: number;
  title: string;
  author_id: number;
  author_name: string;
  author_key: string;
  date_local: string;
  x_restrict: number;
  width: number;
  height: number;
  bytes: number;
  favorite: boolean;
  seen: boolean;
  hidden: boolean;
  tags: string[];
  note: string;
  suitability: WallpaperSuitability;
}

export interface WallpaperDesktop {
  width: number;
  height: number;
  aspect_ratio: number;
  aspect_label: string;
}

export interface WallpaperAuthorFacet {
  key: string;
  id: number;
  name: string;
  images: number;
  collections: number;
}

export interface WallpaperDateFacet {
  date: string;
  images: number;
  collections: number;
}

export interface WallpaperCollection {
  key: string;
  folder: string;
  title: string;
  work_id: number;
  author_id: number;
  author_key: string;
  author_name: string;
  date_local: string;
  x_restrict: number;
  images: number;
  recommended: number;
  cover_path: string;
  cover_thumb_url: string;
  max_pixels: number;
}

export interface WallpaperCandidates {
  desktop: WallpaperDesktop;
  items: WallpaperImage[];
  total_count: number;
  recommended_count: number;
  filtered_count: number;
  page: number;
  page_size: number;
  has_more: boolean;
  scanned_at: string;
  facets: {
    tags?: string[];
    authors: WallpaperAuthorFacet[];
    dates: WallpaperDateFacet[];
    collections: WallpaperCollection[];
  };
}

export interface GalleryLayout {
  size: number; masonry: boolean; left: boolean; right: boolean; images: boolean;
}

export interface WallpaperOverview {
  unreadable?: number;
  layout?: GalleryLayout | null;
  desktop: WallpaperDesktop;
  total_count: number;
  recommended_count: number;
  authors_count: number;
  dates_count: number;
  collections_count: number;
  favorite_count: number;
  seen_count: number;
  hidden_count: number;
  scanned_at: string;
}

export type WallpaperSort = "recommended" | "newest" | "oldest" | "resolution" | "random";
export type WallpaperOrientation = "" | "landscape" | "portrait" | "square";
export type WallpaperSeenFilter = "" | "seen" | "unseen";
export type WallpaperHiddenFilter = "exclude" | "include" | "only";

export interface WallpaperBrowseParams {
  download_days?:number;
  tag?:string; ai?:string;
  gallery?:string;
  refresh?: boolean;
  q?: string;
  author?: string;
  date?: string;
  collection?: string;
  recommended?: boolean;
  orientation?: WallpaperOrientation;
  min_width?: number;
  min_height?: number;
  source?: string;
  favorite?: boolean;
  seen?: WallpaperSeenFilter;
  hidden?: WallpaperHiddenFilter;
  sort?: WallpaperSort;
  seed?: string;
  page?: number;
  page_size?: number;
}

export interface WallpaperSavedViewFilters {
  download_days?:number;
  tag?:string; ai?:string; min_width?:number; min_height?:number;
  view?: "collections" | "images";
  q?: string;
  author?: string;
  date?: string;
  collection?: string;
  recommended?: boolean;
  orientation?: WallpaperOrientation;
  fitResolution?: boolean;
  favorite?: boolean;
  seen?: WallpaperSeenFilter;
  hidden?: WallpaperHiddenFilter;
  sort?: WallpaperSort;
  seed?: string;
}

export interface WallpaperSavedView {
  id: number;
  name: string;
  filters: WallpaperSavedViewFilters;
  created_at: string;
  updated_at: string;
}

export interface MediaUpdatePayload {
  paths: string[];
  favorite?: boolean;
  seen?: boolean;
  hidden?: boolean;
  tags?: string[];
  note?: string;
}

export interface GlobalSearchAuthor {
  id: number;
  name: string;
  avatar_url: string;
  works_count: number;
  r18_count: number;
  total_pages: number;
  fetched_at: string;
  auth_level: number;
}

export interface GlobalSearchWork {
  id: number;
  author_id: number;
  author_name: string;
  title: string;
  date_utc: string;
  page_count: number;
  x_restrict: number;
  illust_type: number;
  ai_type: number;
  thumb_url: string;
  tags: string[];
  is_masked: boolean;
}

export interface GlobalSearchResponse {
  query: string;
  authors: GlobalSearchAuthor[];
  works: GlobalSearchWork[];
  media: WallpaperImage[];
}

export interface PrivacyStatus {
  pin_set: boolean;
  lock_on_start: boolean;
}

export interface UgoiraLibraryItem {
  work_id: number;
  author_id: number;
  author_name: string;
  title: string;
  date_utc: string;
  folder: string;
  page_count: number;
  bytes: number;
  thumb_url: string;
  x_restrict: number;
  completed_at: string;
  kind: string;
  animation_path: string | null;
  archive_path: string | null;
  animation_url: string | null;
  frame_count: number;
  duration_ms: number;
  width: number;
  height: number;
  date_local: string;
  datetime_local: string;
  folder_exists: boolean;
  work_url: string;
}

export interface UgoiraLibraryResponse {
  items: UgoiraLibraryItem[];
}

export interface FollowingWork {
  id: number;
  title: string;
  date_utc: string;
  date_local: string;
  page_count: number;
  x_restrict: number;
  ai_type: number;
  thumb_url: string;
}

export interface FollowingUser {
  id: number;
  name: string;
  pixiv_id: string;
  avatar_url: string;
  comment: string;
  premium: boolean;
  mutual: boolean;
  is_blocking: boolean;
  latest_works: FollowingWork[];
}

export interface FollowingResponse {
  account_id: number;
  total: number;
  users: FollowingUser[];
  fetched_at: string;
  cached: boolean;
}

export interface AuthorInfo {
  id: number;
  name: string;
  avatar_url: string;
  description: string;
  works_count: number;
  r18_count: number;
  total_pages: number;
  fetched_at: string;
  auth_level: number;
}

export interface WorkSummary {
  id: number;
  author_id: number;
  author_name: string;
  title: string;
  date_utc: string;
  date_local: string;
  datetime_local: string;
  page_count: number;
  x_restrict: number;
  illust_type: number;
  ai_type: number;
  thumb_url: string;
  tags: string[];
  is_masked: boolean;
  width: number;
  height: number;
  index: number;
  is_downloaded: boolean;
  library_folder: string | null;
  active_job_id: string | null;
  active_job_status: string | null;
}

export interface AuthorResponse {
  author: AuthorInfo;
  works: WorkSummary[];
  logged_in: boolean;
  warning: string | null;
  discovered_work_count: number;
}

export interface WorkUrls {
  mini: string;
  thumb: string;
  small: string;
  regular: string;
  original: string;
}

export interface WorkDetail {
  id: number;
  author_id: number;
  author_name: string;
  title: string;
  date_utc: string;
  date_local: string;
  datetime_local: string;
  page_count: number;
  x_restrict: number;
  illust_type: number;
  ai_type: number;
  thumb_url: string;
  tags: string[];
  is_masked: boolean;
  width: number;
  height: number;
  urls: WorkUrls;
  description: string;
  is_downloaded: boolean;
  folder: string | null;
  active_job_id: string | null;
}

export interface PageInfo {
  urls: WorkUrls;
  width: number;
  height: number;
}

export interface PageResponse {
  pages: PageInfo[];
}

export type JobStatus =
  | "queued"
  | "running"
  | "paused"
  | "completed"
  | "failed"
  | "cancelled";

export interface Job {
  bytes_per_second?: number;
  eta_seconds?: number | null;
  id: string;
  work_id: number;
  author_id: number;
  title: string;
  folder: string;
  kind: "illust" | "ugoira";
  status: JobStatus;
  total_pages: number;
  done_pages: number;
  failed_pages: number;
  total_bytes: number;
  error: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  work_url: string;
  folder_exists: boolean;
  queue_order: number;
}

export interface LibraryItem {
  work_id: number;
  author_id: number;
  author_name: string;
  title: string;
  date_utc: string;
  folder: string;
  page_count: number;
  bytes: number;
  thumb_url: string;
  x_restrict: number;
  completed_at: string;
  date_local: string;
  datetime_local: string;
  folder_exists: boolean;
  work_url: string;
}

export interface LibrarySummary {
  items: number;
  bytes: number;
  pages: number;
}

export interface LibraryResponse {
  items: LibraryItem[];
  summary: LibrarySummary;
}

export interface DownloadResult {
  job: Job | null;
  already_downloaded: boolean;
  library: LibraryItem | null;
}

export interface SettingsResponse {
  settings: Settings;
  meta: SettingsMeta;
}

export interface CacheInfo {
  files: number;
  bytes: number;
}

export interface RankingItem {
  id: number;
  author_id: number;
  author_name: string;
  author_avatar_url: string;
  title: string;
  date_utc: string;
  date_local: string;
  date_display: string;
  page_count: number;
  x_restrict: number;
  illust_type: number;
  ai_type: number;
  thumb_url: string;
  tags: string[];
  is_masked: boolean;
  width: number;
  height: number;
  index: number;
  rank: number;
  previous_rank: number;
  bookmark_count: number;
  view_count: number;
  work_kind: "illust" | "novel";
  is_downloaded: boolean;
  library_folder: string | null;
  active_job_id: string | null;
  active_job_status: string | null;
  character_count?: number;
  word_count?: number;
  reading_time?: number;
  series_title?: string;
}

export interface RankingResponse {
  kind: "illustration" | "novel";
  period: string;
  content: string;
  special: string;
  r18: boolean;
  mode: string;
  title: string;
  date: string | null;
  date_label: string;
  page: number;
  previous_page: number | null;
  next_page: number | null;
  rank_total: number | null;
  items: RankingItem[];
  fetched_at: string;
  cached: boolean;
}

export interface RankingCapabilities {
  periods: { value: string; label: string }[];
  contents: { value: string; label: string }[];
  specials: { value: string; label: string }[];
  notes: string[];
}

export interface SearchResponse {
  query: string;
  order: string;
  mode: string;
  search_mode: string;
  page: number;
  last_page: number;
  total: number;
  related_tags: string[];
  items: WorkSummary[];
}

export interface BookmarkTag {
  tag: string;
  count: number;
}

export interface BookmarkResponse {
  account_id: number;
  tag: string;
  page: number;
  page_size: number;
  total: number;
  has_next: boolean;
  tags: BookmarkTag[];
  items: WorkSummary[];
}

export interface FeedItem {
  ignored?:boolean;
  account_id: number;
  work_id: number;
  author_id: number;
  author_name: string;
  title: string;
  date_utc: string;
  date_local: string;
  datetime_local: string;
  page_count: number;
  x_restrict: number;
  illust_type: number;
  ai_type: number;
  thumb_url: string;
  tags: string[];
  first_seen_at: string;
  read_at: string | null;
  is_read: boolean;
  is_downloaded: boolean;
  library_folder: string | null;
  active_job_id: string | null;
  active_job_status: string | null;
  index: number;
}

export interface FeedResponse {
  next_check?:string;
  account_id: number;
  items: FeedItem[];
  unread: number;
  fetched_at: string;
}

export interface DownloadBatchResult {
  work_id: number;
  ok: boolean;
  job: Job | null;
  already_downloaded: boolean;
  error: string | null;
}

export interface DownloadBatchResponse {
  results: DownloadBatchResult[];
  submitted: number;
  skipped: number;
  failed: number;
}
