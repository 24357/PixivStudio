# Pixiv Studio

> 本地 Pixiv 作品归档、下载与壁纸工作台

当前最新版本：**v0.8.5**

- [下载最新安装包](https://github.com/24357/PixivStudio/releases/latest)
- [夸克网盘备用下载](https://pan.quark.cn/s/d3eca3ef9b5f)

本仓库是 **Pixiv Studio 的更新发布渠道**。它不放应用源代码，只提供安装包、后续更新包、自动更新清单和文档。

## 下载与更新

### 第一次安装

- 完整安装包：`installers/PixivStudio-Setup-0.8.5.exe`
- 也可以在 [Releases](https://github.com/24357/PixivStudio/releases) 中下载同名资产
- 安装程序按当前用户安装，不需要管理员权限；建议使用安装包，而不是手动复制文件

### 已有用户的后续更新

- 软件内自动更新：打开「设置 → 关于与帮助 → 软件更新」，点击「立即更新」；下载后会校验 SHA-256，再关闭应用、静默安装并重新打开
- 手动覆盖更新：退出应用后，用 `updates/PixivStudio.exe` 覆盖安装目录中的同名文件
- 压缩包更新：`updates/PixivStudio-0.8.5-Update.zip`
- 更新清单：`updates/latest.json`

自动更新优先读取 GitHub Releases 中的 `latest.json`，失败时会回退到 `updates/latest.json`。v0.8.5 和 **v0.8.1 更新引导版**都带有更新器；最早发布的 v0.8.0 / v0.8.1 没有更新器，需要手动安装一次带更新器的版本，之后才能自动更新。

### 两个发布站的文件分类

| 渠道 | 新人安装 | 后续更新 |
|---|---|---|
| GitHub | `installers/` 完整安装包与 Release 资产 | `updates/` 新版 `PixivStudio.exe`、更新 ZIP、`latest.json` |
| 夸克网盘 | 「新手安装」文件夹 | 「后续更新」文件夹 |

夸克网盘分享链接保持不变，更新时替换「新手安装」和「后续更新」中的文件。

## 这个仓库的定位

- **这不是源码仓库**，Pixiv Studio 的应用源代码不在本仓库。
- **这是公开的只读发布渠道**。除仓库所有者外，其他人只能查看、Fork 和下载，不能直接修改、推送或删除本仓库的内容。
- Issues、Wiki、Projects、Discussions 已关闭，反馈和交流请使用 QQ 讨论群。
- `main` 分支已开启保护：禁止强制推送和删除。

## 文档

- [隐私政策](PRIVACY.md)
- [使用教程](docs/USER_GUIDE.md)
- [更新机制说明](docs/UPDATE_PLAN.md)
- [v0.8.5 发布说明](docs/RELEASE_NOTES_0.8.5.md)

## 制作人

- 制作人：夕莉和她大肥鱼
- QQ 讨论群：117905035

## 使用声明

请仅用于自己有权访问、且仅用于个人备份的内容；遵守 Pixiv 的服务条款和版权要求。应用不会绕过付费内容、登录限制或 R-18 权限。
