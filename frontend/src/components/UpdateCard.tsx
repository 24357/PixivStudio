import { useEffect, useState } from "react";
import { useApp } from "../context/AppContext";
import { updateApi } from "../api";
import { formatBytes, getErrorMessage } from "../lib/format";
import { APP_GITHUB_RELEASES_URL, APP_QUARK_URL } from "../lib/about";
import { Button, Toggle } from "./ui";
import { Modal } from "./Modal";

export function UpdateCard() {
  const { settings, meta, updateInfo, setUpdateInfo, updateSettings, openUrl } = useApp();
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [installing, setInstalling] = useState(false);
  const download = updateInfo?.download;
  const ready = download?.state === "ready" && download.version === updateInfo?.latest_version;
  const running = download?.state === "downloading";

  useEffect(() => {
    if (updateInfo) return;
    let active = true;
    updateApi.state().then(result => {
      if (active) setUpdateInfo(result);
    }).catch(reason => {
      if (active) setError(getErrorMessage(reason));
    });
    return () => { active = false; };
  }, [updateInfo, setUpdateInfo]);

  async function perform(action: () => Promise<unknown>) {
    if (busy || installing) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  const warning = error || updateInfo?.error || (download?.state === "error" && download.message);
  return (
    <section className="card settings-card" data-settings-category="about">
      <div className="card-head">
        <div><h2>软件更新</h2><p>安装前会校验下载文件的 SHA-256。</p></div>
        <Button loading={busy} disabled={running || installing}
          onClick={() => perform(async () => {
            const info = await updateApi.check(true);
            setUpdateInfo(info);
            if (!info.error) setNotice(info.available ? "发现新版本 v" + info.latest_version : "当前已是最新版本");
          })}>
          检查更新
        </Button>
      </div>
      <div className="update-summary">
        <div className="update-version-line">
          当前版本 v{meta?.app_version}
          {updateInfo?.latest_version && <strong>最新版本 v{updateInfo.latest_version}</strong>}
        </div>
        <div className="update-summary-note">{updateInfo?.checked_at_iso}</div>
      </div>
      <div className="update-auto-row">
        <strong>自动检查更新</strong>
        <Toggle checked={settings?.auto_check_updates ?? true} disabled={busy}
          ariaLabel="自动检查更新"
          onChange={value => perform(() => updateSettings({ auto_check_updates: value }))} />
      </div>
      {notice && !warning && <p role="status">{notice}</p>}
      {warning && <p className="update-error" role="alert">{warning}</p>}
      {updateInfo?.available && (
        <div className="update-offer">
          <h3>新版本 v{updateInfo.latest_version}</h3>
          <div className="update-notes">{updateInfo.notes}</div>
          <div className="update-meta">安装包 {formatBytes(updateInfo.size)}</div>
          {running && <div className="update-progress" role="status">
            {download.message} {download.percent.toFixed(1)}%
          </div>}
          {!updateInfo.compatible && <p>请从下方发布页面手动安装。</p>}
          {ready && <p className="update-ready">安装包已下载并通过校验。</p>}
          <div className="update-actions">
            {updateInfo.compatible && updateInfo.install_supported && !running && (
              ready ? <Button disabled={busy || installing} onClick={() => setConfirming(true)}>
                关闭应用并安装
              </Button> : <Button disabled={busy} onClick={() => perform(async () =>
                setUpdateInfo(await updateApi.download()))}>立即更新</Button>
            )}
            <Button disabled={busy || running || installing} onClick={() => perform(async () =>
              setUpdateInfo(updateInfo.skipped
                ? await updateApi.clearSkip()
                : await updateApi.skip(updateInfo.latest_version!)))}>
              {updateInfo.skipped ? "恢复更新提示" : "跳过此版本"}
            </Button>
          </div>
        </div>
      )}
      {installing && <p role="status">正在关闭应用并安装新版本…</p>}
      <div className="update-channels">
        <Button onClick={() => openUrl(APP_GITHUB_RELEASES_URL)}>GitHub Releases</Button>
        <Button onClick={() => openUrl(APP_QUARK_URL)}>夸克网盘</Button>
      </div>
      <Modal open={confirming} onClose={() => setConfirming(false)} ariaLabel="确认安装更新">
        <div className="update-confirm">
          <h2>安装 v{updateInfo?.latest_version}？</h2>
          <p>应用会关闭并启动安装程序，请先保存工作。</p>
          <div className="update-confirm-actions">
            <Button onClick={() => setConfirming(false)}>稍后</Button>
            <Button variant="primary" onClick={() => perform(async () => {
              setConfirming(false);
              await updateApi.install();
              setInstalling(true);
            })}>确认安装</Button>
          </div>
        </div>
      </Modal>
    </section>
  );
}
