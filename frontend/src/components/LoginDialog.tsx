import { useEffect, useRef, useState } from "react";
import {
  CircleCheck,
  ExternalLink,
  LockKeyhole,
  LogIn,
  ShieldAlert,
  UserRound,
  X,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import { getErrorMessage } from "../lib/format";
import { Modal } from "./Modal";
import { Badge, Button, LogoMark, SmartImage, Spinner } from "./ui";

export function LoginDialog() {
  const {
    auth,
    loginOpen,
    closeLogin,
    startLogin,
    cancelLogin,
    logout,
    openUrl,
  } = useApp();
  const [busy, setBusy] = useState<"edge" | "logout" | "cancel" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const wasLoggedIn = useRef<boolean | null>(null);

  const loggedIn = Boolean(auth?.logged_in);
  const waiting = auth?.login?.state === "waiting";
  const loginError =
    auth?.login?.state === "failed" || auth?.login?.state === "cancelled"
      ? auth.login.error
      : null;

  useEffect(() => {
    if (!loginOpen) {
      wasLoggedIn.current = null;
      setError(null);
      setBusy(null);
      return;
    }
    if (wasLoggedIn.current === false && loggedIn) {
      closeLogin();
    }
    wasLoggedIn.current = loggedIn;
  }, [auth?.logged_in, closeLogin, loggedIn, loginOpen]);

  useEffect(() => {
    if (!loginOpen) setError(null);
  }, [loginOpen]);

  async function handleEdgeLogin() {
    setError(null);
    setBusy("edge");
    try {
      await startLogin();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function handleCancel() {
    setBusy("cancel");
    setError(null);
    try {
      await cancelLogin();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  async function handleLogout() {
    setBusy("logout");
    setError(null);
    try {
      await logout();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  const r18Ready = Boolean(
    auth?.user?.is_sensitive_viewable && (auth?.user?.x_restrict ?? 0) >= 2,
  );

  return (
    <Modal
      open={loginOpen}
      onClose={closeLogin}
      className="login-modal"
      ariaLabel="Pixiv 登录"
    >
      <div className="modal-header login-header">
        <div className="login-mark">
          <LogoMark size={38} />
        </div>
        <div className="login-heading">
          <h2>{loggedIn ? "Pixiv 账号" : waiting ? "等待完成登录" : "登录 Pixiv"}</h2>
          <p>
            {loggedIn
              ? "应用只保存本机登录会话，不保存账号密码。"
              : "登录后可以查看完整作品列表，并下载 R-18 原图。"}
          </p>
        </div>
        <button type="button" className="icon-btn modal-close" onClick={closeLogin} aria-label="关闭">
          <X size={18} />
        </button>
      </div>

      <div className="modal-body login-body">
        {loggedIn && auth?.user ? (
          <>
            <div className="account-panel">
              <div className="account-avatar">
                <SmartImage
                  src={auth.user.profile_img_big || auth.user.profile_img}
                  alt={auth.user.name}
                  eager
                  fallback={<UserRound size={22} />}
                />
              </div>
              <div className="account-main">
                <div className="account-name-line">
                  <strong>{auth.user.name}</strong>
                  <Badge tone="success">
                    <CircleCheck size={12} /> 已登录
                  </Badge>
                </div>
                <div className="account-subline">
                  {auth.user.premium ? "Pixiv Premium" : "普通账号"}
                  {auth.user.pixiv_id ? ` · ${auth.user.pixiv_id}` : ""}
                </div>
              </div>
            </div>

            {r18Ready ? (
              <div className="callout callout-success">
                <CircleCheck size={18} />
                <div>当前账号允许查看 R-18 内容。</div>
              </div>
            ) : (
              <div className="callout callout-warning">
                <ShieldAlert size={18} />
                <div className="callout-content">
                  <strong>当前账号的 R-18 显示未开启</strong>
                  <span>
                    完整作品和 R-18 内容可能不会显示。请先在 Pixiv 的显示设置中允许 R-18 作品。
                  </span>
                  <button
                    type="button"
                    className="text-link"
                    onClick={() => {
                      void openUrl("https://www.pixiv.net/settings/viewing");
                    }}
                  >
                    打开 Pixiv 显示设置 <ExternalLink size={13} />
                  </button>
                </div>
              </div>
            )}

            {error ? <div className="inline-error">{error}</div> : null}

            <div className="login-footer">
              <Button
                variant="secondary"
                loading={busy === "logout"}
                onClick={handleLogout}
                disabled={Boolean(busy)}
              >
                退出登录
              </Button>
              <Button variant="primary" onClick={closeLogin}>
                完成
              </Button>
            </div>
          </>
        ) : waiting ? (
          <>
            <div className="waiting-panel">
              <div className="waiting-orbit">
                <Spinner className="spinner-lg" />
                <LockKeyhole size={26} />
              </div>
              <h3>请在弹出的 Edge 窗口中完成登录</h3>
              <p>
                登录窗口是独立的临时浏览器资料。完成 Pixiv 登录后，应用会自动保存会话并关闭窗口。
              </p>
              <p className="muted">
                如果窗口被关闭或登录超时，可以取消后重新开始。
              </p>
              {error ? <div className="inline-error">{error}</div> : null}
              <div className="waiting-actions">
                <Button
                  variant="secondary"
                  loading={busy === "cancel"}
                  onClick={handleCancel}
                  disabled={Boolean(busy)}
                >
                  取消等待
                </Button>
              </div>
            </div>
            <div className="login-note">
              <span>登录窗口没有出现？</span>
              <button
                type="button"
                className="text-link"
                onClick={() => {
                  void handleEdgeLogin();
                }}
              >
                重新打开
              </button>
            </div>
          </>
        ) : (
          <>
            {loginError || error ? (
              <div className="inline-error">{error || loginError}</div>
            ) : null}

            <div className="login-options">
              <div className="login-option">
                <div className="login-option-icon login-option-icon-edge">
                  <LogIn size={22} />
                </div>
                <div className="login-option-main">
                  <h3>通过 Edge 浏览器登录</h3>
                  <p>
                    打开一个独立的 Edge 窗口完成官方登录。支持 Pixiv 账号和 Google 登录。
                  </p>
                  <Button
                    variant="primary"
                    onClick={handleEdgeLogin}
                    loading={busy === "edge"}
                    disabled={Boolean(busy)}
                  >
                    <ExternalLink size={15} /> 打开登录窗口
                  </Button>
                </div>
              </div>
            </div>

            <div className="login-note login-note-bottom">
              <LockKeyhole size={14} />
              <span>
                不保存账号密码。登录会话仅保存在本机，退出登录后会清除。R-18 内容需在 Pixiv 账号中允许显示。
              </span>
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}
