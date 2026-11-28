/** Drop zone + file picker. Keyboard: the whole zone is a button that opens the picker. */
import { useReducedMotion } from "motion/react";
import { useRef, useState, type DragEvent } from "react";

import { Swarm } from "../landing/particles";

const ACCEPT = ".csv,.txt,.xlsx,.xlsm";

interface Props {
  onFile: (file: File) => void;
  busy?: boolean;
}

export function UploadDropzone({ onFile, busy = false }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const reduced = Boolean(useReducedMotion());

  const drop = (e: DragEvent<HTMLButtonElement>) => {
    e.preventDefault();
    setOver(false);
    const f = e.dataTransfer.files[0];
    if (f && !busy) onFile(f);
  };

  return (
    <>
      <button
        type="button"
        disabled={busy}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={`relative flex min-h-[26rem] w-full flex-col items-center justify-center gap-3 overflow-hidden rounded-3xl border border-dashed px-8 text-center transition-colors ${
          over ? "border-lime bg-surface-2" : "border-line bg-surface-1 hover:border-ink-dim"
        }`}
      >
        <Swarm mode={busy ? "busy" : over ? "over" : "idle"} reduced={reduced} />
        <span className="relative font-display text-3xl font-black tracking-tight text-ink">
          {busy ? "Reading your file…" : over ? "Let go." : "Drop your trades here"}
        </span>
        <span className="relative max-w-md text-sm text-ink-dim">
          or press to choose a file. CSV or Excel, from Binance, Bybit, MT5 or any platform. It stays on this computer.
        </span>
      </button>
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        className="sr-only"
        aria-label="Choose a trade history file"
        tabIndex={-1}
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onFile(f);
          e.target.value = "";
        }}
      />
    </>
  );
}
