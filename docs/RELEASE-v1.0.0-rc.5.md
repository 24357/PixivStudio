# PixivStudio v1.0.0-rc.5｜P 站图片下载与整理工具

PixivStudio 是一款开源的 Pixiv（P 站）图片下载与整理工具。你可以批量下载原图、单独下载动图，用标签和收藏整理作品，也可以直接浏览榜单、搜索作品、查看关注画师的更新。

本次提供 Windows x64 预发布版与对应源码。稳定版用户可继续使用[原稳定通道](https://github.com/24357/PixivStudio/releases/latest)。

**先备份，再试用。** 此版本与旧版使用相同的默认用户数据目录和安装标识。解压版也会使用现有数据。请先完全退出旧版，备份用户目录及原图，首次试用推荐按[隔离试用说明](https://github.com/24357/PixivStudio/blob/v1.0.0-rc.5/使用说明.md#隔离试用)设置独立目录。回退前恢复旧版对应备份。

## 选哪个附件

- `PixivStudio-v1.0.0-rc.5-win-x64.zip`　解压后运行 PixivStudio.exe。保留旁边的说明和许可文件。
- `PixivStudio-Setup-v1.0.0-rc.5-win-x64.exe`　安装程序。安装前确认不会覆盖正在使用的版本。
- `PixivStudio-v1.0.0-rc.5-source.zip`　同版源码、构建说明、测试脚本、托盘库源码与第三方声明。
- `SHA256SUMS.txt`　核对以上三个附件。可用 PowerShell 的 Get-FileHash -Algorithm SHA256 对照。

## RC5 首页更新

首页突出 P 站图片下载、整理和快捷浏览。三个常用入口可以直接打开榜单、下载队列和图片库。侧栏、关于页和安装向导也已更新。已有图库或任务时，首页保留下载与图库概览。

![PixivStudio RC5 首页，使用离线示例数据](https://raw.githubusercontent.com/24357/PixivStudio/v1.0.0-rc.5/docs/images/home.png)

## 如何开始

按 `Ctrl+K` 粘贴作品链接或输入画师 ID。想一次保存多张图，可以到画师主页或热门榜单勾选静态作品，批量加入下载队列。下载后进入图片库，为作品添加标签、保存智能合集或查找重复图。

在线功能使用独立 Edge 登录，不从其他浏览器导入会话。仅处理有权访问和保存的内容。

运行环境为 Windows 10 / 11 x64、Microsoft Edge WebView2，在线登录需 Edge。程序内部仍使用 1.0.0 数字版本，界面「关于」中标明 RC5。RC4 用户请手动下载 RC5。此次不发布 latest.json，不向稳定版用户推送。请手动关注同号正式版。

## 依赖说明

本次构建使用 AnyIO 4.16.0、Pillow 13.0.0 和 setuptools 84.2.1。Pillow 该版本仍有一项 [ImageMath 安全公告](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)。应用源码未调用 ImageMath，检查打包模块也未发现该模块。自行开发时请留意上游修复。

## 验证范围

已完成 Windows 11 x64 构建、七组后端及本地传输验证、离线界面回归和六个原生窗口用例。未实测真实账号登录、线上作品下载、实体多屏轮换及安装升级回退。安装包与主程序未做发布者代码签名。

[对应源码](https://github.com/24357/PixivStudio/tree/v1.0.0-rc.5) · [第三方声明](https://github.com/24357/PixivStudio/blob/v1.0.0-rc.5/THIRD_PARTY_NOTICES.md) · [隐私说明](https://github.com/24357/PixivStudio/blob/v1.0.0-rc.5/PRIVACY.md)

制作人 夕莉和她大肥鱼，QQ 讨论群 117905035。反馈请先脱敏，勿发送登录文件、数据库或原始日志。
