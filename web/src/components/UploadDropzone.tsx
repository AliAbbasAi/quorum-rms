/** Drop zone + file picker. Keyboard: the whole zone is a button that opens the picker. */
import { useRef, useState, type DragEvent } from "react";

const ACCEPT = ".csv,.txt,.xlsx,.xlsm";

interface Props {
  onFile: (file: File) => void;
  busy?: boolean;
}

export function UploadDropzone({ onFile, busy = false }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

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
        className={`flex min-h-96 w-full flex-col items-center justify-center gap-3 rounded-lg border border-dashed px-8 text-center transition-colors ${
          over ? "border-cyan bg-surface-2" : "border-line bg-surface-1 hover:border-ink-dim"
        } ${busy ? "opacity-60" : ""}`}
      >
        <span className="text-xl text-ink">{busy ? "Reading your file…" : "Drop your trade history here"}</span>
        <span className="text-sm text-ink-dim">
          or press to choose a file. CSV or Excel, from Binance, Bybit, MT5 or any platform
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
