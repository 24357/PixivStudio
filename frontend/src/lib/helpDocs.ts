import {
  APP_DISCLAIMER,
  APP_GITHUB_RELEASES_URL,
  APP_PRODUCER,
  APP_QQ_GROUP,
  APP_QUARK_URL,
  APP_RUNTIME,
  APP_TAGLINE,
  PRIVACY_STATEMENT,
} from "./about";

export type HelpBlock =
  | { type: "paragraph"; text: string }
  | { type: "bullets"; items: string[] }
  | { type: "steps"; items: string[] }
  | { type: "callout"; text: string; title?: string; tone?: "info" | "warning" };

export interface HelpSection {
  heading: string;
  blocks: HelpBlock[];
}

export interface HelpTopic {
  id: string;
  title: string;
  summary: string;
  icon: string;
  sections: HelpSection[];
}

export const HELP_TOPICS: HelpTopic[] = [
  {
    id: "start",
    title: "快速上手",
    summary: "第一次打开 Pixiv Studio，用五分钟完成登录、浏览、下载和壁纸设置。",
    icon: "start",
    sections: [
      {
        heading: "第一次使用",
        blocks: [
          {
            type: "steps",
            items: [
              "点右上角或左下角的「登录」，选择 Edge 登录。",
              "在「发现」中选择作者、关注、动态、榜单、搜索或收藏，找到想保存的作品。",
              "打开作者主页，使用多选把多期作品一起加入下载队列；动图请在「下载 → 动图」逐个下载。",
              "在「下载 → 队列」查看进度，可暂停、继续、取消或调整排队顺序。",
              "下载完成后，到「作品库 → 图片库」整理图片，或到「壁纸」设置桌面与软件背景。",
            ],
          },
          {
            type: "callout",
            title: "建议先确认两件事",
            text: "在「设置 → 下载与存储」确认下载根目录；在「设置 → 账号与网络」确认代理可用。首次打开图片库会扫描下载目录，已有缓存时会直接复用。",
          },
        ],
      },
      {
        heading: "界面怎么走",
        blocks: [
          {
            type: "paragraph",
            text: "左侧可直达首页、发现、下载、作品库、壁纸和设置。进入「发现」后，再在顶部切换作者、关注、动态、榜单、搜索和收藏。顶部搜索框是命令面板，在输入框外按 Ctrl+K 打开。",
          },
        ],
      },
      {
        heading: "文件保存在哪里",
        blocks: [
          {
            type: "bullets",
            items: [
              "原图、动图和 metadata.json 保存在你设置的下载根目录。",
              "登录会话、设置、数据库、缩略图缓存和日志保存在本机应用数据目录，不会上传。",
              "在「设置 → 关于与帮助」可以查看版本、数据目录、制作人和讨论群。",
            ],
          },
        ],
      },
    ],
  },
  {
    id: "login",
    title: "登录与网络",
    summary: "Edge 登录、代理检测和 R-18 可见性。",
    icon: "login",
    sections: [
      {
        heading: "登录方式",
        blocks: [
          {
            type: "bullets",
            items: [
              "通过 Edge 登录：应用会打开一个独立的 Pixiv 登录窗口，识别到有效会话后自动保存并关闭。",
            ],
          },
          {
            type: "paragraph",
            text: "应用不会保存 Pixiv 账号密码。登录 Cookie 使用 Windows DPAPI 加密后保存在本机 cookies.dat 中，退出登录会清除这些 Cookie。",
          },
        ],
      },
      {
        heading: "代理与网络检测",
        blocks: [
          {
            type: "paragraph",
            text: "设置 → 账号与网络支持自动检测、直接连接和手动代理。手动代理只支持 HTTP/HTTPS，不支持 SOCKS 和 PAC 脚本。",
          },
          {
            type: "callout",
            text: "如果 Pixiv 频繁返回 429 或无法加载，请先检查代理，再降低图片并发和并行任务数。应用会对限流进行退避重试。",
          },
        ],
      },
      {
        heading: "R-18 内容",
        blocks: [
          {
            type: "paragraph",
            text: "R-18 内容是否可见取决于你的 Pixiv 账号设置。应用不会绕过 Pixiv 的权限、登录限制或风控。",
          },
        ],
      },
    ],
  },
  {
    id: "download",
    title: "作者与作品下载",
    summary: "搜索作者、筛选作品、批量加入队列，以及原图和动图的保存方式。",
    icon: "download",
    sections: [
      {
        heading: "找到作者",
        blocks: [
          {
            type: "paragraph",
            text: "按 Ctrl+K 输入作者 ID 或主页链接打开作者页，粘贴作品链接可打开详情。作者页可按标题、标签、作品 ID、R-18、AI 标记和下载状态筛选，按日期或页数排序。",
          },
        ],
      },
      {
        heading: "下载作品",
        blocks: [
          {
            type: "bullets",
            items: [
              "单期下载：打开作品详情，点击「下载本期」。",
              "批量下载静态作品时，每批最多 100 项。超出时按提示分批提交，失败项会保留在本页，可展开查看原因并重试。可切换页面。未提交项在下载队列中继续提交或放弃。",
              "动图：在榜单、搜索、收藏、动态或作者页单独点击下载，任务会进入「下载 → 动图」。",
              "静态作品与动图的任务分开展示，但共用后台队列。",
            ],
          },
          {
            type: "paragraph",
            text: "原图会保存到下载根目录下的每期独立文件夹，默认模板是 {date}_{title}_{id}。文件夹名会自动处理 Windows 非法字符，每期还会生成 metadata.json。",
          },
        ],
      },
      {
        heading: "完整性与断点续传",
        blocks: [
          {
            type: "paragraph",
            text: "应用会逐页检查页数和图片可读性。关闭应用后重新打开会恢复未完成任务，已完成的图片会跳过。大页数作品需要较长时间，建议保持应用运行。",
          },
        ],
      },
    ],
  },
  {
    id: "queue",
    title: "下载队列与自动下载",
    summary: "并行任务、暂停继续、排队顺序、取消重试和关注动态自动下载规则。",
    icon: "queue",
    sections: [
      {
        heading: "队列控制",
        blocks: [
          {
            type: "bullets",
            items: [
              "全局暂停/继续会作用于所有正在运行的任务。",
              "单个任务可以暂停、继续或取消；取消后的任务可在历史记录中重试。",
              "排队中的任务可以上移或下移。",
              "设置 → 下载与存储可调整同时运行的下载任务数（1–4）和单任务图片并发。",
            ],
          },
        ],
      },
      {
        heading: "自动下载",
        blocks: [
          {
            type: "paragraph",
            text: "在「设置 → 下载与存储 → 自动下载」开启后，关注动态后台检查发现新作品时会自动加入下载队列。",
          },
          {
            type: "bullets",
            items: [
              "范围：全部关注作者，或仅选定作者。",
              "过滤：全部 / 仅 R-18 / 仅非 R-18、跳过 AI 作品、是否包含动图。",
              "只处理开启后新发现的作品，不会补下历史作品。",
              "目前规则按关注作者生效，按标签独立监听尚未实现。",
            ],
          },
          {
            type: "callout",
            text: "自动下载任务同样受并行任务数和图片并发限制；如果账号未登录、网络不可用或触发限流，任务会等待或失败重试。",
          },
        ],
      },
      {
        heading: "关注动态检查频率",
        blocks: [
          {
            type: "paragraph",
            text: "在「设置 → 外观与窗口 → 窗口与后台」调整检查频率。应用运行或驻留托盘时，后台会按间隔检查。",
          },
        ],
      },
    ],
  },
  {
    id: "images",
    title: "图片库与整理",
    summary: "统一索引、收藏/已看/隐藏、标签与备注、保存视图和批量整理。",
    icon: "images",
    sections: [
      {
        heading: "图片从哪里来",
        blocks: [
          {
            type: "paragraph",
            text: "图片库只读扫描下载根目录中的静态图片，包括旧目录和 Pixiv Studio 下载的图片。它不会导入或修改下载目录中的文件；路径、尺寸、作者、日期、合集等信息保存在本机 SQLite 索引中。",
          },
        ],
      },
      {
        heading: "视图与筛选",
        blocks: [
          {
            type: "bullets",
            items: [
              "合集视图按作者、日期和合集展示封面；图片视图逐张浏览。",
              "可以按作者、日期、合集、方向、分辨率和关键词筛选。",
              "关键词会匹配作者、合集名、作品 ID、文件名、标签和备注。",
              "收藏、已看和隐藏状态位于「更多筛选」中；隐藏图片可以排除、包含或只看隐藏。",
              "点击「视图」可以保存当前筛选条件，下次一键恢复。",
            ],
          },
        ],
      },
      {
        heading: "整理图片",
        blocks: [
          {
            type: "bullets",
            items: [
              "每张图片卡片底部可以收藏、标记已看、隐藏和编辑标签/备注。",
              "标签用逗号分隔，最多 20 个；备注最多 500 字。",
              "在图片视图点击「批量选择」，可以一次收藏、取消收藏、标记已看或隐藏多张图片。",
              "索引在后台增量刷新；在设置 → 系统与维护可以手动刷新或重建。",
            ],
          },
        ],
      },
    ],
  },
  {
    id: "wallpaper",
    title: "桌面壁纸与软件背景",
    summary: "桌面筛选、主显示器匹配、软件背景、左侧栏背景和查看器快捷键。",
    icon: "wallpaper",
    sections: [
      {
        heading: "两个标签页",
        blocks: [
          {
            type: "paragraph",
            text: "壁纸页分为「桌面壁纸」和「软件背景」。桌面壁纸用于 Windows 桌面，软件背景用于 Pixiv Studio 自身的主界面和左侧栏。",
          },
        ],
      },
      {
        heading: "设置桌面壁纸",
        blocks: [
          {
            type: "bullets",
            items: [
              "「只看适合当前桌面」会按主显示器分辨率和比例筛选。",
              "可以按作者、日期、合集、方向、分辨率与排序缩小范围。",
              "点击图片打开大图，再选择填充、完整显示、拉伸、居中或平铺。",
              "选择拉伸时会提示宽高比风险；选择填充时会提示裁剪与放大。",
              "应用前会显示桌面比例预览，确认后调用 Windows 系统接口更新壁纸。",
            ],
          },
        ],
      },
      {
        heading: "软件背景",
        blocks: [
          {
            type: "paragraph",
            text: "主界面背景作用于内容区和顶栏，左侧边栏背景独立设置。路径保存在设置中，重启后仍然生效；图片始终读取下载目录中的原图。",
          },
        ],
      },
      {
        heading: "查看器快捷键",
        blocks: [
          {
            type: "bullets",
            items: [
              "图片库中右键图片，或聚焦缩略图后按 Shift+F10 打开菜单。上下键选择，Enter 执行收藏、复制路径或打开目录，Esc 返回。",
              "图片库中点击或聚焦缩略图后按空格预览。双击全屏，滚轮缩放，拖动平移，1 原尺寸，0 适应窗口。",
              "F 切换收藏，I 查看信息，Ctrl+C 复制静态图片。",
              "左右方向键翻图，Esc 关闭。已识别作品可点连续阅读，按文件名自然顺序显示同目录各页，切回单页后可缩放。当前会话记住上次页码。",
              "图片空隙拖动框选，Ctrl 增减，Shift 连选。可批量追加标签、收藏，并撤销最近一次批量操作。",
              "在大图中可以直接设置为桌面壁纸或软件背景。",
            ],
          },
        ],
      },
    ],
  },
  {
    id: "command",
    title: "命令面板与快捷键",
    summary: "Ctrl+K 搜索本地图片、作者、作品和常用操作，不用在页面之间来回找。",
    icon: "command",
    sections: [
      {
        heading: "打开命令面板",
        blocks: [
          {
            type: "paragraph",
            text: "按 Ctrl+K，或点击顶部「搜索或跳转」输入框。输入内容后，结果会按作者、作品和本地图片分组显示。",
          },
        ],
      },
      {
        heading: "可以做什么",
        blocks: [
          {
            type: "bullets",
            items: [
              "输入作者 ID、作者主页链接或作品链接，直接打开作者或作品。",
              "输入关键词搜索缓存的作者、作品和本地图片。",
              "输入「壁纸」「图片库」「下载」「设置」「隐私」等中文关键词执行命令。",
              "在命令面板中暂停/继续下载、切换主题、锁定界面、打开使用教程和隐私政策。",
            ],
          },
          {
            type: "paragraph",
            text: "用 ↑ ↓ 选择，Enter 打开，Esc 关闭。",
          },
        ],
      },
      {
        heading: "其他快捷操作",
        blocks: [
          {
            type: "bullets",
            items: [
              "壁纸查看器：← → 翻图，Esc 关闭。",
              "登录窗口：完成 Pixiv 登录后会自动关闭。",
            ],
          },
        ],
      },
    ],
  },
  {
    id: "privacy",
    title: "隐私、数据与网络",
    summary: "Pixiv Studio 不收集任何用户数据；了解本地保存了什么，以及应用会连接哪些地址。",
    icon: "privacy",
    sections: [
      {
        heading: "隐私承诺",
        blocks: [
          {
            type: "callout",
            title: "隐私政策摘要",
            text: PRIVACY_STATEMENT,
          },
          {
            type: "paragraph",
            text: "Pixiv Studio 没有云端同步、统计、遥测、崩溃上报、广告或账号体系。它不会把你的配置、日志、下载记录或本地图片发送给开发者。",
          },
        ],
      },
      {
        heading: "本地保存的内容",
        blocks: [
          {
            type: "bullets",
            items: [
              "cookies.dat：Pixiv 登录 Cookie，使用 Windows DPAPI 加密后保存在本机。",
              "settings.json：界面、下载、自动下载、隐私 PIN 哈希等设置。",
              "pixivstudio.db：作者、作品、下载任务、关注动态、图片索引、收藏/标签/视图等本地数据。",
              "logs/app.log：运行日志；可能包含请求错误和本地路径，仅保存在本机。",
              "cache/images：缩略图缓存；edge_profiles：登录时的临时浏览器资料。",
              "下载目录：你主动下载的原图、动图和每期 metadata.json。",
            ],
          },
        ],
      },
      {
        heading: "应用会连接哪些地址",
        blocks: [
          {
            type: "bullets",
            items: [
              "www.pixiv.net：登录页、作者/作品数据、榜单、搜索、收藏、关注动态和作品详情。",
              "accounts.pixiv.net：登录流程中的账号/验证页面（由 Pixiv 登录跳转）。",
              "i.pximg.net、s.pximg.net：Pixiv 返回的图片、动图资源和默认头像地址。",
              "你手动配置的 HTTP/HTTPS 代理：如果启用代理，上述请求会经过代理。",
              "127.0.0.1：应用自己的本地后端和 WebView2 页面通信，不对局域网开放。",
            ],
          },
          {
            type: "paragraph",
            text: "软件更新会在后台读取 GitHub Releases 的 latest.json 更新清单，并在你确认后下载安装包。检查更新只发送版本、系统架构等必要请求头，不会发送账号、Cookie、下载记录或本地图片路径；你可以在设置中关闭自动检查。GitHub Releases 和夸克网盘按钮会调用系统浏览器打开外部页面。",
          },
          {
            type: "paragraph",
            text: "登录窗口使用 Microsoft Edge 内核；WebView2 运行库可能由 Microsoft 自身发起运行库更新或诊断连接。这类系统组件的行为由 Microsoft 控制，不属于 Pixiv Studio 发送的用户数据。",
          },
          {
            type: "callout",
            text: "应用不会发送使用统计或遥测；自动更新只连接 GitHub 的更新清单与安装包地址，下载完成后会在本机校验 SHA-256。",
          },
        ],
      },
      {
        heading: "隐私 PIN 能保护什么",
        blocks: [
          {
            type: "paragraph",
            text: "隐私 PIN 是应用界面锁：锁定后会遮住页面、缩略图和通知标题。它不会加密本地文件、数据库或下载目录，也不能替代 Windows 账号锁或磁盘加密。",
          },
        ],
      },
      {
        heading: "如何清除数据",
        blocks: [
          {
            type: "bullets",
            items: [
              "退出登录会清除应用保存的 Pixiv 会话。",
              "设置页可以清理缩略图缓存，不会删除已下载的原图。",
              "卸载默认保留本机数据。请先退出登录，备份需要的标签、备注和视图所在的 pixivstudio.db。下载目录可能含其他图片，清理时请逐项核对，避免整目录删除。",
              "删除前请确认已备份需要保留的图片和 metadata.json。",
            ],
          },
        ],
      },
      {
        heading: "第三方与联系",
        blocks: [
          {
            type: "bullets",
            items: [
              "Pixiv 服务本身的数据处理适用 Pixiv 的隐私政策与条款。",
              "Microsoft Edge / WebView2 的系统组件行为适用 Microsoft 的隐私声明。",
              `隐私或使用问题可以通过 QQ 讨论群 ${APP_QQ_GROUP} 联系制作人 ${APP_PRODUCER}。`,
            ],
          },
          {
            type: "paragraph",
            text: APP_DISCLAIMER,
          },
        ],
      },
    ],
  },
  {
    id: "faq",
    title: "常见问题",
    summary: "R-18、限流、索引扫描、自动下载和 WebView2 等使用问题的排查。",
    icon: "faq",
    sections: [
      {
        heading: "登录后仍看不到 R-18？",
        blocks: [
          {
            type: "paragraph",
            text: "请先在 Pixiv 账号设置中开启 R-18 显示，并在 Pixiv Studio 设置 → 账号与网络确认 R-18 可见。应用不会绕过 Pixiv 的权限或风控。",
          },
        ],
      },
      {
        heading: "下载很慢或出现 429？",
        blocks: [
          {
            type: "bullets",
            items: [
              "降低图片并发和并行下载任务数。",
              "检查代理是否可用；尝试自动检测或直接连接。",
              "429 是 Pixiv 限流，应用会退避重试，请稍后再继续。",
            ],
          },
        ],
      },
      {
        heading: "图片库第一次打开很慢？",
        blocks: [
          {
            type: "paragraph",
            text: "第一次需要扫描下载目录并写入索引，图片越多耗时越长。之后会复用缓存，并在后台增量刷新。设置 → 系统与维护可以查看索引数量和手动刷新。",
          },
        ],
      },
      {
        heading: "自动下载没有触发？",
        blocks: [
          {
            type: "bullets",
            items: [
              "确认已登录、关注动态检查已启用，并等待下次后台检查。",
              "自动下载只处理开启后新发现的作品，不会补下历史作品。",
              "检查自动下载范围、R-18 过滤、跳过 AI 和动图设置。",
              "关注动态检查有间隔，可在设置 → 外观与窗口调整。",
            ],
          },
        ],
      },
      {
        heading: "启动失败或窗口空白？",
        blocks: [
          {
            type: "bullets",
            items: [
              "查看弹窗中的失败阶段。窗口显示异常时检查 WebView2，本地服务异常时先退出残留窗口并重试。",
              "查看 %LOCALAPPDATA%\\PixivStudio\\logs\\app.log。",
              "如果刚更换了下载目录或代理，先在设置中恢复一个可用路径。",
            ],
          },
        ],
      },
    ],
  },
  {
    id: "about",
    title: "关于与制作",
    summary: "软件说明、制作人、讨论群、运行环境和版权声明。",
    icon: "about",
    sections: [
      {
        heading: "关于 Pixiv Studio",
        blocks: [
          {
            type: "paragraph",
            text: `${APP_TAGLINE}。${APP_PRODUCER}制作，支持批量下载原图、整理图片和浏览画师新作。`,
          },
          {
            type: "bullets",
            items: [
              `制作人：${APP_PRODUCER}`,
              `QQ 讨论群：${APP_QQ_GROUP}`,
              `运行环境：${APP_RUNTIME}`,
              "更新渠道：GitHub Releases（软件内自动更新）与夸克网盘（手动下载）",
              "本地后端只监听 127.0.0.1，不对局域网开放。",
            ],
          },
          {
            type: "bullets",
            items: [
              `GitHub Releases：${APP_GITHUB_RELEASES_URL}`,
              `夸克网盘：${APP_QUARK_URL}`,
            ],
          },
        ],
      },
      {
        heading: "使用声明",
        blocks: [
          {
            type: "paragraph",
            text: APP_DISCLAIMER,
          },
          {
            type: "callout",
            text: "如果软件对你有帮助，欢迎在讨论群里反馈问题、分享使用经验和提出改进建议。",
          },
        ],
      },
    ],
  },
];
