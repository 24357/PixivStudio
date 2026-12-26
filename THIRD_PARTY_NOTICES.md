# 第三方软件与素材声明

PixivStudio 自有代码使用 [Apache-2.0](LICENSE)。本页记录 v1.0.0-rc.4 的 Windows 构建来源及随附材料。各组件的版权、许可和免责声明见 [licenses](licenses/) 中的原文，保留各自的授权范围。下表含部分开发依赖和类型包，列入表中不表示其全部代码都进入运行包。

## pystray 和重新组合

托盘功能使用 [pystray 0.19.5](https://pypi.org/project/pystray/0.19.5/)，Copyright (C) 2016–2022 Moses Palmér。该库和对该库的使用受 LGPL v3 或更新版本约束。随附 [GNU GPL v3](licenses/pystray/COPYING)、[GNU LGPL v3](licenses/pystray/COPYING.LGPL) 和[本版本库源文件](licenses/pystray/src/pystray/)。允许修改库以及为调试这些修改而进行逆向工程。

下载[同一标签的完整应用源码和构建脚本](https://github.com/24357/PixivStudio/tree/v1.0.0-rc.4)或本次 Release 的 source.zip。在源码根目录按 docs/BUILD.md 构建，再编辑 licenses/pystray/src/pystray 中的库源码，按该文档中“替换托盘库”一节重新组合。无需改动已签出的应用代码，也无需开发者签名密钥。

## 运行库、界面和安装器

- [CPython 3.12](licenses/CPython/LICENSE.txt) 及其随附组件。SQLite 使用其[公共领域声明](https://www.sqlite.org/copyright.html)。OpenSSL 3 使用 [Apache-2.0](LICENSE)，Copyright The OpenSSL Project Authors。另附 [libffi](licenses/libffi/LICENSE)。微软运行库与 Windows 系统组件按其各自条款使用。
- WebView2 SDK 1.0.3856.49 的 Core、WinForms 与三种架构的 Loader 经比对与微软发布文件一致，见 [Microsoft 许可](licenses/WebView2/LICENSE.txt)。本包不含完整浏览器运行时。WebBrowserInterop 随 pywebview 提供。
- pywebview 内的 domJSON.js 0.1.2 由 Alex Zaslavsky 开发，见 [MIT 声明](licenses/domJSON/LICENSE)。proxy_tools 以上游 [BSD 声明](licenses/proxy_tools/LICENSE.txt)与原始 Werkzeug 声明为准。
- certifi 2026.11.20 的 CA 证书文件按 [MPL-2.0](licenses/certifi/MPL-2.0.txt) 提供，可从 [PyPI 对应版本源代码包](https://pypi.org/project/certifi/2026.11.20/#files) 获得相同的 certifi/cacert.pem。
- Pillow 使用随附原文中列出的图像编解码组件。Lucide React 的完整文件包含 ISC 和部分源自 Feather 图标的 MIT 声明。应用图标由制作者使用 Codex 生成。向导图片使用本机字体渲染，未附带字体文件。
- [Inno Setup](licenses/InnoSetup-LICENSE.txt) 和[简中翻译](licenses/ChineseSimplified-LICENSE.txt) 用于 Windows 安装版。[语言文件上游](https://github.com/kira-96/Inno-Setup-Chinese-Simplified-Translation) 的版权署名已保留。原工程的具体翻译提交未能确认。
- PyInstaller 仅用于构建，随附引导程序及运行时钩子分别适用其许可例外及相关条款。构建工具版本见源码中的 requirements-windows.lock 和 frontend/package-lock.json。

## Python 组件

| 包 | 版本 | 授权摘要 | 原文 |
| --- | --- | --- | --- |
| annotated-doc | 0.0.4 | MIT | [许可](licenses/annotated-doc/) |
| annotated-types | 0.8.0 | MIT | [许可](licenses/annotated-types/) |
| anyio | 4.16.0 | MIT | [许可](licenses/anyio/) |
| bottle | 0.13.5 | MIT | [许可](licenses/bottle/) |
| certifi | 2026.11.20 | MPL-2.0 | [许可](licenses/certifi/) |
| cffi | 2.1.1 | MIT-0 | [许可](licenses/cffi/) |
| charset-normalizer | 3.5.3 | MIT | [许可](licenses/charset-normalizer/) |
| click | 8.5.1 | BSD-3-Clause | [许可](licenses/click/) |
| clr_loader | 0.3.1 | MIT | [许可](licenses/clr_loader/) |
| fastapi | 0.168.1 | MIT | [许可](licenses/fastapi/) |
| h11 | 0.16.0 | MIT | [许可](licenses/h11/) |
| httptools | 0.9.0 | MIT | [许可](licenses/httptools/) |
| idna | 3.18 | BSD-3-Clause | [许可](licenses/idna/) |
| opentelemetry-api | 1.46.1 | Apache-2.0 | [许可](licenses/opentelemetry-api/) |
| packaging | 26.2 | Apache-2.0 OR BSD-2-Clause | [许可](licenses/packaging/) |
| pillow | 13.0.0 | MIT-CMU | [许可](licenses/pillow/) |
| proxy_tools | 0.1.0 | BSD（以上游许可文件为准） | [许可](licenses/proxy_tools/) |
| pycparser | 3.12 | BSD-3-Clause | [许可](licenses/pycparser/) |
| pydantic | 2.14.4 | MIT | [许可](licenses/pydantic/) |
| pydantic_core | 2.50.5 | MIT | [许可](licenses/pydantic_core/) |
| pyinstaller | 6.22.3 | 引导程序例外及运行时钩子条款 | [许可](licenses/pyinstaller/) |
| pystray | 0.19.5 | LGPL-3.0-or-later | [许可](licenses/pystray/) |
| python-dotenv | 1.2.4 | BSD-3-Clause | [许可](licenses/python-dotenv/) |
| pythonnet | 3.2.1 | MIT | [许可](licenses/pythonnet/) |
| pywebview | 6.2.1 | BSD-3-Clause | [许可](licenses/pywebview/) |
| PyYAML | 6.0.3 | MIT | [许可](licenses/PyYAML/) |
| requests | 2.34.2 | Apache-2.0 | [许可](licenses/requests/) |
| six | 1.17.0 | MIT | [许可](licenses/six/) |
| starlette | 1.10.0 | BSD-3-Clause | [许可](licenses/starlette/) |
| typing_extensions | 4.16.0 | PSF-2.0 | [许可](licenses/typing_extensions/) |
| typing-inspection | 0.4.5 | MIT | [许可](licenses/typing-inspection/) |
| urllib3 | 2.8.0 | MIT | [许可](licenses/urllib3/) |
| uvicorn | 0.57.0 | BSD-3-Clause | [许可](licenses/uvicorn/) |
| watchfiles | 1.3.0 | MIT | [许可](licenses/watchfiles/) |
| websocket-client | 1.9.2 | Apache-2.0 | [许可](licenses/websocket-client/) |
| websockets | 13.1 | BSD-3-Clause | [许可](licenses/websockets/) |

## 前端组件

| 包 | 版本 | 授权摘要 | 原文 |
| --- | --- | --- | --- |
| @types/react | 19.3.4 | MIT | [许可](licenses/npm/@types/react/) |
| cookie | 1.1.1 | MIT | [许可](licenses/npm/cookie/) |
| csstype | 3.2.4 | MIT | [许可](licenses/npm/csstype/) |
| lucide-react | 1.91.0 | ISC + MIT | [许可](licenses/npm/lucide-react/) |
| react | 19.3.1 | MIT | [许可](licenses/npm/react/) |
| react-dom | 19.3.1 | MIT | [许可](licenses/npm/react-dom/) |
| react-router | 7.18.7 | MIT | [许可](licenses/npm/react-router/) |
| react-router-dom | 7.18.7 | MIT | [许可](licenses/npm/react-router-dom/) |
| scheduler | 0.28.0 | MIT | [许可](licenses/npm/scheduler/) |
| set-cookie-parser | 2.7.3 | MIT | [许可](licenses/npm/set-cookie-parser/) |
