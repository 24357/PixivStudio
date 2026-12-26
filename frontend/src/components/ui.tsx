import {
  useEffect,
  useId,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { Image as ImageIcon } from "lucide-react";
import { imageUrl } from "../api";
import { classNames } from "../lib/format";

export function LogoMark({ size = 36 }: { size?: number }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      aria-hidden="true"
      className="logo-mark"
    >
      <defs>
        <linearGradient id={id} x1="8" y1="8" x2="56" y2="56" gradientUnits="userSpaceOnUse">
          <stop stopColor="#5F79FF" />
          <stop offset="1" stopColor="#3B55E6" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="18" fill={`url(#${id})`} />
      <path
        d="M20 47V17h13.5c7.3 0 11.5 3.8 11.5 10.1 0 6.4-4.2 10.3-11.5 10.3h-5.8V47H20Zm7.7-15.4h4.6c3.2 0 4.9-1.5 4.9-4.3 0-2.8-1.7-4.2-4.9-4.2h-4.6v8.5Z"
        fill="#fff"
      />
      <circle cx="48" cy="16" r="4" fill="#fff" fillOpacity=".82" />
    </svg>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <span className={classNames("spinner", className)} aria-hidden="true" />;
}

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "soft";
type ButtonSize = "md" | "sm";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  iconOnly?: boolean;
}

export function Button({
  variant = "secondary",
  size = "md",
  loading = false,
  iconOnly = false,
  className,
  children,
  disabled,
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button
      {...rest}
      type={type}
      className={classNames(
        "btn",
        `btn-${variant}`,
        size === "sm" && "btn-sm",
        iconOnly && "btn-icon",
        className,
      )}
      disabled={disabled || loading}
    >
      {loading ? <Spinner /> : null}
      {!loading ? children : iconOnly ? null : children}
    </button>
  );
}

interface SmartImageProps {
  src: string;
  alt: string;
  className?: string;
  eager?: boolean;
  fallback?: ReactNode;
}

export function SmartImage({ src, alt, className, eager = false, fallback }: SmartImageProps) {
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const imageRef = useRef<HTMLImageElement | null>(null);
  const previousSrc = useRef(src);
  useEffect(() => {
    if (previousSrc.current === src) return;
    previousSrc.current = src;
    setLoaded(false);
    setFailed(false);
  }, [src]);
  useEffect(() => {
    const image = imageRef.current;
    if (!image || !image.complete) return;
    if (image.naturalWidth > 0) {
      setLoaded(true);
      setFailed(false);
    } else {
      setLoaded(false);
      setFailed(true);
    }
  }, [src]);

  const isPlaceholder = !src || src.toLowerCase().includes("no_profile");
  if (isPlaceholder || failed) {
    return (
      <span className={classNames("smart-image-fallback", className)} aria-label={alt || "暂无图片"}>
        {fallback ?? <ImageIcon size={22} />}
      </span>
    );
  }
  const resolvedSrc =
    src.startsWith("/api/") || src.startsWith("data:") || src.startsWith("blob:")
      ? src
      : imageUrl(src);

  return (
    <img
      ref={imageRef}
      src={resolvedSrc}
      alt={alt}
      className={classNames("smart-image", loaded && "loaded", className)}
      loading={eager ? "eager" : "lazy"}
      decoding="async"
      draggable={false}
      onLoad={() => setLoaded(true)}
      onError={() => setFailed(true)}
    />
  );
}

type BadgeTone = "default" | "r18" | "ai" | "success" | "warning" | "danger" | "accent";

export function Badge({
  tone = "default",
  children,
  className,
}: {
  tone?: BadgeTone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span className={classNames("badge", `badge-${tone}`, className)}>{children}</span>
  );
}

interface SegmentOption<T extends string> {
  dot?: boolean;
  value: T;
  label: string;
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  ariaLabel,
}: {
  value: T;
  options: SegmentOption<T>[];
  onChange: (value: T) => void;
  ariaLabel?: string;
}) {
  return (
    <div className="segmented" role="group" aria-label={ariaLabel}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          className={classNames(option.value === value && "active")}
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.label}
          {option.dot && <span className="segment-dot" aria-label="有新版本" />}
        </button>
      ))}
    </div>
  );
}

export function Toggle({
  checked,
  onChange,
  disabled = false,
  ariaLabel,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  disabled?: boolean;
  ariaLabel?: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={ariaLabel}
      disabled={disabled}
      className={classNames("switch", checked && "on")}
      onClick={() => onChange(!checked)}
    >
      <span className="switch-thumb" />
    </button>
  );
}

export function ProgressBar({
  value,
  tone = "accent",
}: {
  value: number;
  tone?: "accent" | "success" | "danger";
}) {
  const safeValue = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0));
  return (
    <div
      className="progress"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(safeValue)}
    >
      <div
        className={classNames("progress-fill", `progress-${tone}`)}
        style={{ width: `${safeValue}%` }}
      />
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: ReactNode;
  title: string;
  description: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <div className="empty-icon">{icon}</div>
      <h2>{title}</h2>
      <p>{description}</p>
      {action ? <div className="empty-action">{action}</div> : null}
    </div>
  );
}
