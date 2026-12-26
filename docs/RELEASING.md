# PixivStudio 发布指南

## 1. 确认目标

使用现有仓库 [24357/PixivStudio](https://github.com/24357/PixivStudio)。稳定版保留在 `main` 及原有 Releases。开源分支为 `open-source`。建议仓库简介为“Windows 上的 Pixiv 作品归档、本地图库与壁纸管理工具，源码见 open-source 分支”。可选 Topics 为 `pixiv`、`windows`、`python`、`fastapi`、`react`、`pywebview`、`image-management`、`wallpaper`。在仓库 About 旁的齿轮中修改前，请考虑这些设置影响整个仓库。

维护已有项目时，在新的父目录获取源码分支。以下命令需要 Git、GitHub CLI 和已授权账号。用 `gh auth login` 完成交互登录，不要把令牌写在命令里。

```powershell
gh api user --jq .login
gh repo view 24357/PixivStudio --json viewerPermission,defaultBranchRef
git clone --branch open-source --single-branch https://github.com/24357/PixivStudio.git PixivStudio
if ($LASTEXITCODE) { throw '获取源码分支失败' }
Set-Location PixivStudio
git status --short --branch
```

若从无 .git 的源码首次建立自己的空仓库，先在 GitHub 的 New repository 创建 PixivStudio，选择可见性，暂不预建 README、许可证和 .gitignore。在源码根目录运行下面这组命令。已有仓库跳过本段。

```powershell
$owner = gh api user --jq .login
if (!$owner -or $LASTEXITCODE) { throw '检查 GitHub 登录' }
if (Test-Path -LiteralPath .git) { throw '当前已有 Git 目录' }
git init -b open-source
git remote add origin "https://github.com/$owner/PixivStudio.git"
git remote -v
```

独立分支不会自动改变默认分支的许可证识别或模板展示。仓库未启用 Issues 时可通过贡献指南和安全反馈文档联系维护者。不要为启用模板直接覆盖 main。

## 2. 构建与附件

按 [BUILD.md](BUILD.md) 建立纯净环境，运行构建和测试，再按[检查清单](CHECKLIST.md)核对。发布附件由 PowerShell 创建，依赖 .NET 的 ZIP API。脚本只读取 scripts/source-files.txt 的精确清单与两个指定的成品，拒绝敏感路径、链接和已有输出目录。增删文件后先检查清单差异再更新。安装器会递归收集 licenses，前端会复制 public，构建前务必核查这些目录及额外文件。

```powershell
& .\scripts\build-installer.ps1
& .\scripts\package.ps1 -Version 1.0.0-rc.5
```

只打源码可单独运行 `& .\scripts\package.ps1 -SourceOnly -OutputDir .\artifacts\source-only`。输出为全新目录，重试时请指定另一个空闲路径。正式版本变更要同步内部版本、版本资源、安装脚本、前端、说明、清单和标签。

```text
artifacts/v1.0.0-rc.5/
├── PixivStudio-v1.0.0-rc.5-source.zip
│   └── PixivStudio-v1.0.0-rc.5-source/  源码、文档、许可、测试、构建脚本
├── PixivStudio-v1.0.0-rc.5-win-x64.zip
│   └── PixivStudio-v1.0.0-rc.5-win-x64/
│       ├── PixivStudio.exe
│       ├── 使用说明.md、PRIVACY.md、docs/USER_GUIDE.md
│       └── LICENSE、NOTICE、THIRD_PARTY_NOTICES.md、licenses/
├── PixivStudio-Setup-v1.0.0-rc.5-win-x64.exe
└── SHA256SUMS.txt
```

## 3. 提交并推送

以下为可重复使用的发布流程。先核对本机 Git 昵称和邮箱，建议使用 GitHub 设置页提供的 noreply 地址。已有标签不得重用。若发布到自己的仓库，请先确认 remote 指向自己的项目。

```powershell
if ((git branch --show-current) -ne 'open-source') { throw '请切换到源码分支' }
git remote -v
git config user.name
git config user.email
git status --short
git add --pathspec-from-file=scripts/source-files.txt
if ($LASTEXITCODE) { throw '暂存失败' }
git diff --cached --stat
git diff --cached
```

核对暂存内容。更新已有仓库时删除的文件需要单独用 `git add -u` 暂存并复核。安装 Gitleaks 后可在本地运行以下命令。

```powershell
gitleaks git --staged --redact --no-banner .
if ($LASTEXITCODE) { throw '暂存区检查失败' }
git commit -m "Prepare PixivStudio Windows open-source candidate"
if ($LASTEXITCODE) { throw '提交失败或没有新改动' }
git push -u origin open-source
if ($LASTEXITCODE) { throw '源码推送失败' }
```

## 4. 创建预发布

本节示例固定对应 RC5，仅供首次发布该标签时执行。请勿将预发布放到自动更新的 latest.json 中。下一个候选版应用新标签与对应附件。

```powershell
$tag = 'v1.0.0-rc.5'
$repo = '24357/PixivStudio'
if ((git branch --show-current) -ne 'open-source' -or (git status --porcelain)) { throw '核对分支及工作区' }
$existing = git ls-remote --tags origin "refs/tags/$tag"
if ($LASTEXITCODE -or $existing) { throw '远端检查失败或标签已存在' }
$dir = Join-Path .\artifacts $tag
$assets = @("PixivStudio-$tag-source.zip","PixivStudio-$tag-win-x64.zip","PixivStudio-Setup-$tag-win-x64.exe","SHA256SUMS.txt") | ForEach-Object { (Resolve-Path -LiteralPath (Join-Path $dir $_) -ErrorAction Stop).Path }
git tag -a $tag -m "PixivStudio $tag" HEAD
if ($LASTEXITCODE) { throw '创建标签失败' }
git push origin "refs/tags/$tag"
if ($LASTEXITCODE) { throw '标签推送失败' }
gh release create $tag @assets --repo $repo --verify-tag --draft --prerelease --latest=false --title "PixivStudio $tag | Windows 开源预发布" --notes-file ".\docs\RELEASE-$tag.md"
if ($LASTEXITCODE) { throw '草稿创建或附件上传失败，请先检查草稿' }
gh release view $tag --repo $repo --json assets,isDraft,isPrerelease
```

在网页草稿中检查附件清单与摘要、对应源码、安装提示、回退方式、未验证项目和外部链接。确认后执行以下命令。

```powershell
gh release edit v1.0.0-rc.5 --repo 24357/PixivStudio --draft=false --prerelease --latest=false
if ($LASTEXITCODE) { throw '发布失败' }
gh release view v1.0.0-rc.5 --repo 24357/PixivStudio --json url,isPrerelease,tagName,assets
gh api repos/24357/PixivStudio/releases/latest --jq .tag_name
```

## 5. 网页操作路径

1. 从仓库页进入 Releases，选择 Draft a new release。已有草稿时直接编辑它，避免重复创建。
2. 选择已推送的标签。若通过网页新建标签，目标必须为 open-source 对应提交。
3. 标题明确写预发布，粘贴本目录同版本 Release Notes。上传源码 ZIP、Windows ZIP、安装器与 SHA256SUMS.txt。GitHub 自动生成的源代码链接由平台另行提供。
4. 选中 Set as a pre-release，取消 Set as the latest release。先保存草稿，确认后 Publish release。
5. 用未登录窗口核对下载链接。重新下载并校验文件摘要，确认稳定版 latest 与 main/updates/latest.json 保持预期。

参考 [GitHub 发布管理](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository) 和 [GitHub CLI release create](https://cli.github.com/manual/gh_release_create)。
