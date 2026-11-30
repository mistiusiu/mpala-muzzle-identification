import clsx from "clsx";
import { CircleAlert, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

type Tone = "neutral" | "primary" | "success" | "danger" | "warning" | "info";
const TONES: Record<Tone, string> = {
  neutral: "bg-slate-100 text-slate-600",
  primary: "bg-primary-tint text-primary-deep",
  success: "bg-success-tint text-success",
  danger: "bg-danger-tint text-danger",
  warning: "bg-warning-tint text-warning",
  info: "bg-info-tint text-info",
};

export function Badge({ tone = "neutral", children, icon }: { tone?: Tone; children: ReactNode; icon?: ReactNode }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-[0.05em] whitespace-nowrap",
        TONES[tone],
      )}
    >
      {icon}
      {children}
    </span>
  );
}

export function Spinner({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-muted">
      <LoaderCircle size={16} className="animate-spin text-primary" />
      {label}
    </div>
  );
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-start gap-2 rounded-sm border border-danger/30 bg-danger-tint px-3 py-2 text-sm text-danger">
      <CircleAlert size={16} className="mt-0.5 shrink-0" />
      <div>{children}</div>
    </div>
  );
}

/** The server's preview with the detected muzzle drawn on top (box in original-photo pixels). */
export function PhotoWithBox({
  src,
  box,
  size,
  tone = "primary",
  className,
}: {
  src: string;
  box: [number, number, number, number] | null;
  size: [number, number] | null;
  tone?: "primary" | "danger";
  className?: string;
}) {
  return (
    <div className={clsx("relative overflow-hidden rounded-md bg-slate-100", className)}>
      <img src={src} alt="Uploaded photograph" className="block h-full w-full object-contain" />
      {box && size && (
        <svg className="pointer-events-none absolute inset-0 h-full w-full" viewBox={`0 0 ${size[0]} ${size[1]}`} preserveAspectRatio="xMidYMid meet">
          <rect
            x={box[0]}
            y={box[1]}
            width={box[2] - box[0]}
            height={box[3] - box[1]}
            fill="none"
            stroke={tone === "primary" ? "#14b8a6" : "#dc2626"}
            strokeWidth={3}
            vectorEffect="non-scaling-stroke"
          />
        </svg>
      )}
    </div>
  );
}

export function Figure({ src, caption, className }: { src: string | null | undefined; caption: ReactNode; className?: string }) {
  return (
    <figure className={clsx("flex flex-col gap-1.5", className)}>
      {src ? (
        <img src={src} alt="" className="aspect-square w-full rounded-md border border-line object-cover" />
      ) : (
        <div className="grid aspect-square w-full place-items-center rounded-md border border-dashed border-line text-xs text-ink-muted">
          no image
        </div>
      )}
      <figcaption className="text-xs text-muted">{caption}</figcaption>
    </figure>
  );
}

/** Cosine similarity on a 0–1 track with the decision threshold marked. */
export function SimilarityMeter({ value, threshold, accepted }: { value: number; threshold: number; accepted: boolean }) {
  const pct = (v: number) => `${Math.max(0, Math.min(1, v)) * 100}%`;
  return (
    <div className="flex flex-col gap-1">
      <div className="relative h-2.5 rounded-full bg-slate-100">
        <div className={clsx("absolute inset-y-0 left-0 rounded-full", accepted ? "bg-success" : "bg-warning")} style={{ width: pct(value) }} />
        <div className="absolute -top-1 -bottom-1 w-0.5 bg-ink" style={{ left: pct(threshold) }} title={`threshold ${threshold}`} />
      </div>
      <div className="flex justify-between text-xs text-muted">
        <span>
          similarity <strong className="text-text tabular-nums">{value.toFixed(3)}</strong>
        </span>
        <span>
          threshold <strong className="text-text tabular-nums">{threshold.toFixed(3)}</strong>
        </span>
      </div>
    </div>
  );
}

export function Stat({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex flex-col">
      <span className="label">{label}</span>
      <span className="text-sm font-semibold tabular-nums text-text">{value}</span>
    </div>
  );
}
