import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import {
  Bell,
  BookOpen,
  Bookmark,
  Download,
  ExternalLink,
  Film,
  FolderOpen,
  Image,
  Images,
  Info,
  Lock,
  Moon,
  Pause,
  Play,
  Search,
  Settings,
  ShieldCheck,
  Sun,
  TrendingUp,
  Users,
  type LucideIcon,
} from "lucide-react";
import { getGlobalSearch, resolveAuthor } from "../api";
import { useApp } from "../context/AppContext";
import { useToast } from "../context/ToastContext";
import { APP_GITHUB_RELEASES_URL, APP_QUARK_URL } from "../lib/about";
import { getErrorMessage } from "../lib/format";
import type { GlobalSearchResponse, WallpaperImage } from "../types";
import { Spinner, SmartImage } from "./ui";

interface Entry {
  key: string;
  label: string;
  subtitle?: string;
  icon?: LucideIcon;
  thumbnail?: ReactNode;
  kind: "command" | "author" | "work" | "media";
  run: () => void;
  keywords?: string;
}

interface Section {
  label: string;
  entries: Entry[];
}

function mediaSubtitle(item: WallpaperImage): string {
  const page = /_p(\d+)/.exec(item.file_name)?.[1];
  return [
    item.gallery_label,
    item.author_name,
    page ? `p${page}` : item.file_name,
    item.date_local,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function CommandPalette() {
  const {
    commandOpen,
    openCommand,
    closeCommand,
    resolvedTheme,
    updateSettings,
    pauseAllDownloads,
    resumeAllDownloads,
    lockApp,
    openUrl,
  } = useApp();
  const navigate = useNavigate();
  const { toast } = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<GlobalSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.isComposing || event.keyCode === 229 || event.defaultPrevented ||
          document.querySelector(".modal-layer, .image-menu, .reader-layer") ||
          (event.target instanceof HTMLElement && event.target.closest("input,textarea,select,[contenteditable=true]"))) return;
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        openCommand();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [openCommand]);

  useEffect(() => {
    if (!commandOpen) return;
    setQuery("");
    setResult(null);
    setSearchError("");
    setActiveIndex(0);
    const previous = document.body.classList.contains("modal-open");
    document.body.classList.add("modal-open");
    window.requestAnimationFrame(() => inputRef.current?.focus());
    return () => {
      if (!previous) document.body.classList.remove("modal-open");
    };
  }, [commandOpen]);

  useEffect(() => {
    if (!commandOpen) return;
    const text = query.trim();
    if (!text) {
      setResult(null);
      setLoading(false);
      setSearchError("");
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      setSearchError("");
      getGlobalSearch(text, controller.signal)
        .then((response) => {
          if (controller.signal.aborted) return;
          setResult(response);
        })
        .catch((failure) => {
          if (controller.signal.aborted) return;
          setResult(null);
          setSearchError(getErrorMessage(failure));
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, 160);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [commandOpen, query]);

  useEffect(() => {
    if (!commandOpen) return;
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closeCommand();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [closeCommand, commandOpen]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query, result]);

  const commands = useMemo<Entry[]>(() => {
    const close = closeCommand;
    const go = (path: string) => () => {
      close();
      navigate(path);
    };
    return [
      {
        key: "open-wallpaper",
        label: "打开壁纸",
        subtitle: "按作者、日期、合集找图，设置桌面或软件背景",
        icon: Image,
        kind: "command",
        run: go("/wallpaper"),
        keywords: "壁纸 wallpaper 背景",
      },
      {
        key: "open-images",
        label: "打开图片库",
        subtitle: "浏览、收藏、标签和批量整理本地图片",
        icon: FolderOpen,
        kind: "command",
        run: go("/library/images"),
        keywords: "图片库 媒体库 收藏 标签",
      },
      {
        key: "open-authors",
        label: "作者浏览",
        subtitle: "查看作者主页与作品",
        icon: Users,
        kind: "command",
        run: go("/"),
        keywords: "作者 主页",
      },
      {
        key: "download-settings",
        label: "下载设置",
        subtitle: "更改保存目录、并发数和自动下载规则",
        icon: FolderOpen,
        kind: "command",
        run: go("/settings?category=downloads"),
        keywords: "路径 文件夹 下载目录 存储",
      },
      {
        key: "open-downloads",
        label: "下载队列",
        subtitle: "查看正在下载和排队任务",
        icon: Download,
        kind: "command",
        run: go("/downloads"),
        keywords: "下载 队列 任务",
      },
      {
        key: "open-feed",
        label: "关注动态",
        subtitle: "查看关注作者的新作品",
        icon: Bell,
        kind: "command",
        run: go("/feed"),
        keywords: "关注 动态 更新",
      },
      {
        key: "open-rankings",
        label: "热门榜单",
        subtitle: "今日 / 本周 / 本月榜单",
        icon: TrendingUp,
        kind: "command",
        run: go("/rankings"),
        keywords: "榜单 热门 排行",
      },
      {
        key: "open-bookmarks",
        label: "我的收藏",
        subtitle: "查看 Pixiv 账号收藏",
        icon: Bookmark,
        kind: "command",
        run: go("/bookmarks"),
        keywords: "收藏 Pixiv 书签",
      },
      {
        key: "open-ugoira",
        label: "动图",
        subtitle: "动图队列与已下载动图",
        icon: Film,
        kind: "command",
        run: go("/ugoira"),
        keywords: "动图 ugoira",
      },
      {
        key: "open-downloaded",
        label: "下载作品",
        subtitle: "查看通过 Pixiv Studio 下载完成的作品",
        icon: FolderOpen,
        kind: "command",
        run: go("/library"),
        keywords: "本地作品 下载作品",
      },
      {
        key: "open-settings",
        label: "设置",
        subtitle: "账号、网络、下载、自动下载、隐私",
        icon: Settings,
        kind: "command",
        run: go("/settings"),
        keywords: "设置 配置",
      },
      {
        key: "open-help",
        label: "打开使用教程",
        subtitle: "登录、下载、图片库、壁纸与隐私的使用说明",
        icon: BookOpen,
        kind: "command",
        run: go("/settings/help"),
        keywords: "教程 文档 帮助 使用说明 help guide",
      },
      {
        key: "open-privacy",
        label: "查看隐私政策",
        subtitle: "不收集用户数据；查看本地保存内容和网络连接清单",
        icon: ShieldCheck,
        kind: "command",
        run: go("/settings/help?topic=privacy"),
        keywords: "隐私 数据 网络 政策 privacy",
      },
      {
        key: "open-about",
        label: "关于 Pixiv Studio",
        subtitle: "版本、制作人、讨论群与软件说明",
        icon: Info,
        kind: "command",
        run: go("/settings?category=about"),
        keywords: "关于 制作人 夕莉 讨论群 QQ 版本 about",
      },
      {
        key: "open-github-releases",
        label: "打开 GitHub 发布页",
        subtitle: "下载最新安装包和更新说明",
        icon: ExternalLink,
        kind: "command",
        run: () => {
          close();
          void openUrl(APP_GITHUB_RELEASES_URL);
        },
        keywords: "更新 下载 github release 安装包 渠道",
      },
      {
        key: "open-quark-drive",
        label: "打开夸克网盘",
        subtitle: "备用下载渠道，手动获取最新版本",
        icon: ExternalLink,
        kind: "command",
        run: () => {
          close();
          void openUrl(APP_QUARK_URL);
        },
        keywords: "更新 下载 夸克 网盘 安装包 渠道",
      },
      {
        key: "pause-queue",
        label: "暂停下载队列",
        subtitle: "暂停所有正在运行的下载任务",
        icon: Pause,
        kind: "command",
        run: () => {
          close();
          void pauseAllDownloads();
        },
        keywords: "暂停 下载 队列",
      },
      {
        key: "resume-queue",
        label: "继续下载队列",
        subtitle: "恢复被全局暂停的下载任务",
        icon: Play,
        kind: "command",
        run: () => {
          close();
          void resumeAllDownloads();
        },
        keywords: "继续 下载 队列",
      },
      {
        key: "toggle-theme",
        label: resolvedTheme === "dark" ? "切换到浅色主题" : "切换到深色主题",
        subtitle: "切换界面主题",
        icon: resolvedTheme === "dark" ? Sun : Moon,
        kind: "command",
        run: () => {
          close();
          void updateSettings({ theme: resolvedTheme === "dark" ? "light" : "dark" });
        },
        keywords: "主题 深色 浅色 theme",
      },
      {
        key: "lock-app",
        label: "锁定界面",
        subtitle: "立即隐藏页面，需要隐私 PIN 解锁",
        icon: Lock,
        kind: "command",
        run: () => {
          close();
          if (!lockApp()) {
            toast("请先在「设置 → 外观与窗口」中设置隐私 PIN", "info");
          }
        },
        keywords: "锁定 隐私 隐藏 lock",
      },
    ];
  }, [
    closeCommand,
    lockApp,
    navigate,
    openUrl,
    pauseAllDownloads,
    resolvedTheme,
    resumeAllDownloads,
    toast,
    updateSettings,
  ]);

  const sections = useMemo<Section[]>(() => {
    const text = query.trim().toLocaleLowerCase();
    const commandEntries = commands.filter((command) => {
      if (!text) return true;
      return `${command.label} ${command.keywords || ""}`
        .toLocaleLowerCase()
        .includes(text);
    });
    const specialEntries: Entry[] = [];
    if (
      text &&
      (/^\d+$/.test(text) ||
        text.includes("pixiv.net") ||
        text.includes("users/") || text.includes("artworks/"))
    ) {
      const isArtwork = /artworks\/\d+/.test(text);
      specialEntries.push({
        key: "open-author-input",
        label: `打开${isArtwork ? "作品" : "作者"}：${query.trim()}`,
        subtitle: isArtwork ? "打开作品详情，预览或下载原图" : "解析作者 ID / 主页链接",
        icon: ExternalLink,
        kind: "command",
        run: () => {
          closeCommand();
          const input = query.trim();
          resolveAuthor(input)
            .then(({ author_id, work_id }) => {
              const suffix = work_id ? "?work=" + work_id : "";
              navigate("/author/" + author_id + suffix);
            })
            .catch((failure) => toast(getErrorMessage(failure), "error"));
        },
      });
    }
    const resultSections: Section[] = [];
    if (result?.authors.length) {
      resultSections.push({
        label: "作者",
        entries: result.authors.map((author) => ({
          key: `author-${author.id}`,
          label: author.name || `作者 ${author.id}`,
          subtitle: `作者 ID ${author.id} · ${author.works_count || 0} 期作品`,
          thumbnail: (
            <SmartImage
              src={author.avatar_url}
              alt={author.name}
              fallback={<Images size={15} />}
            />
          ),
          kind: "author",
          run: () => {
            closeCommand();
            navigate(`/author/${author.id}`);
          },
        })),
      });
    }
    if (result?.works.length) {
      resultSections.push({
        label: "作品",
        entries: result.works.map((work) => ({
          key: `work-${work.id}`,
          label: work.title || `作品 ${work.id}`,
          subtitle: `${work.author_name || "未知作者"} · ${work.id}`,
          thumbnail: (
            <SmartImage
              src={work.thumb_url}
              alt={work.title}
              fallback={<Images size={15} />}
            />
          ),
          kind: "work",
          run: () => {
            closeCommand();
            navigate(`/author/${work.author_id}?work=${work.id}`);
          },
        })),
      });
    }
    if (result?.media.length) {
      resultSections.push({
        label: "全部图库 · 已索引图片",
        entries: result.media.map((item) => ({
          key: "media-"+item.gallery_id+"-"+item.path,
          label: item.title || item.file_name || "本地图片",
          subtitle: mediaSubtitle(item),
          thumbnail: (
            <SmartImage
              src={item.thumb_url}
              alt={item.title}
              fallback={<Image size={15} />}
            />
          ),
          kind: "media",
          run: () => {
            closeCommand();
            navigate("/library/images?"+new URLSearchParams({q:item.file_name,source:item.gallery_id??"",folder:item.folder}).toString());
          },
        })),
      });
    }
    const commandSection: Section[] = [];
    if (specialEntries.length) {
      commandSection.push({ label: "打开", entries: specialEntries });
    }
    if (commandEntries.length) {
      commandSection.push({ label: "命令", entries: commandEntries });
    }
    return [...commandSection, ...resultSections];
  }, [closeCommand, commands, navigate, query, result, toast]);

  const entries = useMemo(
    () => sections.flatMap((section) => section.entries),
    [sections],
  );

  useEffect(() => {
    if (activeIndex >= entries.length) setActiveIndex(0);
    const node = document.getElementById(`command-item-${activeIndex}`);
    node?.scrollIntoView({ block: "nearest" });
  }, [activeIndex, entries.length]);

  if (!commandOpen) return null;

  function runEntry(entry: Entry | undefined) {
    if (!entry) return;
    entry.run();
  }

  function handleInputKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeCommand();
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((index) => (entries.length ? (index + 1) % entries.length : 0));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((index) =>
        entries.length ? (index - 1 + entries.length) % entries.length : 0,
      );
    } else if (event.key === "Enter") {
      event.preventDefault();
      runEntry(entries[activeIndex] ?? entries[0]);
    }
  }

  let cursor = 0;
  return createPortal(
    <div className="command-layer" role="dialog" aria-modal="true" aria-label="命令面板">
      <div className="command-backdrop" onMouseDown={closeCommand} />
      <div className="command-panel">
        <div className="command-search">
          <Search size={18} />
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => { setActiveIndex(0); setQuery(event.target.value); }}
            onKeyDown={handleInputKeyDown}
            placeholder="粘贴作品链接、作者 ID，或搜索本地图片和命令…"
            aria-label="搜索或输入命令"
            spellCheck={false}
          />
          {loading ? <Spinner /> : <kbd>Esc</kbd>}
        </div>
        <div className="command-results">
          {searchError ? (
            <div className="command-empty">搜索失败：{searchError}</div>
          ) : null}
          {!searchError && sections.length === 0 && !loading ? (
            <div className="command-empty">没有匹配结果</div>
          ) : null}
          {!searchError &&
            sections.map((section) => (
              <div className="command-section" key={section.label}>
                <div className="command-section-label">{section.label}</div>
                {section.entries.map((entry) => {
                  const index = cursor++;
                  const active = index === activeIndex;
                  const Icon = entry.icon;
                  return (
                    <button
                      type="button"
                      key={entry.key}
                      id={`command-item-${index}`}
                      className={`command-item${active ? " is-active" : ""}`}
                      onMouseEnter={() => setActiveIndex(index)}
                      onClick={() => runEntry(entry)}
                    >
                      <span className={`command-item-icon command-item-icon--${entry.kind}`}>
                        {entry.thumbnail || (Icon ? <Icon size={16} /> : <Search size={16} />)}
                      </span>
                      <span className="command-item-copy">
                        <strong>{entry.label}</strong>
                        {entry.subtitle ? <span>{entry.subtitle}</span> : null}
                      </span>
                    </button>
                  );
                })}
              </div>
            ))}
          {loading && sections.length === 0 ? (
            <div className="command-empty">
              <Spinner /> 正在搜索…
            </div>
          ) : null}
        </div>
        <div className="command-footer">
          <span>↑ ↓ 选择</span>
          <span>Enter 打开</span>
          <span>Esc 关闭</span>
        </div>
      </div>
    </div>,
    document.body,
  );
}
