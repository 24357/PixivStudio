# 变更日志

## v1.0.0-rc.4 · 预发布

本条记录描述恢复整理的开源快照，未逐项推断与旧稳定版之间的历史差异。

- 提供 Windows 桌面入口、Python 后端、React 界面及构建测试脚本。部分前端与构建配置依据历史材料重建。
- 包含本地多目录索引、收藏与标注、关注动态、下载队列、智能合集、重复图核对及桌面轮换。
- 开源版本保留独立 Edge 登录和夸克网盘下载入口，移除其他浏览器会话导入。
- 补充中文说明、隐私说明、Apache-2.0 主许可、第三方声明和可重新组合的托盘库源文件。
- 精简 Windows 包的构建期依赖，保留 pywebview 所需的三套 WebView2 Loader 路径。

旧稳定版的发行记录见 [GitHub Releases](https://github.com/24357/PixivStudio/releases)。

依赖复核后，Windows 构建锁定 AnyIO 4.16.0、Pillow 13.0.0 和 setuptools 84.2.1。参见[本版说明](docs/RELEASE-v1.0.0-rc.4.md)。
