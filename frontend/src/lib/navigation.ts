import {
  House,
  Download,
  FolderOpen,
  Image,
  Images,
  Settings2,
  type LucideIcon,
} from "lucide-react";

export interface HubTab {
  to: string;
  label: string;
  match: (pathname: string) => boolean;
}

export interface Hub {
  id: "home" | "discover" | "downloads" | "library" | "wallpaper" | "settings";
  label: string;
  icon: LucideIcon;
  to: string;
  match: (pathname: string) => boolean;
  tabs?: HubTab[];
}

const exact = (path: string) => (pathname: string) => pathname === path;

export const HUBS: Hub[] = [
  { id: "home", label: "首页", icon: House, to: "/", match: exact("/") },
  {
    id: "discover",
    label: "发现",
    icon: Images,
    to: "/rankings",
    match: (pathname) =>
      pathname === "/authors" ||
      pathname.startsWith("/author/") ||
      ["/following", "/feed", "/rankings", "/search", "/bookmarks"].includes(
        pathname,
      ),
    tabs: [
      {
        to: "/authors",
        label: "作者",
        match: (pathname) =>
          pathname === "/authors" || pathname.startsWith("/author/"),
      },
      { to: "/following", label: "关注", match: exact("/following") },
      { to: "/feed", label: "动态", match: exact("/feed") },
      { to: "/rankings", label: "榜单", match: exact("/rankings") },
      { to: "/search", label: "搜索", match: exact("/search") },
      { to: "/bookmarks", label: "收藏", match: exact("/bookmarks") },
    ],
  },
  {
    id: "downloads",
    label: "下载",
    icon: Download,
    to: "/downloads",
    match: (pathname) =>
      pathname === "/downloads" || pathname === "/ugoira",
    tabs: [
      { to: "/downloads", label: "队列", match: exact("/downloads") },
      { to: "/ugoira", label: "动图", match: exact("/ugoira") },
    ],
  },
  {
    id: "library",
    label: "作品库",
    icon: FolderOpen,
    to: "/library/images",
    match: (pathname) => pathname.startsWith("/library"),
    tabs: [
      {
        to: "/library/images",
        label: "图片库",
        match: (pathname) =>
          pathname === "/library/images" ||
          pathname.startsWith("/library/images/"),
      },
      { to: "/library", label: "下载作品", match: exact("/library") },
    ],
  },
  {
    id: "wallpaper",
    label: "壁纸",
    icon: Image,
    to: "/wallpaper",
    match: exact("/wallpaper"),
  },
  {
    id: "settings",
    label: "设置",
    icon: Settings2,
    to: "/settings",
    match: (pathname) =>
      pathname === "/settings" || pathname.startsWith("/settings/"),
  },
];

export function activeHub(pathname: string): Hub | undefined {
  return HUBS.find((hub) => hub.match(pathname));
}

export function activeHubTab(hub: Hub | undefined, pathname: string): HubTab | undefined {
  return hub?.tabs?.find((tab) => tab.match(pathname));
}
