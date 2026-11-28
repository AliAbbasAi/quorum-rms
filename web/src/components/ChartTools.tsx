/**
 * Drawing tool rail (CHART_SPEC §1): a slim vertical toolbar on the chart's left edge, like a
 * charting platform. Every button has a text label for screen readers and a tooltip. On phones the
 * rail folds into one button showing the current tool, which opens the tools as a grid (PD-6).
 */
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import type { Tool } from "./chart/geometry";

const S = { width: 18, height: 18, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.6, "aria-hidden": true } as const;

const ICONS: Record<Tool, ReactNode> = {
  none: <svg {...S}><path d="M5 3l13 8-6 1.5L9 19z" /></svg>,
  trend: <svg {...S}><path d="M4 19L20 5" /><circle cx="4" cy="19" r="1.6" /><circle cx="20" cy="5" r="1.6" /></svg>,
  ray: <svg {...S}><path d="M4 19L21 4" /><circle cx="4" cy="19" r="1.6" /></svg>,
  extended: <svg {...S}><path d="M2 21L22 3" /></svg>,
  hline: <svg {...S}><path d="M2 12h20" /></svg>,
  hray: <svg {...S}><path d="M6 12h16" /><circle cx="6" cy="12" r="1.6" /></svg>,
  vline: <svg {...S}><path d="M12 2v20" /></svg>,
  rect: <svg {...S}><rect x="4" y="6" width="16" height="12" rx="1" /></svg>,
  fib: <svg {...S}><path d="M3 5h18M3 10h18M3 14h18M3 19h18" /></svg>,
  measure: <svg {...S}><path d="M4 20L20 4M4 20h6M4 20v-6M20 4h-6M20 4v6" /></svg>,
  long: <svg {...S}><rect x="4" y="4" width="16" height="7" /><rect x="4" y="11" width="16" height="5" /><path d="M12 20V16" /></svg>,
  short: <svg {...S}><rect x="4" y="8" width="16" height="5" /><rect x="4" y="13" width="16" height="7" /><path d="M12 4v4" /></svg>,
};

export const TOOL_LABELS: [Tool, string][] = [
  ["none", "Cursor"],
  ["trend", "Trend line"],
  ["ray", "Ray"],
  ["extended", "Extended line"],
  ["hline", "Horizontal line"],
  ["hray", "Horizontal ray"],
  ["vline", "Vertical line"],
  ["rect", "Rectangle"],
  ["fib", "Fibonacci retracement"],
  ["measure", "Price range"],
  ["long", "Long position (risk-reward)"],
  ["short", "Short position (risk-reward)"],
];

function RailButton({
  label, pressed, onClick, children, disabled, big,
}: { label: string; pressed?: boolean; onClick: () => void; children: ReactNode; disabled?: boolean; big?: boolean }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      aria-pressed={pressed}
      disabled={disabled}
      onClick={onClick}
      className={`grid ${big ? "h-11 w-11" : "h-8 w-8"} place-items-center rounded-md disabled:opacity-40 ${
        pressed ? "bg-surface-3 text-cyan" : "text-ink-dim hover:bg-surface-2 hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

export function ChartTools({
  tool, onTool, magnet, onMagnet, lock, onLock, hidden, onHidden, onClear, count,
}: {
  tool: Tool; onTool: (t: Tool) => void;
  magnet: boolean; onMagnet: (v: boolean) => void;
  lock: boolean; onLock: (v: boolean) => void;
  hidden: boolean; onHidden: (v: boolean) => void;
  onClear: () => void; count: number;
}) {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const wrap = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => {
      if (!wrap.current?.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("pointerdown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  const current = TOOL_LABELS.find(([t]) => t === tool)?.[1] ?? "Cursor";
  const extras = (
    <>
      <RailButton label="Magnet: snap to open, high, low or close (or hold Ctrl)" pressed={magnet} onClick={() => onMagnet(!magnet)}>
        <svg {...S}><path d="M6 4v8a6 6 0 0 0 12 0V4M6 8h4M14 8h4" /></svg>
      </RailButton>
      <RailButton label="Keep the drawing tool after each drawing" pressed={lock} onClick={() => onLock(!lock)}>
        <svg {...S}><rect x="5" y="11" width="14" height="9" rx="1.5" /><path d={lock ? "M8 11V8a4 4 0 0 1 8 0v3" : "M8 11V8a4 4 0 0 1 7.5-2"} /></svg>
      </RailButton>
      <RailButton label={hidden ? "Show drawings" : "Hide drawings"} pressed={hidden} onClick={() => onHidden(!hidden)}>
        <svg {...S}><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" />{hidden && <path d="M3 3l18 18" />}</svg>
      </RailButton>
      <RailButton label={`Delete all drawings (${count})`} onClick={onClear} disabled={count === 0}>
        <svg {...S}><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" /></svg>
      </RailButton>
    </>
  );
  return (
    <>
      <div role="toolbar" aria-label="Drawing tools" aria-orientation="vertical" className="hidden flex-col gap-0.5 border-r border-line p-1 sm:flex">
        {TOOL_LABELS.map(([t, label]) => (
          <RailButton key={t} label={label} pressed={tool === t} onClick={() => onTool(t)}>
            {ICONS[t]}
          </RailButton>
        ))}
        <span className="my-1 h-px bg-line" aria-hidden="true" />
        {extras}
      </div>
      {/* phones: one button, the tools open as a grid over the chart */}
      <div ref={wrap} className="relative border-r border-line p-1 sm:hidden">
        <button
          type="button"
          aria-label={`Drawing tools: ${current}`}
          aria-expanded={open}
          aria-controls={menuId}
          onClick={() => setOpen((o) => !o)}
          className={`grid h-11 w-11 place-items-center rounded-md ${open || tool !== "none" ? "bg-surface-3 text-cyan" : "text-ink-dim"}`}
        >
          {ICONS[tool]}
        </button>
        {open && (
          <div
            id={menuId}
            role="toolbar"
            aria-label="Drawing tools"
            className="absolute left-full top-1 z-30 ml-1 grid w-[13.5rem] grid-cols-4 gap-1 rounded-xl border border-line bg-surface-1 p-2 shadow-lg"
          >
            {TOOL_LABELS.map(([t, label]) => (
              <RailButton
                key={t}
                label={label}
                pressed={tool === t}
                onClick={() => {
                  onTool(t);
                  setOpen(false);
                }}
                big
              >
                {ICONS[t]}
              </RailButton>
            ))}
            {extras}
          </div>
        )}
      </div>
    </>
  );
}
