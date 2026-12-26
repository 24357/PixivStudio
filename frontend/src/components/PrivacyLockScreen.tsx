import { useRef, useState, type FormEvent } from "react";
import { Lock } from "lucide-react";
import { verifyPrivacyPin } from "../api";
import { useApp } from "../context/AppContext";
import { Button, LogoMark } from "./ui";

export function PrivacyLockScreen() {
  const { unlockApp,wallpaperWarning } = useApp();
  const [pin, setPin] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!pin.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await verifyPrivacyPin(pin.trim());
      if (!result.ok) {
        setError("隐私 PIN 不正确，请再试一次");
        setPin("");
        inputRef.current?.focus();
        return;
      }
      unlockApp();
    } catch (failure) {
      setError(
        failure instanceof Error ? failure.message : "无法验证隐私 PIN，请稍后重试",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="privacy-lock-screen">
      <div className="privacy-lock-card">
        <LogoMark size={54} />
        <div className="privacy-lock-badge">
          <Lock size={14} /> 已锁定
        </div>
        <h1>Pixiv Studio</h1>
        <p>输入隐私 PIN 后继续浏览本地作品。</p>
        {wallpaperWarning&&<p role="alert">{wallpaperWarning}</p>}
        <form onSubmit={submit} className="privacy-lock-form">
          <input
            ref={inputRef}
            autoFocus
            className="input privacy-lock-input"
            type="password"
            inputMode="numeric"
            autoComplete="off"
            maxLength={10}
            value={pin}
            onChange={(event) => setPin(event.target.value.replace(/\D/g, ""))}
            placeholder="隐私 PIN"
            aria-label="隐私 PIN"
          />
          <Button type="submit" variant="primary" loading={busy} disabled={!pin}>
            解锁
          </Button>
        </form>
        {error ? <div className="privacy-lock-error">{error}</div> : null}
        <div className="privacy-lock-hint">
          PIN 只保存在本机设置中；锁定期间不会显示页面内容或桌面通知。
        </div>
      </div>
    </div>
  );
}
