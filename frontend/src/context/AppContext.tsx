import { rotation } from "../api";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  batchDownload as apiBatchDownload,
  cancelDownload as apiCancelDownload,
  createDownload,
  getFeedUnread,
  getNetworkStatus,
  getAuthStatus,
  getDownloads,
  getSettings,
  logout as apiLogout,
  markFeedRead as apiMarkFeedRead,
  moveDownload as apiMoveDownload,
  openFolder as apiOpenFolder,
  openUrl as apiOpenUrl,
  pauseAllDownloads as apiPauseAllDownloads,
  pauseDownload as apiPauseDownload,
  refreshNetwork as apiRefreshNetwork,
  resumeAllDownloads as apiResumeAllDownloads,
  resumeDownload as apiResumeDownload,
  retryDownload as apiRetryDownload,
  startEdgeLogin,
  cancelEdgeLogin,
  updateSettings as apiUpdateSettings,
} from "../api";
import type {
  AuthStatus,
  DownloadBatchResponse,
  DownloadResult,
  Job,
  JobStatus,
  LoginState,
  NetworkStatus,
  Settings,
  SettingsMeta,
} from "../types";
import { notifyDesktop } from "../desktop";
import { useToast } from "./ToastContext";

import { updateApi, type UpdateInfo } from "../api";

interface AppContextValue {
  updateInfo: UpdateInfo | null;
  setUpdateInfo: (info: UpdateInfo) => void;
  settings: Settings | null;
  meta: SettingsMeta | null;
  auth: AuthStatus | null;
  jobs: Job[];
  queuePaused: boolean;
  feedUnread: number;
  networkStatus: NetworkStatus | null;
  loginOpen: boolean;
  bootError: string | null;
  libraryRevision: number;
  resolvedTheme: "light" | "dark";
  privacyLocked: boolean;
  wallpaperWarning:string;
  commandOpen: boolean;
  openLogin: () => void;
  closeLogin: () => void;
  refreshAuth: (force?: boolean) => Promise<void>;
  startLogin: () => Promise<void>;
  cancelLogin: () => Promise<void>;
  logout: () => Promise<void>;
  updateSettings: (patch: Partial<Settings>) => Promise<Settings>;
  requestDownload: (workId: number) => Promise<DownloadResult>;
  retryDownload: (jobId: string) => Promise<Job>;
  openFolder: (path: string) => Promise<void>;
  openUrl: (url: string) => Promise<void>;
  refreshJobs: () => Promise<void>;
  refreshFeedUnread: () => Promise<void>;
  refreshNetwork: () => Promise<void>;
  refreshSettings: () => Promise<void>;
  lockApp: () => boolean;
  unlockApp: () => void;
  openCommand: () => void;
  closeCommand: () => void;
  markFeedRead: (workIds?: number[]) => Promise<void>;
  requestBatchDownload: (workIds: number[]) => Promise<DownloadBatchResponse>;
  pauseAllDownloads: () => Promise<void>;
  resumeAllDownloads: () => Promise<void>;
  pauseJob: (jobId: string) => Promise<void>;
  resumeJob: (jobId: string) => Promise<void>;
  cancelJob: (jobId: string) => Promise<void>;
  moveJob: (jobId: string, direction: "up" | "down") => Promise<void>;
}

const AppContext = createContext<AppContextValue | null>(null);

function isActiveStatus(status: JobStatus | undefined): boolean {
  return status === "queued" || status === "running" || status === "paused";
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}

function fallbackAuth(login: LoginState): AuthStatus {
  return {
    logged_in: false,
    user: null,
    warning: null,
    login,
  };
}

export function AppProvider({ children }: { children: ReactNode }) {
  const { toast } = useToast();
  const [settings, setSettings] = useState<Settings | null>(null);
  const [meta, setMeta] = useState<SettingsMeta | null>(null);
  const [auth, setAuth] = useState<AuthStatus | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [queuePaused, setQueuePaused] = useState(false);
  const [feedUnread, setFeedUnread] = useState(0);
  const [networkStatus, setNetworkStatus] = useState<NetworkStatus | null>(null);
  const [loginOpen, setLoginOpen] = useState(false);
  const [bootError, setBootError] = useState<string | null>(null);
  const [libraryRevision, setLibraryRevision] = useState(0);
  const [resolvedTheme, setResolvedTheme] = useState<"light" | "dark">("light");
  const [privacyLocked, setPrivacyLocked] = useState(false);
  const [wallpaperWarning,setWallpaperWarning]=useState("");
  useEffect(()=>{
    if(!privacyLocked) {setWallpaperWarning("");return;}
    let alive=true;
    rotation("lock").then(()=>{if(alive)setWallpaperWarning("");}).catch(()=>{
      if(alive)setWallpaperWarning("桌面保护未完全生效，请检查显示器。");
    });
    return ()=>{alive=false;};
  },[privacyLocked]);
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo | null>(null);
  useEffect(() => {
    document.documentElement.dataset.fontSize = settings?.font_size ?? "standard";
  }, [settings?.font_size]);

  useEffect(() => {
    if (privacyLocked || !settings?.auto_check_updates) return;
    let active = true;
    async function refresh() {
      try {
        const info = await updateApi.check();
        if (active) setUpdateInfo(info);
      } catch {
        // A later check can retry after the local service reconnects.
      }
    }
    void refresh();
    const timer = window.setInterval(refresh, 30 * 60 * 1000);
    return () => { active = false; window.clearInterval(timer); };
  }, [settings?.auto_check_updates, privacyLocked]);

  useEffect(() => {
    if (updateInfo?.download?.state !== "downloading") return;
    let active = true;
    const timer = window.setInterval(async () => {
      try {
        const info = await updateApi.state();
        if (active) setUpdateInfo(info);
      } catch {
        // Keep polling while the download is active.
      }
    }, 900);
    return () => { active = false; window.clearInterval(timer); };
  }, [updateInfo?.download?.state]);

  const [commandOpen, setCommandOpen] = useState(false);
  const previousJobs = useRef<Map<string, JobStatus> | null>(null);

  const applyJobs = useCallback(
    (next: Job[]) => {
      const previous = previousJobs.current;
      if (previous) {
        for (const job of next) {
          const before = previous.get(job.id);
          if (
            isActiveStatus(before) &&
            (job.status === "completed" ||
              job.status === "failed" ||
              job.status === "cancelled")
          ) {
            if (job.status === "completed") {
              toast(`下载完成：${job.title}`, "success");
              setLibraryRevision((value) => value + 1);
              if (settings?.notifications_enabled && !privacyLocked) {
                notifyDesktop("Pixiv Studio", `下载完成：${job.title}`);
              }
            } else {
              if (job.status === "failed") {
                toast(`下载失败：${job.title}`, "error");
                if (settings?.notifications_enabled && !privacyLocked) {
                  notifyDesktop("Pixiv Studio", `下载失败：${job.title}`);
                }
              } else if (job.status === "cancelled") {
                toast(`已取消：${job.title}`, "info");
              }
            }
          }
        }
      }
      previousJobs.current = new Map(next.map((job) => [job.id, job.status]));
      setJobs(next);
    },
    [privacyLocked, settings?.notifications_enabled, toast],
  );

  const refreshJobs = useCallback(async () => {
    try {
      const data = await getDownloads();
      applyJobs(data.jobs);
      setQueuePaused(Boolean(data.queue_paused));
    } catch {
      // Polling should be quiet; pages display their own errors.
    }
  }, [applyJobs]);

  useEffect(() => {
    let disposed = false;
    let timer = 0;
    const tick = async () => {
      let delay = 5000;
      try {
        const data = await getDownloads();
        if (!disposed) {
          applyJobs(data.jobs);
          setQueuePaused(Boolean(data.queue_paused));
          const active = data.jobs.some(
            (job) => job.status === "queued" || job.status === "running",
          );
          delay = active ? 1000 : 5000;
        }
      } catch {
        // Keep polling quietly.
      } finally {
        if (!disposed) timer = window.setTimeout(tick, delay);
      }
    };
    tick();
    return () => {
      disposed = true;
      window.clearTimeout(timer);
    };
  }, [applyJobs]);

  const refreshFeedUnread = useCallback(async () => {
    if (!auth?.logged_in) {
      setFeedUnread(0);
      return;
    }
    try {
      const data = await getFeedUnread();
      setFeedUnread(Number(data.unread) || 0);
    } catch {
      // Unread count is non-critical.
    }
  }, [auth?.logged_in]);

  const refreshNetwork = useCallback(async () => {
    try {
      const result = await apiRefreshNetwork();
      setNetworkStatus(result);
    } catch {
      // Keep the last known status on transient failures.
    }
  }, []);

  useEffect(() => {
    let disposed = false;
    const tick = async () => {
      try {
        const result = await getNetworkStatus();
        if (!disposed) setNetworkStatus(result);
      } catch {
        // The proxy monitor is best-effort; the page still works locally.
      }
    };
    tick();
    const timer = window.setInterval(tick, 15000);
    return () => {
      disposed = true;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    if (!auth?.logged_in) {
      setFeedUnread(0);
      return;
    }
    setFeedUnread(0);
    let disposed = false;
    const tick = async () => {
      try {
        const data = await getFeedUnread();
        if (!disposed) setFeedUnread(Number(data.unread) || 0);
      } catch {
        // Keep the previous count on transient failures.
      }
    };
    tick();
    const timer = window.setInterval(tick, 30000);
    return () => {
      disposed = true;
      window.clearInterval(timer);
    };
  }, [auth?.logged_in,auth?.user?.id]);

  const refreshAuth = useCallback(async (force = false) => {
    const status = await getAuthStatus(force);
    setAuth(status);
  }, []);

  useEffect(() => {
    refreshAuth().catch(() => undefined);
  }, [refreshAuth]);

  useEffect(() => {
    const delay = auth?.login?.state === "waiting" ? 1500 : 15000;
    const timer = window.setInterval(() => {
      refreshAuth().catch(() => undefined);
    }, delay);
    return () => window.clearInterval(timer);
  }, [auth?.login?.state, refreshAuth]);

  useEffect(() => {
    let cancelled = false;
    getSettings()
      .then((data) => {
        if (cancelled) return;
        setSettings(data.settings);
        setMeta(data.meta);
        setBootError(null);
        if (data.settings.privacy_lock && data.settings.privacy_pin_set) {
          setPrivacyLocked(true);
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setBootError(error instanceof Error ? error.message : "无法读取应用设置");
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const preference = settings?.theme ?? "light";
      const actual =
        preference === "system" ? (query.matches ? "dark" : "light") : preference;
      document.documentElement.dataset.theme = actual;
      setResolvedTheme(actual);
    };
    apply();
    query.addEventListener("change", apply);
    return () => query.removeEventListener("change", apply);
  }, [settings?.theme]);

  const openLogin = useCallback(() => setLoginOpen(true), []);
  const closeLogin = useCallback(() => setLoginOpen(false), []);
  const refreshSettings = useCallback(async () => {
    const data = await getSettings();
    setSettings(data.settings);
    setMeta(data.meta);
  }, []);
  const lockApp = useCallback(() => {
    if (!settings?.privacy_pin_set) return false;
    setCommandOpen(false);
    setPrivacyLocked(true);
    return true;
  }, [settings?.privacy_pin_set]);
  const unlockApp = useCallback(() => setPrivacyLocked(false), []);
  const openCommand = useCallback(() => {
    if (!privacyLocked) setCommandOpen(true);
  }, [privacyLocked]);
  const closeCommand = useCallback(() => setCommandOpen(false), []);

  const startLogin = useCallback(async () => {
    const data = await startEdgeLogin();
    setAuth((previous) =>
      previous ? { ...previous, login: data.login } : fallbackAuth(data.login),
    );
    refreshAuth(true).catch(() => undefined);
  }, [refreshAuth]);

  const cancelLogin = useCallback(async () => {
    const data = await cancelEdgeLogin();
    setAuth((previous) =>
      previous ? { ...previous, login: data.login } : previous,
    );
  }, []);

  const logout = useCallback(async () => {
    const data = await apiLogout();
    setAuth(data);
    toast("已退出 Pixiv 登录", "info");
  }, [toast]);

  const updateSettings = useCallback(async (patch: Partial<Settings>) => {
    const data = await apiUpdateSettings(patch);
    setSettings(data.settings);
    setMeta(data.meta);
    return data.settings;
  }, []);

  const requestDownload = useCallback(
    async (workId: number) => {
      try {
        const result = await createDownload(workId);
        if (result.job) {
          previousJobs.current?.set(result.job.id, result.job.status);
          setJobs((current) => [
            result.job as Job,
            ...current.filter((job) => job.id !== result.job?.id),
          ]);
          toast("已加入下载队列", "success");
          void refreshJobs();
        }
        return result;
      } catch (error) {
        toast(error instanceof Error ? error.message : "下载请求失败", "error");
        throw error;
      }
    },
    [refreshJobs, toast],
  );

  const requestBatchDownload = useCallback(
    async (workIds: number[]) => {
      const result = await apiBatchDownload(workIds);
      const returned = result.results.map(item => item.job).filter((job): job is Job => !!job);
      if (returned.length) {
        for (const job of returned) previousJobs.current?.set(job.id, job.status);
        const incoming = new Map(returned.map(job => [job.id, job]));
        setJobs(current => [...incoming.values(), ...current.filter(job => !incoming.has(job.id))]);
      }
      void refreshJobs();
      return result;
    },
    [refreshJobs],
  );

  const pauseAllDownloads = useCallback(async () => {
    try {
      const data = await apiPauseAllDownloads();
      setQueuePaused(Boolean(data.queue_paused));
      await refreshJobs();
    } catch (error) {
      toast(error instanceof Error ? error.message : "暂停队列失败", "error");
      throw error;
    }
  }, [refreshJobs, toast]);

  const resumeAllDownloads = useCallback(async () => {
    try {
      const data = await apiResumeAllDownloads();
      setQueuePaused(Boolean(data.queue_paused));
      await refreshJobs();
    } catch (error) {
      toast(error instanceof Error ? error.message : "继续队列失败", "error");
      throw error;
    }
  }, [refreshJobs, toast]);

  const pauseJob = useCallback(
    async (jobId: string) => {
      try {
        await apiPauseDownload(jobId);
        await refreshJobs();
      } catch (error) {
        toast(error instanceof Error ? error.message : "暂停任务失败", "error");
        throw error;
      }
    },
    [refreshJobs, toast],
  );

  const resumeJob = useCallback(
    async (jobId: string) => {
      try {
        await apiResumeDownload(jobId);
        await refreshJobs();
      } catch (error) {
        toast(error instanceof Error ? error.message : "继续任务失败", "error");
        throw error;
      }
    },
    [refreshJobs, toast],
  );

  const cancelJob = useCallback(
    async (jobId: string) => {
      try {
        await apiCancelDownload(jobId);
        await refreshJobs();
      } catch (error) {
        toast(error instanceof Error ? error.message : "取消任务失败", "error");
        throw error;
      }
    },
    [refreshJobs, toast],
  );

  const moveJob = useCallback(
    async (jobId: string, direction: "up" | "down") => {
      try {
        await apiMoveDownload(jobId, direction);
        await refreshJobs();
      } catch (error) {
        toast(error instanceof Error ? error.message : "调整顺序失败", "error");
        throw error;
      }
    },
    [refreshJobs, toast],
  );

  const markFeedRead = useCallback(async (workIds?: number[]) => {
    try {
      const data = await apiMarkFeedRead(workIds);
      setFeedUnread(Number(data.unread) || 0);
    } catch {
      // Leave the unread count unchanged; the feed page will still work.
    }
  }, []);

  const retryDownload = useCallback(
    async (jobId: string) => {
      try {
        const data = await apiRetryDownload(jobId);
        previousJobs.current?.set(data.job.id, data.job.status);
        setJobs((current) => [
          data.job,
          ...current.filter((job) => job.id !== data.job.id),
        ]);
        toast("已重新加入下载队列", "success");
        return data.job;
      } catch (error) {
        toast(error instanceof Error ? error.message : "重试失败", "error");
        throw error;
      }
    },
    [toast],
  );

  const openFolder = useCallback(
    async (path: string) => {
      if (!path) return;
      try {
        await apiOpenFolder(path);
      } catch (error) {
        toast(error instanceof Error ? error.message : "无法打开文件夹", "error");
        throw error;
      }
    },
    [toast],
  );

  const openUrl = useCallback(
    async (url: string) => {
      if (!url) return;
      try {
        await apiOpenUrl(url);
      } catch (error) {
        toast(error instanceof Error ? error.message : "无法打开链接", "error");
        throw error;
      }
    },
    [toast],
  );

  const value = useMemo<AppContextValue>(
    () => ({
      settings,
      meta,
      auth,
      jobs,
      queuePaused,
      feedUnread,
      networkStatus,
      loginOpen,
      bootError,
      libraryRevision,
      resolvedTheme,
      updateInfo,
      setUpdateInfo,
      privacyLocked,wallpaperWarning,
      commandOpen,
      openLogin,
      closeLogin,
      refreshAuth,
      refreshSettings,
      lockApp,
      unlockApp,
      openCommand,
      closeCommand,
      startLogin,
      cancelLogin,
      logout,
      updateSettings,
      requestDownload,
      retryDownload,
      openFolder,
      openUrl,
      refreshJobs,
      refreshFeedUnread,
      refreshNetwork,
      markFeedRead,
      requestBatchDownload,
      pauseAllDownloads,
      resumeAllDownloads,
      pauseJob,
      resumeJob,
      cancelJob,
      moveJob,
    }),
    [
      settings,
      meta,
      auth,
      jobs,
      queuePaused,
      feedUnread,
      networkStatus,
      loginOpen,
      bootError,
      libraryRevision,
      resolvedTheme,
      updateInfo,
      setUpdateInfo,
      privacyLocked,wallpaperWarning,
      commandOpen,
      openLogin,
      closeLogin,
      refreshAuth,
      refreshSettings,
      lockApp,
      unlockApp,
      openCommand,
      closeCommand,
      startLogin,
      cancelLogin,
      logout,
      updateSettings,
      requestDownload,
      retryDownload,
      openFolder,
      openUrl,
      refreshJobs,
      refreshFeedUnread,
      refreshNetwork,
      markFeedRead,
      requestBatchDownload,
      pauseAllDownloads,
      resumeAllDownloads,
      pauseJob,
      resumeJob,
      cancelJob,
      moveJob,
    ],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}
