/** Profile picker + account size + run. Firm-modelled profiles show their notice (D-022). */
import { useId, useMemo, useState } from "react";

import { api, type PropResult, type RuleSet } from "../api/client";
import { profileFirm } from "../lib/format";
import { useAsync } from "../lib/useAsync";
import { Button } from "./Button";
import { useHaptics } from "./HapticProvider";
import { useSound } from "./SoundProvider";

interface Props {
  sessionId: string;
  defaultSize: number | null;
  onResult: (r: PropResult) => void;
  compact?: boolean;
}

export function PropRunner({ sessionId, defaultSize, onResult, compact = false }: Props) {
  const ids = useId();
  const profiles = useAsync(() => api.profiles(), []);
  const [profileId, setProfileId] = useState("ftmo_2step");
  const [size, setSize] = useState(defaultSize ? String(defaultSize) : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { play } = useSound();
  const { buzz } = useHaptics();

  const groups = useMemo(() => {
    if (profiles.status !== "ready") return [];
    const by = new Map<string, RuleSet[]>();
    for (const p of profiles.data) {
      const firm = profileFirm(p.id);
      by.set(firm, [...(by.get(firm) ?? []), p]);
    }
    return [...by.entries()];
  }, [profiles]);
  const selected = profiles.status === "ready" ? profiles.data.find((p) => p.id === profileId) : undefined;
  const sizeValue = size.trim() === "" ? null : Number(size);
  const sizeInvalid = sizeValue !== null && !(sizeValue > 0);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await api.prop(sessionId, { profile_id: profileId, account_size: sizeValue, sizing: "auto", paths: 10000 });
      if (r.status === "failed") {
        play("breach");
        buzz("breach");
      } else play("confirm");
      onResult(r);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={`rounded-lg border border-line bg-surface-1 ${compact ? "p-4" : "p-6"}`}>
      <div className="grid gap-4 sm:grid-cols-[2fr_1fr_auto] sm:items-end">
        <label className="flex flex-col gap-1 text-sm">
          <span>Account rules</span>
          <select
            value={profileId}
            onChange={(e) => setProfileId(e.target.value)}
            className="min-h-11 rounded-md border border-line bg-surface-2 px-3"
            disabled={profiles.status !== "ready"}
          >
            {groups.map(([firm, list]) => (
              <optgroup key={firm} label={firm}>
                {list.map((p) => (
                  <option key={p.id} value={p.id}>{p.display_name}</option>
                ))}
              </optgroup>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span>Account size</span>
          <input
            inputMode="decimal"
            value={size}
            onChange={(e) => setSize(e.target.value)}
            placeholder={selected ? String(selected.account_size) : "10000"}
            aria-invalid={sizeInvalid}
            className="num min-h-11 rounded-md border border-line bg-surface-2 px-3"
          />
        </label>
        <Button onClick={run} disabled={busy || sizeInvalid || profiles.status !== "ready"} sound={null}>
          {busy ? "Checking…" : "Run check"}
        </Button>
      </div>
      {selected?.provenance && (
        <p id={`${ids}-notice`} className="mt-3 text-xs text-ink-dim">
          {selected.provenance.notice} Rules verified against official pages on{" "}
          <span className="num">{selected.provenance.verified_on}</span>
          {selected.provenance.status !== "verified_official" ? " (some points needed interpretation)" : ""}.
        </p>
      )}
      {error && <p role="alert" className="mt-3 text-sm text-red">{error}</p>}
    </div>
  );
}
