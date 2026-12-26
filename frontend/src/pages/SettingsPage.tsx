import { UpdateCard } from "../components/UpdateCard";
import {GalleryHealth} from "../components/GalleryHealth";
import {BackupCard} from "../components/BackupCard";
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  CircleCheck,
  Copy,
  ExternalLink,
  FolderOpen,
  LogIn,
  LogOut,
  Lock,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  UserRound,
} from "lucide-react";
import {
  clearCache,
  getCacheInfo,
  getFollowing,
  getWallpaperOverview,
  removePrivacyPin,
  selectFolder,
  setPrivacyPin,
} from "../api";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import {
  formatBytes,
  formatCount,
  formatDateTime,
  getErrorMessage,
} from "../lib/format";
import {
  APP_COPYRIGHT,
  APP_DESCRIPTION,
  APP_DISCLAIMER,
  APP_PRODUCER,
  APP_QQ_GROUP,
  APP_RUNTIME,
  APP_TAGLINE,
  PRIVACY_LAST_UPDATED,
  PRIVACY_STATEMENT,
} from "../lib/about";
import { HELP_TOPICS } from "../lib/helpDocs";
import type {
  CacheInfo,
  CloseBehavior,
  FollowingUser,
  ProxyMode,
  Settings,
  ThemePreference,
  WallpaperOverview,
} from "../types";
import {
  Badge,
  Button,
  LogoMark,
  Segmented,
  SmartImage,
  Spinner,
  Toggle,
} from "../components/ui";

const SAMPLE_VALUES: Record<string, string> = {
  date: "2026-12-08",
  datetime: "2026-12-08_22-01",
  title: "示例作品",
  id: "12345678",
  index: "001",
  author_id: "30837811",
  author_name: "示例作者",
  pages: "12",
  r18: "SFW",
};

const TOKEN_HINTS: Record<string, string> = {
  date: "作品日期 YYYY-MM-DD",
  datetime: "日期时间 YYYY-MM-DD_HH-mm",
  title: "清洗后的作品标题",
  id: "作品 ID",
  index: "作者作品序号 001",
  author_id: "作者 ID",
  author_name: "作者名称",
  pages: "图片张数",
  r18: "R18 或 SFW",
};

type SettingsCategory =
  | "account"
  | "downloads"
  | "appearance"
  | "system"
  | "about";

const SETTINGS_CATEGORIES: { value: SettingsCategory; label: string }[] = [
  { value: "account", label: "账号与网络" },
  { value: "downloads", label: "下载与存储" },
  { value: "appearance", label: "外观与窗口" },
  { value: "system", label: "系统与维护" },
  { value: "about", label: "关于与帮助" },
];

const QUICK_HELP_TOPICS = HELP_TOPICS.filter((topic) =>
  ["start", "download", "images", "wallpaper", "privacy"].includes(topic.id),
);

function settingsCategory(value: string | null): SettingsCategory {
  return SETTINGS_CATEGORIES.some((item) => item.value === value)
    ? (value as SettingsCategory)
    : "account";
}

export function SettingsPage() {
  const {
    settings,
    meta,
    auth,
    networkStatus,
    updateInfo,
    updateSettings,
    refreshNetwork,
    refreshSettings,
    openLogin,
    logout,
    openFolder,
    openUrl,
    lockApp,
  } = useApp();
  const { toast } = useToast();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [root, setRoot] = useState(settings?.library_root ?? "");
  const [template, setTemplate] = useState(settings?.work_folder_template ?? "");
  const [authorSubfolder, setAuthorSubfolder] = useState(
    settings?.author_subfolder ?? true,
  );
  const [concurrency, setConcurrency] = useState(
    settings?.image_concurrency ?? 8,
  );
  const [maxParallelJobs, setMaxParallelJobs] = useState(
    settings?.max_parallel_jobs ?? 1,
  );
  const [saving, setSaving] = useState(false);
  const [picking, setPicking] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [cacheInfo, setCacheInfo] = useState<CacheInfo | null>(null);
  const [cacheLoading, setCacheLoading] = useState(true);
  const [clearingCache, setClearingCache] = useState(false);
  const [proxyUrl, setProxyUrl] = useState(settings?.proxy_url ?? "");
  const [savingProxy, setSavingProxy] = useState(false);
  const [refreshingNetwork, setRefreshingNetwork] = useState(false);
  const [category, setCategory] = useState<SettingsCategory>(() =>
    settingsCategory(searchParams.get("category")),
  );
  const [autoAuthors, setAutoAuthors] = useState<number[]>(
    settings?.auto_download_authors ?? [],
  );
  const [following, setFollowing] = useState<FollowingUser[]>([]);
  const [followingLoading, setFollowingLoading] = useState(false);
  const [followingQuery, setFollowingQuery] = useState("");
  const [currentPin, setCurrentPin] = useState("");
  const [newPin, setNewPin] = useState("");
  const [privacyBusy, setPrivacyBusy] = useState(false);
  const [wallpaperInfo, setWallpaperInfo] = useState<WallpaperOverview | null>(null);
  const [indexLoading, setIndexLoading] = useState(true);
  const [indexRefreshing, setIndexRefreshing] = useState(false);
  const templateInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!settings) return;
    setRoot(settings.library_root);
    setTemplate(settings.work_folder_template);
    setAuthorSubfolder(settings.author_subfolder);
    setConcurrency(settings.image_concurrency);
    setMaxParallelJobs(settings.max_parallel_jobs);
    setAutoAuthors(settings.auto_download_authors);
    setProxyUrl(settings.proxy_url);
  }, [
    settings?.library_root,
    settings?.work_folder_template,
    settings?.author_subfolder,
    settings?.image_concurrency,
    settings?.max_parallel_jobs,
    settings?.auto_download_authors,
    settings?.proxy_url,
  ]);

  useEffect(() => {
    setCategory(settingsCategory(searchParams.get("category")));
  }, [searchParams]);

  useEffect(() => {
    let alive = true;
    getCacheInfo()
      .then((info) => {
        if (alive) setCacheInfo(info);
      })
      .catch(() => undefined)
      .finally(() => {
        if (alive) setCacheLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (category !== "downloads" || !auth?.logged_in) return;
    let alive = true;
    setFollowingLoading(true);
    getFollowing(false)
      .then((response) => {
        if (alive) setFollowing(response.users);
      })
      .catch(() => {
        if (alive) setFollowing([]);
      })
      .finally(() => {
        if (alive) setFollowingLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [auth?.logged_in, category]);

  useEffect(() => {
    let alive = true;
    setIndexLoading(true);
    getWallpaperOverview()
      .then((info) => {
        if (alive) setWallpaperInfo(info);
      })
      .catch(() => {
        if (alive) setWallpaperInfo(null);
      })
      .finally(() => {
        if (alive) setIndexLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  const previewPath = useMemo(() => {
    let name = template || "{date}_{title}_{id}";
    for (const [key, value] of Object.entries(SAMPLE_VALUES)) {
      name = name.split(`{${key}}`).join(value);
    }
    const base = (root || "Pictures\\Pixiv Studio").replace(/[\\/]+$/, "");
    const author = authorSubfolder ? "30837811_示例作者\\" : "";
    return `${base}\\${author}${name}`;
  }, [authorSubfolder, root, template]);

  async function saveDownloadSettings(event: FormEvent) {
    event.preventDefault();
    if (!root.trim()) {
      toast("请先选择下载目录", "error");
      document.getElementById("library-root")?.focus();
      return;
    }
    setSaving(true);
    try {
      await updateSettings({
        library_root: root.trim(),
        author_subfolder: authorSubfolder,
        work_folder_template: template.trim(),
        image_concurrency: concurrency,
        max_parallel_jobs: maxParallelJobs,
      });
      toast("下载设置已保存", "success");
    } catch (error) {
      toast(getErrorMessage(error), "error");
    } finally {
      setSaving(false);
    }
  }

  async function pickFolder() {
    setPicking(true);
    try {
      const result = await selectFolder(root);
      if (result.path) setRoot(result.path);
    } catch (error) {
      toast(getErrorMessage(error), "error");
    } finally {
      setPicking(false);
    }
  }

  function addToken(token: string) {
    const input = templateInputRef.current;
    const insertion = `{${token}}`;
    const start = input?.selectionStart ?? template.length;
    const end = input?.selectionEnd ?? template.length;
    const next = template.slice(0, start) + insertion + template.slice(end);
    setTemplate(next);
    window.requestAnimationFrame(() => {
      input?.focus();
      const position = start + insertion.length;
      input?.setSelectionRange(position, position);
    });
  }

  async function changeTheme(theme: ThemePreference) {
    try {
      await updateSettings({ theme });
    } catch (error) {
      toast(getErrorMessage(error), "error");
    }
  }

  async function changeR18Blur(value: boolean) {
    try {
      await updateSettings({ r18_blur: value });
    } catch (error) {
      toast(getErrorMessage(error), "error");
    }
  }

  async function changeCloseBehavior(value: CloseBehavior) {
    try {
      await updateSettings({ close_behavior: value });
    } catch (error) {
      toast(getErrorMessage(error), "error");
    }
  }

  async function changeNotifications(value: boolean) {
    try {
      await updateSettings({ notifications_enabled: value });
    } catch (error) {
      toast(getErrorMessage(error), "error");
    }
  }

  async function changeFeedRefresh(value: number) {
    try {
      await updateSettings({ feed_refresh_minutes: value });
    } catch (error) {
      toast(getErrorMessage(error), "error");
    }
  }

  async function patchSettings(patch: Partial<Settings>, successMessage?: string) {
    try {
      await updateSettings(patch);
      if (successMessage) toast(successMessage, "success");
    } catch (error) {
      toast(getErrorMessage(error), "error");
    }
  }

  function selectCategory(value: SettingsCategory) {
    setCategory(value);
    const next = new URLSearchParams(searchParams);
    next.set("category", value);
    setSearchParams(next, { replace: true });
  }

  async function copyGroupNumber() {
    try {
      await navigator.clipboard.writeText(APP_QQ_GROUP);
      toast(`讨论群号 ${APP_QQ_GROUP} 已复制`, "success");
    } catch {
      toast(`复制失败，请手动复制 QQ 群号 ${APP_QQ_GROUP}`, "info");
    }
  }

  function toggleAutoAuthor(authorId: number) {
    const previous = autoAuthors;
    const next = autoAuthors.includes(authorId)
      ? autoAuthors.filter((value) => value !== authorId)
      : [...autoAuthors, authorId];
    setAutoAuthors(next);
    updateSettings({ auto_download_authors: next }).catch((error) => {
      setAutoAuthors(previous);
      toast(getErrorMessage(error), "error");
    });
  }

  async function handleSetPin() {
    const pin = newPin.trim();
    if (!pin || privacyBusy) return;
    const wasSet = Boolean(settings?.privacy_pin_set);
    setPrivacyBusy(true);
    try {
      await setPrivacyPin(pin, wasSet ? currentPin.trim() : "");
      await refreshSettings();
      setCurrentPin("");
      setNewPin("");
      toast(wasSet ? "隐私 PIN 已修改" : "隐私 PIN 已设置", "success");
    } catch (error) {
      toast(getErrorMessage(error), "error");
    } finally {
      setPrivacyBusy(false);
    }
  }

  async function handleRemovePin() {
    if (!settings?.privacy_pin_set || !currentPin.trim() || privacyBusy) return;
    setPrivacyBusy(true);
    try {
      await removePrivacyPin(currentPin.trim());
      await refreshSettings();
      setCurrentPin("");
      setNewPin("");
      toast("隐私 PIN 已移除", "info");
    } catch (error) {
      toast(getErrorMessage(error), "error");
    } finally {
      setPrivacyBusy(false);
    }
  }

  function handleLockNow() {
    if (!lockApp()) {
      toast("请先设置隐私 PIN", "info");
    }
  }

  async function refreshIndexInfo() {
    if (indexRefreshing) return;
    setIndexRefreshing(true);
    setIndexLoading(true);
    try {
      setWallpaperInfo(await getWallpaperOverview(true));
      toast("图片索引已刷新", "success");
    } catch (error) {
      toast(getErrorMessage(error), "error");
    } finally {
      setIndexLoading(false);
      setIndexRefreshing(false);
    }
  }

  async function changeProxyMode(value: ProxyMode) {
    try {
      await updateSettings({ proxy_mode: value });
      await refreshNetwork();
    } catch (error) {
      toast(getErrorMessage(error), "error");
    }
  }

  async function saveManualProxy(event: FormEvent) {
    event.preventDefault();
    setSavingProxy(true);
    try {
      await updateSettings({ proxy_url: proxyUrl.trim() });
      await refreshNetwork();
      toast("代理设置已保存", "success");
    } catch (error) {
      toast(getErrorMessage(error), "error");
    } finally {
      setSavingProxy(false);
    }
  }

  async function refreshProxyStatus() {
    if (refreshingNetwork) return;
    setRefreshingNetwork(true);
    try {
      await refreshNetwork();
    } finally {
      setRefreshingNetwork(false);
    }
  }

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } catch (error) {
      toast(getErrorMessage(error), "error");
    } finally {
      setLoggingOut(false);
    }
  }

  const [confirmCache,setConfirmCache]=useState(false);
  async function handleClearCache() {
    setConfirmCache(false);
    setClearingCache(true);
    try {
      const cleared = await clearCache();
      setCacheInfo({ files: 0, bytes: 0 });
      toast(
        `已清理 ${formatCount(cleared.files)} 个缩略图缓存文件`,
        "success",
      );
    } catch (error) {
      toast(getErrorMessage(error), "error");
    } finally {
      setClearingCache(false);
    }
  }

  async function refreshCacheInfo() {
    setCacheLoading(true);
    try {
      setCacheInfo(await getCacheInfo());
    } catch {
      // Ignore; the cache is optional.
    } finally {
      setCacheLoading(false);
    }
  }

  if (!settings) return null;

  const user = auth?.user;
  const loggedIn = Boolean(auth?.logged_in);
  const followingText = followingQuery.trim().toLocaleLowerCase();
  const visibleFollowing = following.filter((item) => {
    if (!followingText) return true;
    return (
      item.name.toLocaleLowerCase().includes(followingText) ||
      String(item.id).includes(followingText)
    );
  });
  const knownFollowingIds = new Set(following.map((item) => item.id));
  const extraAutoAuthors = autoAuthors.filter(
    (authorId) => !knownFollowingIds.has(authorId),
  );
  const r18Ready = Boolean(
    user?.is_sensitive_viewable && (user?.x_restrict ?? 0) >= 2,
  );
  const theme: ThemePreference = settings.theme;
  const networkReachable = networkStatus?.pixiv_reachable;
  const networkBadgeTone =
    networkReachable === true ? "success" : networkReachable === false ? "danger" : "default";
  const networkBadgeLabel =
    networkReachable === true
      ? "Pixiv 可用"
      : networkReachable === false
        ? "Pixiv 不可达"
        : "检测中";
  const activeProxyText = networkStatus
    ? networkStatus.active_proxy
      ? `${networkStatus.source_label} · ${networkStatus.active_proxy}`
      : "直连（未使用代理）"
    : "检测中";
  const systemProxyText = networkStatus
    ? networkStatus.system_proxy_enabled
      ? networkStatus.system_proxy_url || "已启用，但地址无法识别"
      : networkStatus.system_proxy_configured
        ? `未启用（系统配置为 ${networkStatus.system_proxy_url || "无效地址"}）`
        : "未启用"
    : "检测中";

  return (
    <div className="page-container settings-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">设置</h1>
          <p className="page-subtitle">
            登录账号、网络代理、下载、自动下载、外观与字体、隐私、窗口和后台行为，以及软件更新、使用教程与关于信息。
          </p>
        </div>
      </div>

      <div className="settings-tabs">
        <Segmented
          value={category}
          options={SETTINGS_CATEGORIES.map(item => ({
            ...item,
            dot: item.value === "about" && updateInfo?.available && !updateInfo.skipped,
          }))}
          onChange={selectCategory}
          ariaLabel="设置分类"
        />
      </div>

      <div className="settings-stack" data-category={category}>
        <section className="card settings-card" data-settings-category="account">
          <div className="card-head">
            <div>
              <h2>Pixiv 账号</h2>
              <p>登录后才能查看完整作品列表，并下载 R-18 原图。</p>
            </div>
            <Badge tone={loggedIn ? "success" : "default"}>
              {loggedIn ? "已登录" : "未登录"}
            </Badge>
          </div>
          {auth === null ? (
            <div className="settings-account settings-account-loading">
              <Spinner /> 正在检查登录状态…
            </div>
          ) : user ? (
            <>
              <div className="settings-account">
                <div className="account-avatar account-avatar-lg">
                  <SmartImage
                    src={user.profile_img_big || user.profile_img}
                    alt={user.name}
                    eager
                    fallback={<UserRound size={24} />}
                  />
                </div>
                <div className="settings-account-main">
                  <div className="settings-account-name">{user.name}</div>
                  <div className="settings-account-meta">
                    {user.premium ? "Pixiv Premium" : "普通账号"}
                    {user.pixiv_id ? ` · ${user.pixiv_id}` : ""}
                  </div>
                  <div className="settings-account-badges">
                    {r18Ready ? (
                      <Badge tone="success">
                        <CircleCheck size={12} /> R-18 可见
                      </Badge>
                    ) : (
                      <Badge tone="warning">
                        <ShieldAlert size={12} /> R-18 未开启
                      </Badge>
                    )}
                  </div>
                </div>
                <div className="settings-account-actions">
                  <Button variant="secondary" size="sm" onClick={openLogin}>
                    账号管理
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={loggingOut}
                    onClick={handleLogout}
                  >
                    <LogOut size={14} /> 退出登录
                  </Button>
                </div>
              </div>
              {!r18Ready ? (
                <div className="callout callout-warning settings-callout">
                  <div className="callout-content">
                    <strong>当前账号的 R-18 显示未开启</strong>
                    <span>
                      R-18 作品可能不会出现在作品中。请先在 Pixiv 的显示设置里允许 R-18 内容。
                    </span>
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      void openUrl("https://www.pixiv.net/settings/viewing").catch(() => undefined);
                    }}
                  >
                    <ExternalLink size={14} /> 打开设置
                  </Button>
                </div>
              ) : null}
            </>
          ) : (
            <div className="settings-account settings-account-empty">
              <div>
                <strong>还没有登录 Pixiv</strong>
                <p>请在独立的 Microsoft Edge 窗口登录 Pixiv。</p>
              </div>
              <Button variant="primary" onClick={openLogin}>
                <LogIn size={15} /> 登录 Pixiv
              </Button>
            </div>
          )}
          {auth?.warning ? (
            <div className="callout callout-warning settings-callout">
              <span>{auth.warning}</span>
            </div>
          ) : null}
        </section>

        <section
          className="card settings-card"
          id="network-proxy"
          data-settings-category="account"
        >
          <div className="card-head">
            <div>
              <h2>网络与代理</h2>
              <p>自动检测 Windows 系统代理和环境变量代理；代理端口不可用时回退直连。</p>
            </div>
            <Badge tone={networkBadgeTone}>{networkBadgeLabel}</Badge>
          </div>
          <div className="network-status-panel">
            <div className="network-status-head">
              <div>
                <strong>{networkStatus?.message || "正在检测网络…"}</strong>
                <span>
                  上次检测：
                  {networkStatus?.checked_at ? formatDateTime(networkStatus.checked_at) : "检测中"}
                  {" · "}Pixiv：
                  {networkStatus?.pixiv_checked_at
                    ? formatDateTime(networkStatus.pixiv_checked_at)
                    : "尚未检测"}
                </span>
              </div>
              <Button
                variant="secondary"
                size="sm"
                loading={refreshingNetwork}
                onClick={() => void refreshProxyStatus()}
              >
                <RefreshCw size={14} /> 重新检测
              </Button>
            </div>
            <div className="network-facts">
              <div>
                <span>当前模式</span>
                <strong>{networkStatus?.mode_label ?? "自动检测"}</strong>
              </div>
              <div>
                <span>当前使用</span>
                <strong title={activeProxyText}>{activeProxyText}</strong>
              </div>
              <div>
                <span>系统代理</span>
                <strong title={systemProxyText}>{systemProxyText}</strong>
              </div>
              <div>
                <span>环境变量代理</span>
                <strong title={networkStatus?.environment_proxy_url ?? ""}>
                  {networkStatus?.environment_proxy_url || "未设置"}
                </strong>
              </div>
              <div>
                <span>手动代理</span>
                <strong title={networkStatus?.manual_proxy_url ?? ""}>
                  {networkStatus?.manual_proxy_url || "未设置"}
                </strong>
              </div>
              <div>
                <span>Pixiv 连通性</span>
                <strong>
                  {networkReachable === true
                    ? "可用"
                    : networkReachable === false
                      ? "不可达"
                      : "检测中"}
                </strong>
              </div>
            </div>
            {networkStatus?.auto_config_url ? (
              <div className="callout callout-warning settings-callout">
                <span>
                  检测到 Windows 自动配置脚本（PAC）。当前版本暂不解析 PAC，请在代理软件中改用“系统代理”模式。
                </span>
              </div>
            ) : null}
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>代理模式</label>
              <span>自动模式会读取环境变量和 Windows 系统代理，并检查代理端口是否在监听。</span>
            </div>
            <div className="form-control">
              <Segmented
                value={settings.proxy_mode}
                onChange={(value) => {
                  void changeProxyMode(value as ProxyMode);
                }}
                ariaLabel="代理模式"
                options={[
                  { value: "auto", label: "自动检测" },
                  { value: "direct", label: "直接连接" },
                  { value: "manual", label: "手动代理" },
                ]}
              />
              <div className="form-help">
                自动模式优先使用环境变量代理和 Windows 系统代理。Edge 登录窗口也会使用检测到的代理。
              </div>
            </div>
          </div>
          <form className="form-row" onSubmit={saveManualProxy}>
            <div className="form-label">
              <label htmlFor="proxy-url">手动代理地址</label>
              <span>仅在“手动代理”模式下使用；填写 HTTP 代理地址。</span>
            </div>
            <div className="form-control">
              <div className="proxy-input-row">
                <input
                  id="proxy-url"
                  className="input"
                  value={proxyUrl}
                  onChange={(event) => setProxyUrl(event.target.value)}
                  placeholder="http://127.0.0.1:7897"
                  spellCheck={false}
                />
                <Button type="submit" variant="secondary" loading={savingProxy}>
                  保存
                </Button>
              </div>
              <div className="form-help">
                支持 http:// 主机:端口；例如 http://127.0.0.1:7897。当前不支持 SOCKS 代理。
              </div>
            </div>
          </form>
        </section>

        <form
          className="card settings-card"
          onSubmit={saveDownloadSettings}
          data-settings-category="downloads"
        >
          <div className="card-head">
            <div>
              <h2>下载与文件夹</h2>
              <p>原图会保存到下面的目录；每期使用一个独立文件夹。</p>
            </div>
            <Badge tone="default">
              <FolderOpen size={12} /> 本地文件
            </Badge>
          </div>

          <div className="form-row">
            <div className="form-label">
              <label htmlFor="library-root">下载根目录</label>
              <span>保存全部作者文件夹的位置。</span>
            </div>
            <div className="form-control">
              <div className="input-row">
                <input
                  id="library-root"
                  className="input"
                  value={root}
                  onChange={(event) => setRoot(event.target.value)}
                  spellCheck={false}
                />
                <Button
                  variant="secondary"
                  loading={picking}
                  onClick={pickFolder}
                  type="button"
                >
                  <FolderOpen size={15} /> 选择文件夹
                </Button>
              </div>
              <div className="form-help">
                {root.trim() !== settings.library_root ? (
                  <div className="root-change" role="status">
                    <strong>下载目录尚未更改</strong>
                    <div>当前目录　{settings.library_root}</div>
                    <div>新目录　{root.trim() || "请选择文件夹"}</div>
                    <p>保存后图片库将扫描新目录，原文件仍在旧位置。建议选择专用文件夹。</p>
                    <button type="button" className="text-link" onClick={() => setRoot(settings.library_root)}>撤销目录更改</button>
                  </div>
                ) : "更换目录不会移动原文件。建议使用专用文件夹，避免索引其他私人图片。"}
                {meta?.library_root_exists ? (
                  <button
                    type="button"
                    className="text-link"
                    onClick={() => {
                      void openFolder(settings.library_root).catch(() => undefined);
                    }}
                  >
                    打开当前下载目录
                  </button>
                ) : null}
              </div>
            </div>
          </div>

          <div className="form-row">
            <div className="form-label">
              <label>按作者分文件夹</label>
              <span>开启后每名作者会有一个自己的子目录。</span>
            </div>
            <div className="form-control form-control-inline">
              <Toggle
                checked={authorSubfolder}
                onChange={setAuthorSubfolder}
                ariaLabel="按作者分文件夹"
              />
              <span className="form-inline-text">
                {authorSubfolder ? "使用作者子目录" : "所有作品直接放在根目录"}
              </span>
            </div>
          </div>

          <div className="form-row">
            <div className="form-label">
              <label htmlFor="folder-template">每期文件夹命名</label>
              <span>用变量拼出日期、标题和作品 ID。</span>
            </div>
            <div className="form-control">
              <div className="input-row">
                <input
                  id="folder-template"
                  ref={templateInputRef}
                  className="input mono"
                  value={template}
                  onChange={(event) => setTemplate(event.target.value)}
                  spellCheck={false}
                />
                <Button
                  variant="ghost"
                  size="sm"
                  type="button"
                  onClick={() => setTemplate("{date}_{title}_{id}")}
                >
                  恢复默认
                </Button>
              </div>
              <div className="token-row">
                {(meta?.tokens ?? Object.keys(SAMPLE_VALUES)).map((token) => (
                  <button
                    key={token}
                    type="button"
                    className="token-chip"
                    title={TOKEN_HINTS[token] || token}
                    onClick={() => addToken(token)}
                  >
                    {`{${token}}`}
                  </button>
                ))}
              </div>
              <div className="template-preview">
                <span>预览</span>
                <code>{previewPath}</code>
              </div>
            </div>
          </div>

          <div className="form-row">
            <div className="form-label">
              <label htmlFor="concurrency">图片下载并发</label>
              <span>同一期作品同时下载的图片数量。</span>
            </div>
            <div className="form-control">
              <div className="range-row">
                <input
                  id="concurrency"
                  type="range"
                  min={1}
                  max={meta?.max_image_concurrency ?? 32}
                  value={concurrency}
                  onChange={(event) => setConcurrency(Number(event.target.value))}
                />
                <strong>{concurrency}</strong>
              </div>
              <div className="form-help">
                越高下载越快，也更容易受到 Pixiv 限流。建议保持 6 到 12。
              </div>
            </div>
          </div>

          <div className="form-row">
            <div className="form-label">
              <label htmlFor="max-parallel-jobs">并行下载任务</label>
              <span>同时运行几个下载任务；每个任务仍按上面的图片并发下载。</span>
            </div>
            <div className="form-control">
              <div className="range-row">
                <input
                  id="max-parallel-jobs"
                  type="range"
                  min={1}
                  max={meta?.max_parallel_jobs ?? 4}
                  value={maxParallelJobs}
                  onChange={(event) => setMaxParallelJobs(Number(event.target.value))}
                />
                <strong>{maxParallelJobs}</strong>
              </div>
              <div className="form-help">
                并行任务越高越快，也越容易触发 Pixiv 限流；建议保持 1–2。
              </div>
            </div>
          </div>

          <div className="form-footer">
            <Button type="submit" variant="primary" loading={saving}>
              保存下载设置
            </Button>
          </div>
        </form>

        <section
          className="card settings-card"
          data-settings-category="downloads"
        >
          <div className="card-head">
            <div>
              <h2>自动下载</h2>
              <p>
                关注作者发现新作品时自动加入下载队列；只处理开启后新发现的作品，不会补下历史作品。
              </p>
            </div>
            <Badge tone={settings.auto_download_enabled ? "success" : "default"}>
              {settings.auto_download_enabled ? "已开启" : "未开启"}
            </Badge>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>启用自动下载</label>
              <span>后台检查关注动态时按规则自动入队。</span>
            </div>
            <div className="form-control form-control-inline">
              <Toggle
                checked={settings.auto_download_enabled}
                onChange={(value) => {
                  void patchSettings({ auto_download_enabled: value });
                }}
                ariaLabel="启用自动下载"
              />
              <span className="form-inline-text">
                {settings.auto_download_enabled ? "新作品会自动加入下载队列" : "只提醒，不自动下载"}
              </span>
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>自动下载范围</label>
              <span>全部关注作者，或只选择指定作者。</span>
            </div>
            <div className="form-control">
              <Segmented
                value={settings.auto_download_scope}
                onChange={(value) => {
                  void patchSettings({ auto_download_scope: value });
                }}
                ariaLabel="自动下载作者范围"
                options={[
                  { value: "all", label: "全部关注作者" },
                  { value: "selected", label: "仅选定作者" },
                ]}
              />
            </div>
          </div>
          {settings.auto_download_scope === "selected" ? (
            <div className="form-row">
              <div className="form-label">
                <label>自动下载的作者</label>
                <span>已选 {autoAuthors.length} 位；只对这里勾选的作者生效。</span>
              </div>
              <div className="form-control">
                {!loggedIn ? (
                  <div className="callout callout-info auto-download-login">
                    <span>登录 Pixiv 后可以从关注列表勾选作者。</span>
                    <Button variant="primary" size="sm" onClick={openLogin}>
                      <LogIn size={14} /> 登录
                    </Button>
                  </div>
                ) : (
                  <>
                    <div className="toolbar-search auto-download-search">
                      <Search size={15} />
                      <input
                        value={followingQuery}
                        onChange={(event) => setFollowingQuery(event.target.value)}
                        placeholder="筛选中作者名或 ID…"
                        aria-label="筛选关注作者"
                      />
                    </div>
                    {followingLoading ? (
                      <div className="form-help">
                        <Spinner /> 正在读取关注作者…
                      </div>
                    ) : (
                      <div className="auto-download-authors">
                        {visibleFollowing.map((user) => (
                          <label className="auto-download-author" key={user.id}>
                            <input
                              type="checkbox"
                              checked={autoAuthors.includes(user.id)}
                              onChange={() => toggleAutoAuthor(user.id)}
                            />
                            <span>{user.name || `作者 ${user.id}`}</span>
                            <small>ID {user.id}</small>
                          </label>
                        ))}
                        {extraAutoAuthors.map((authorId) => (
                          <label className="auto-download-author" key={authorId}>
                            <input
                              type="checkbox"
                              checked
                              onChange={() => toggleAutoAuthor(authorId)}
                            />
                            <span>作者 {authorId}</span>
                            <small>已保存</small>
                          </label>
                        ))}
                        {visibleFollowing.length === 0 &&
                        extraAutoAuthors.length === 0 ? (
                          <div className="form-help">
                            {followingQuery
                              ? "没有匹配的关注作者。"
                              : "当前关注列表为空，或还没读取到作者。"}
                          </div>
                        ) : null}
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          ) : null}
          <div className="form-row">
            <div className="form-label">
              <label>按 R-18 标记过滤</label>
              <span>只自动下载符合条件的作品。</span>
            </div>
            <div className="form-control">
              <Segmented
                value={settings.auto_download_r18}
                onChange={(value) => {
                  void patchSettings({ auto_download_r18: value });
                }}
                ariaLabel="自动下载 R-18 规则"
                options={[
                  { value: "all", label: "全部" },
                  { value: "r18", label: "仅 R-18" },
                  { value: "safe", label: "仅非 R-18" },
                ]}
              />
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>其他规则</label>
              <span>避免自动下载不想要的作品类型。</span>
            </div>
            <div className="form-control auto-download-checks">
              <label className="check-chip">
                <input
                  type="checkbox"
                  checked={settings.auto_download_skip_ai}
                  onChange={(event) => {
                    void patchSettings({ auto_download_skip_ai: event.target.checked });
                  }}
                />
                <span>跳过 AI 作品</span>
              </label>
              <label className="check-chip">
                <input
                  type="checkbox"
                  checked={settings.auto_download_include_ugoira}
                  onChange={(event) => {
                    void patchSettings({
                      auto_download_include_ugoira: event.target.checked,
                    });
                  }}
                />
                <span>包含动图</span>
              </label>
              <div className="form-help">
                自动任务会进入下载队列，速度由“并行下载任务”控制。目前规则按关注作者生效。
              </div>
            </div>
          </div>
        </section>

        <section
          className="card settings-card"
          data-settings-category="appearance"
        >
          <div className="card-head">
            <div>
              <h2>外观</h2>
              <p>界面主题和 R-18 缩略图的显示方式。</p>
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>主题</label>
              <span>跟随时会跟随 Windows 的浅色/深色设置。</span>
            </div>
            <div className="form-control">
              <Segmented
                value={theme}
                onChange={(value) => {
                  void changeTheme(value);
                }}
                ariaLabel="界面主题"
                options={[
                  { value: "light", label: "浅色" },
                  { value: "dark", label: "深色" },
                  { value: "system", label: "跟随系统" },
                ]}
              />
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>字体大小</label>
            </div>
            <div className="form-control">
              <Segmented<Settings["font_size"]>
                value={settings.font_size ?? "standard"}
                ariaLabel="字体大小"
                options={[
                  { value: "small", label: "较小" },
                  { value: "standard", label: "标准" },
                  { value: "large", label: "较大" },
                ]}
                onChange={font_size => {
                  void updateSettings({ font_size }).catch(error => toast(getErrorMessage(error), "error"));
                }}
              />
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>模糊 R-18 缩略图</label>
              <span>只影响界面预览，不会改变下载的原图。</span>
            </div>
            <div className="form-control form-control-inline">
              <Toggle
                checked={settings.r18_blur}
                onChange={(value) => {
                  void changeR18Blur(value);
                }}
                ariaLabel="模糊 R-18 缩略图"
              />
              <span className="form-inline-text">
                {settings.r18_blur ? "R-18 缩略图会模糊显示" : "正常显示缩略图"}
              </span>
            </div>
          </div>
        </section>

        <section
          className="card settings-card"
          data-settings-category="appearance"
        >
          <div className="card-head">
            <div>
              <h2>隐私与锁定</h2>
              <p>
                设置隐私 PIN 后，可以锁定整个界面；锁定期间页面、缩略图和桌面通知都会被隐藏。
              </p>
            </div>
            <Badge tone={settings.privacy_pin_set ? "success" : "default"}>
              {settings.privacy_pin_set ? "PIN 已设置" : "未设置 PIN"}
            </Badge>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>启动时锁定</label>
              <span>应用启动后先显示锁屏，输入隐私 PIN 才能进入。</span>
            </div>
            <div className="form-control form-control-inline">
              <Toggle
                checked={settings.privacy_lock}
                disabled={!settings.privacy_pin_set}
                onChange={(value) => {
                  void patchSettings({ privacy_lock: value });
                }}
                ariaLabel="启动时锁定"
              />
              <span className="form-inline-text">
                {settings.privacy_pin_set
                  ? settings.privacy_lock
                    ? "启动时先锁定"
                    : "启动后正常进入"
                  : "请先设置隐私 PIN"}
              </span>
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>隐私 PIN</label>
              <span>4 到 10 位数字；只保存在本机设置中，不会上传。</span>
            </div>
            <div className="form-control">
              <div className="privacy-pin-fields">
                {settings.privacy_pin_set ? (
                  <input
                    className="input"
                    type="password"
                    inputMode="numeric"
                    autoComplete="off"
                    maxLength={10}
                    value={currentPin}
                    onChange={(event) =>
                      setCurrentPin(event.target.value.replace(/\D/g, ""))
                    }
                    placeholder="当前 PIN"
                    aria-label="当前隐私 PIN"
                  />
                ) : null}
                <input
                  className="input"
                  type="password"
                  inputMode="numeric"
                  autoComplete="off"
                  maxLength={10}
                  value={newPin}
                  onChange={(event) =>
                    setNewPin(event.target.value.replace(/\D/g, ""))
                  }
                  placeholder={settings.privacy_pin_set ? "新 PIN" : "设置 4-10 位 PIN"}
                  aria-label={settings.privacy_pin_set ? "新隐私 PIN" : "隐私 PIN"}
                />
              </div>
              <div className="privacy-pin-actions">
                <Button
                  variant="primary"
                  loading={privacyBusy}
                  disabled={
                    !newPin.trim() ||
                    (settings.privacy_pin_set && !currentPin.trim())
                  }
                  onClick={() => void handleSetPin()}
                >
                  {settings.privacy_pin_set ? "修改 PIN" : "设置 PIN"}
                </Button>
                {settings.privacy_pin_set ? (
                  <Button
                    variant="ghost"
                    disabled={!currentPin.trim() || privacyBusy}
                    onClick={() => void handleRemovePin()}
                  >
                    移除 PIN
                  </Button>
                ) : null}
                <Button
                  variant="secondary"
                  disabled={!settings.privacy_pin_set}
                  onClick={handleLockNow}
                >
                  <Lock size={14} /> 立即锁定
                </Button>
              </div>
              <div className="form-help">
                锁定后整个应用界面会被遮住，桌面通知中的图片标题也会被抑制；解锁需要隐私 PIN。
              </div>
            </div>
          </div>
        </section>

        <section
          className="card settings-card"
          data-settings-category="appearance"
        >
          <div className="card-head">
            <div>
              <h2>窗口与后台</h2>
              <p>关闭窗口的行为、系统托盘通知和关注动态的检查频率。</p>
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>关闭窗口时</label>
              <span>首次关闭时会先询问；这里可以随时修改以后的行为。</span>
            </div>
            <div className="form-control">
              <Segmented
                value={settings.close_behavior}
                onChange={(value) => {
                  void changeCloseBehavior(value as CloseBehavior);
                }}
                ariaLabel="关闭窗口行为"
                options={[
                  { value: "ask", label: "每次询问" },
                  { value: "tray", label: "最小化到托盘" },
                  { value: "exit", label: "直接退出" },
                ]}
              />
              <div className="form-help">
                即使选择了直接退出，有下载任务时仍会再次确认，避免误中断。
              </div>
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>桌面通知</label>
              <span>下载完成、失败和关注动态发现新作品时通过系统托盘通知。</span>
            </div>
            <div className="form-control form-control-inline">
              <Toggle
                checked={settings.notifications_enabled}
                onChange={(value) => {
                  void changeNotifications(value);
                }}
                ariaLabel="桌面通知"
              />
              <span className="form-inline-text">
                {settings.notifications_enabled ? "通知已开启" : "通知已关闭"}
              </span>
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label htmlFor="feed-refresh">关注动态检查频率</label>
              <span>应用在运行或驻留托盘时，后台检查关注作者新作品的间隔。</span>
            </div>
            <div className="form-control">
              <select
                id="feed-refresh"
                className="select"
                value={settings.feed_refresh_minutes}
                onChange={(event) => {
                  void changeFeedRefresh(Number(event.target.value));
                }}
              >
                <option value={15}>每 15 分钟</option>
                <option value={30}>每 30 分钟</option>
                <option value={60}>每 1 小时</option>
                <option value={120}>每 2 小时</option>
                <option value={180}>每 3 小时</option>
                <option value={360}>每 6 小时</option>
                <option value={720}>每 12 小时</option>
              </select>
              {settings.feed_refresh_minutes !== 15 &&
              settings.feed_refresh_minutes !== 30 &&
              settings.feed_refresh_minutes !== 60 &&
              settings.feed_refresh_minutes !== 120 &&
              settings.feed_refresh_minutes !== 180 &&
              settings.feed_refresh_minutes !== 360 &&
              settings.feed_refresh_minutes !== 720 ? (
                <div className="form-help">
                  当前值为 {settings.feed_refresh_minutes} 分钟，来自配置文件。
                </div>
              ) : null}
            </div>
          </div>
        </section>

        <UpdateCard />
        <GalleryHealth />
        <BackupCard />

        <section
          className="card settings-card"
          data-settings-category="system"
        >
          <div className="card-head">
            <div>
              <h2>缓存与索引</h2>
              <p>缩略图缓存可以随时清理，图片索引可以手动刷新；都不会删除已经下载的原图。</p>
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>缩略图缓存</label>
              <span>用于加速作品网格和预览加载。</span>
            </div>
            <div className="form-control">
              <div className="cache-line">
                <span className="cache-summary">
                  {cacheLoading ? (
                    <>
                      <Spinner /> 读取中…
                    </>
                  ) : cacheInfo ? (
                    <>
                      {formatCount(cacheInfo.files)} 个文件 ·{" "}
                      {formatBytes(cacheInfo.bytes)}
                    </>
                  ) : (
                    "暂无缓存信息"
                  )}
                </span>
                <div className="cache-actions">
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={cacheLoading}
                    onClick={() => void refreshCacheInfo()}
                  >
                    <RefreshCw size={14} /> 刷新
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    loading={clearingCache}
                    disabled={!cacheInfo || cacheInfo.files === 0}
                    onClick={() => setConfirmCache(true)}
                  >
                    <Trash2 size={14} /> 清理缓存
                  </Button>
                  {confirmCache && cacheInfo && <div>
                    将清理缩略图缓存 {cacheInfo.files} 项，约 {formatBytes(cacheInfo.bytes)}。原图保留。
                    <button className="text-link" onClick={handleClearCache}>确认清理缓存</button>
                    <button onClick={()=>setConfirmCache(false)}>取消</button>
                  </div>}
                </div>
              </div>
            </div>
          </div>
          <div className="form-row">
            <div className="form-label">
              <label>图片索引</label>
              <span>壁纸和图片库共用的本地索引；只读扫描，不修改下载目录。</span>
            </div>
            <div className="form-control">
              <div className="cache-line">
                <span className="cache-summary">
                  {indexLoading ? (
                    <>
                      <Spinner /> 读取中…
                    </>
                  ) : wallpaperInfo ? (
                    <>
                      {formatCount(wallpaperInfo.total_count)} 张 ·{" "}
                      {formatCount(wallpaperInfo.collections_count)} 个合集 ·{" "}
                      {formatCount(wallpaperInfo.favorite_count)} 张收藏 ·{" "}
                      {formatCount(wallpaperInfo.hidden_count)} 张隐藏
                    </>
                  ) : (
                    "暂无索引信息"
                  )}
                </span>
                <div className="cache-actions">
                  <Button
                    variant="secondary"
                    size="sm"
                    loading={indexRefreshing}
                    onClick={() => void refreshIndexInfo()}
                  >
                    <RefreshCw size={14} /> 刷新索引
                  </Button>
                </div>
              </div>
              {wallpaperInfo?.scanned_at ? (
                <div className="form-help">
                  上次扫描：{formatDateTime(wallpaperInfo.scanned_at)}；索引保存在本地 SQLite 数据库中。
                </div>
              ) : null}
            </div>
          </div>
        </section>

        <section
          className="card settings-card about-hero-card"
          data-settings-category="about"
        >
          <div className="about-hero">
            <div className="about-hero-logo">
              <LogoMark size={68} />
            </div>
            <div className="about-hero-copy">
              <span className="about-eyebrow">关于软件</span>
              <h2>Pixiv Studio</h2>
              <p>{APP_DESCRIPTION}</p>
              <div className="about-tags">
                <Badge tone="accent">v{meta?.app_version ?? "1.0.0"}</Badge>
                <Badge tone="default">Windows 10 / 11</Badge>
                <Badge tone="success">本地优先</Badge>
              </div>
            </div>
          </div>

          <div className="about-credit-grid">
            <div className="about-credit">
              <span>制作人</span>
              <strong>{APP_PRODUCER}</strong>
            </div>
            <div className="about-credit">
              <span>QQ 讨论群</span>
              <strong>{APP_QQ_GROUP}</strong>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => void copyGroupNumber()}
              >
                <Copy size={14} /> 复制群号
              </Button>
            </div>
            <div className="about-credit">
              <span>运行环境</span>
              <strong>{APP_RUNTIME}</strong>
            </div>
          </div>

          <div className="about-hero-actions">
            <Button
              variant="primary"
              onClick={() => navigate("/settings/help")}
            >
              <BookOpen size={15} /> 打开使用教程
            </Button>
            <Button
              variant="secondary"
              onClick={() => navigate("/settings/help?topic=privacy")}
            >
              <ShieldCheck size={15} /> 查看隐私政策
            </Button>
            <Button
              variant="ghost"
              onClick={() => void openFolder(meta?.data_dir ?? "")}
            >
              <FolderOpen size={15} /> 打开数据目录
            </Button>
          </div>

          <div className="about-version-line">
            <span>{APP_TAGLINE}</span>
            <span>
              v{meta?.app_version ?? "1.0.0"} RC4 · {APP_COPYRIGHT} ·{" "}
              <span title={meta?.data_dir}>数据目录 {meta?.data_dir || "—"}</span>
            </span>
          </div>
          <p className="about-disclaimer">{APP_DISCLAIMER}</p>
          <p className="about-disclaimer">PixivStudio · Apache-2.0。托盘使用 pystray © 2016–2022 Moses Palmér（LGPL-3.0-or-later）。请查看程序目录的 THIRD_PARTY_NOTICES.md 与 licenses/pystray 下的 COPYING 和 COPYING.LGPL。</p>
        </section>

        <section
          className="card settings-card"
          data-settings-category="about"
        >
          <div className="card-head">
            <div>
              <h2>使用教程</h2>
              <p>
                从第一次登录到图片库、壁纸和自动下载，常用操作都整理在这里；也可以随时按 Ctrl+K 搜索。
              </p>
            </div>
            <Badge tone="default">
              <BookOpen size={12} /> 应用内文档
            </Badge>
          </div>
          <div className="about-help-grid">
            {QUICK_HELP_TOPICS.map((topic) => (
              <button
                type="button"
                className="about-help-link"
                key={topic.id}
                onClick={() => navigate(`/settings/help?topic=${topic.id}`)}
              >
                <span className="about-help-icon">
                  <BookOpen size={16} />
                </span>
                <span className="about-help-copy">
                  <strong>{topic.title}</strong>
                  <span>{topic.summary}</span>
                </span>
                <ArrowRight size={15} />
              </button>
            ))}
          </div>
          <div className="about-help-foot">
            <span>
              共有 {HELP_TOPICS.length} 个主题，覆盖登录、下载、图片库、壁纸、隐私和常见问题。
            </span>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => navigate("/settings/help")}
            >
              打开完整教程
            </Button>
          </div>
        </section>

        <section
          className="card settings-card"
          data-settings-category="about"
        >
          <div className="card-head">
            <div>
              <h2>隐私政策</h2>
              <p>了解 Pixiv Studio 不收集什么、本机保存了什么，以及应用会连接哪些服务。</p>
            </div>
            <Badge tone="success">
              <ShieldCheck size={12} /> 本地优先
            </Badge>
          </div>
          <div className="privacy-statement">
            <ShieldCheck size={18} />
            <p>{PRIVACY_STATEMENT}</p>
          </div>
          <div className="privacy-points-grid">
            <div>
              <strong>不收集用户数据</strong>
              <span>没有账号体系、遥测、广告、崩溃上报或云端同步。</span>
            </div>
            <div>
              <strong>配置与日志仅在本机</strong>
              <span>设置、数据库、缩略图缓存和日志只保存在你的设备上。</span>
            </div>
            <div>
              <strong>只连接必要服务</strong>
              <span>Pixiv、图片 CDN、你配置的代理，以及本地 127.0.0.1。</span>
            </div>
            <div>
              <strong>登录 Cookie 加密保存</strong>
              <span>Pixiv 登录 Cookie 使用 Windows DPAPI 保存在 cookies.dat。</span>
            </div>
          </div>
          <div className="privacy-foot">
            <span>
              最后更新：{PRIVACY_LAST_UPDATED} · 完整网络连接清单在隐私政策文档中。
            </span>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => navigate("/settings/help?topic=privacy")}
            >
              查看完整隐私政策 <ArrowRight size={14} />
            </Button>
          </div>
        </section>
      </div>
    </div>
  );
}
