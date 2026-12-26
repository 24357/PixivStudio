; Pixiv Studio installer
; Built with Inno Setup 6.7+

#define MyAppName "Pixiv Studio"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "夕莉和她大肥鱼"
#define MyAppURL "https://github.com/24357/PixivStudio"
#define MyAppReleasesURL "https://github.com/24357/PixivStudio/releases"
#define MyQuarkURL "https://pan.quark.cn/s/d3eca3ef9b5f"
#define MyAppExeName "PixivStudio.exe"
#ifndef MyAppExePath
  #define MyAppExePath "..\dist\PixivStudio.exe"
#endif

[Setup]
AppId={{86CD8C5C-CD5C-4F40-9DA1-BEBE7A611ABC}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion} RC5
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppReleasesURL}
AppComments=制作人：夕莉和她大肥鱼 · QQ 讨论群：117905035
AppCopyright=© 夕莉和她大肥鱼
DefaultDirName={autopf}\Pixiv Studio
DefaultGroupName=Pixiv Studio
DisableProgramGroupPage=yes
AllowNoIcons=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=PixivStudio-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
InternalCompressLevel=max
SetupLogging=yes
WizardStyle=modern dynamic windows11
WizardImageFile=assets\wizard-image-100.png,assets\wizard-image-125.png,assets\wizard-image-150.png,assets\wizard-image-175.png,assets\wizard-image-200.png,assets\wizard-image-225.png,assets\wizard-image-250.png
WizardImageFileDynamicDark=assets\wizard-image-dark-100.png,assets\wizard-image-dark-125.png,assets\wizard-image-dark-150.png,assets\wizard-image-dark-175.png,assets\wizard-image-dark-200.png,assets\wizard-image-dark-225.png,assets\wizard-image-dark-250.png
WizardSmallImageFile=assets\wizard-small-100.png,assets\wizard-small-125.png,assets\wizard-small-150.png,assets\wizard-small-175.png,assets\wizard-small-200.png,assets\wizard-small-225.png,assets\wizard-small-250.png
WizardSmallImageFileDynamicDark=assets\wizard-small-100.png,assets\wizard-small-125.png,assets\wizard-small-150.png,assets\wizard-small-175.png,assets\wizard-small-200.png,assets\wizard-small-225.png,assets\wizard-small-250.png
WizardImageStretch=no
WizardKeepAspectRatio=yes
DisableWelcomePage=no
DisableDirPage=no
DisableReadyPage=no
DisableFinishedPage=no
DisableStartupPrompt=yes
ShowLanguageDialog=no
LanguageDetectionMethod=none
UsePreviousAppDir=yes
UsePreviousTasks=yes
UsePreviousGroup=yes
CloseApplications=yes
RestartApplications=no
AppMutex=Local\PixivStudio.SingleInstance
ChangesAssociations=no
ChangesEnvironment=no
CreateAppDir=yes
AllowUNCPath=no
DiskSpanning=no
Encryption=no
Uninstallable=yes
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} 安装程序
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoCopyright=Copyright (C) 2026 {#MyAppPublisher}
VersionInfoTextVersion={#MyAppVersion}

[Languages]
Name: "chs"; MessagesFile: "languages\ChineseSimplified.isl"

[Messages]
SetupAppTitle={#MyAppName}
SetupWindowTitle=安装 {#MyAppName}
WelcomeLabel1=欢迎安装 [name]
WelcomeLabel2=P 站图片下载与整理工具。批量下载原图，整理收藏，快捷浏览画师新作。%n%n制作人：夕莉和她大肥鱼%nQQ 讨论群：117905035%n%n将安装到当前用户目录（无需管理员权限），并保留已有的设置、登录会话、数据库和下载记录。%n配置与日志默认保存在本机。登录、浏览、下载和检查更新会访问相应网络服务。%n使用教程、隐私政策和更新渠道可在应用内「设置 → 关于与帮助」查看。
SelectDirDesc=选择 [name] 的安装位置。
ReadyLabel1=安装前请确认
ReadyLabel2a=点击“安装”开始。安装程序会保留你已有的设置、登录会话、数据库和下载记录。
ReadyLabel2b=点击“安装”开始。安装程序会保留你已有的设置、登录会话、数据库和下载记录。
FinishedHeadingLabel=完成 [name] 安装
FinishedLabel={#MyAppName} 已安装完成。%n%n使用教程、隐私政策和更新渠道可在应用内「设置 → 关于与帮助」中查看。
ClickFinish=点击“完成”开始使用 {#MyAppName}。

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
Source: "{#MyAppExePath}"; DestDir: "{app}"; DestName: "{#MyAppExeName}"; Flags: ignoreversion
Source: "..\PRIVACY.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\USER_GUIDE.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\NOTICE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\使用说明.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\licenses\*"; DestDir: "{app}\licenses"; Excludes: "__pycache__,*.pyc,*.pyo"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
Filename: "{#MyQuarkURL}"; Description: "打开夸克网盘（备用更新渠道）"; Flags: shellexec postinstall skipifsilent unchecked
Filename: "{#MyAppReleasesURL}"; Description: "打开 GitHub Releases（更新渠道）"; Flags: shellexec postinstall skipifsilent unchecked

[Code]
function WebView2Installed: Boolean;
var
  Version: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

function InitializeSetup(): Boolean;
var
  ErrorCode: Integer;
begin
  Result := True;
  if (not WizardSilent) and (not WebView2Installed) then
  begin
    if MsgBox(
      'Pixiv Studio 使用 Microsoft Edge WebView2 显示界面。' + #13#10 +
      '当前系统可能未安装 WebView2 运行库，缺少它时应用可能无法打开。' + #13#10#13#10 +
      '选择“是”打开 Microsoft 下载页并暂缓安装，装好运行库后请重新打开本安装包。选择“否”仍将继续安装。',
      mbConfirmation, MB_YESNO
    ) = IDYES then
    begin
      if ShellExec('open', 'https://go.microsoft.com/fwlink/p/?LinkId=2124703', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode) then
        Result := False
      else
        MsgBox('无法打开浏览器，请手动安装 Microsoft Edge WebView2 运行库。', mbInformation, MB_OK);
    end;
  end;
end;
