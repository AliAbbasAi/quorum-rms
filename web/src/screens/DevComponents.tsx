/** /dev/components (DESIGN §7): every component and state on one page. Sample data is labelled. */
import { AnimatePresence, useReducedMotion } from "motion/react";
import { useState } from "react";

import type { Measured as M } from "../api/client";
import { Button } from "../components/Button";
import { Measured } from "../components/Measured";
import { RevengeTrader } from "../components/characters/RevengeTrader";
import { PersonaAvatar } from "../components/PersonaAvatar";
import { LevelUp } from "../components/Progress";
import { ProvenanceBadge } from "../components/ProvenanceBadge";
import { Quo } from "../components/Quo";
import { RevealSequence } from "../components/RevealSequence";
import { StrengthDots } from "../components/StrengthDots";
import { useToast } from "../components/ToastFeedback";
import { UploadDropzone } from "../components/UploadDropzone";
import { PERSONAS } from "../lib/personas";
import { useTitle } from "../lib/router";

const base: Omit<M, "value" | "status" | "evidence_strength"> = {
  unit: "share",
  kind: "metric",
  provenance: "engineering_rule",
  reason: null,
  n_obs: 42,
  ci95: { low: 0.41, high: 0.68, method: "wilson", seed: null },
  evidence_refs: ["t001", "t002"],
  rules_version: "rules-2026.11.2",
  data_origin: "synthetic",
};

export const SAMPLES: Record<string, M> = {
  computedStrong: { ...base, value: 0.55, status: "computed", evidence_strength: "strong" },
  computedWeak: { ...base, value: 1.86, unit: "coefficient of variation", status: "computed", evidence_strength: "weak", ci95: null },
  insufficient: { ...base, value: null, status: "insufficient_data", evidence_strength: "insufficient", reason: "needs 3 more losses (have 5, need 8)", ci95: null },
  notComputable: { ...base, value: null, status: "not_computable", evidence_strength: "insufficient", reason: "export has no opening times, so timing between trades cannot be measured", ci95: null },
  model: { ...base, value: 0.229, unit: "probability", kind: "model_prediction", status: "computed", evidence_strength: "weak", ci95: null },
};

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-4">
      <h2 className="text-lg font-medium">{title}</h2>
      {children}
    </section>
  );
}

export function DevComponents() {
  useTitle("Components");
  const { toast } = useToast();
  return (
    <div className="space-y-12">
      <div>
        <h1 className="text-3xl font-medium">Components</h1>
        <p className="mt-2 text-ink-dim">Every state of the DESIGN §7 set. All values on this page are synthetic samples.</p>
      </div>
      <Section title="Button">
        <div className="flex flex-wrap gap-4">
          <Button>Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button disabled>Disabled</Button>
        </div>
      </Section>
      <Section title="Measured">
        <div className="grid gap-4 md:grid-cols-3">
          <Measured label="Computed, strong evidence" m={SAMPLES.computedStrong!} onEvidence={() => toast("Evidence drawer opens here")} />
          <Measured label="Computed, weak evidence" m={SAMPLES.computedWeak!} />
          <Measured label="Model estimate" m={SAMPLES.model!} />
          <Measured label="Insufficient data" m={SAMPLES.insufficient!} />
          <Measured label="Not computable" m={SAMPLES.notComputable!} />
        </div>
      </Section>
      <Section title="StrengthDots and ProvenanceBadge">
        <div className="flex flex-wrap items-center gap-6">
          {(["insufficient", "weak", "moderate", "strong"] as const).map((s) => (
            <span key={s} className="flex items-center gap-2 text-sm text-ink-dim"><StrengthDots strength={s} /> {s}</span>
          ))}
          <ProvenanceBadge m={{ provenance: "observed_finding", kind: "observed_finding", data_origin: "real" }} />
          <ProvenanceBadge m={{ provenance: "engineering_rule", kind: "model_prediction", data_origin: "synthetic" }} />
        </div>
      </Section>
      <Section title="UploadDropzone">
        <UploadDropzone onFile={(f) => toast(`Picked ${f.name}`)} />
      </Section>
      <Section title="ToastFeedback">
        <div className="flex gap-4">
          <Button variant="secondary" onClick={() => toast("Saved", "info")}>Info toast</Button>
          <Button variant="secondary" onClick={() => toast("Check your mapping", "warn")}>Warning toast</Button>
          <Button variant="secondary" onClick={() => toast("Import failed", "error")}>Error toast</Button>
        </div>
      </Section>
      <Section title="RevealSequence">
        <div className="rounded-lg border border-line p-6">
          <RevealSequence
            steps={[
              { key: "a", title: "First finding", content: <p className="text-ink-dim">Step content.</p> },
              { key: "b", title: "Second finding", content: <p className="text-ink-dim">More content.</p> },
            ]}
            onFinish={() => toast("Finished")}
            finishLabel="Finish"
          />
        </div>
      </Section>

      <Section title="Revenge Trader prototype (D-043)">
        <RevengeStates />
      </Section>

      <Section title="Persona characters">
        <ul className="grid grid-cols-2 gap-4 rounded-lg border border-line p-6 sm:grid-cols-4">
          {PERSONAS.map((p) => (
            <li key={p.key} className="grid justify-items-center gap-2 text-center">
              <PersonaAvatar persona={p.key} size={112} />
              <span className="text-sm">{p.name}</span>
              <span className="text-xs text-ink-dim">{p.motion}</span>
            </li>
          ))}
        </ul>
      </Section>

      <Section title="Quo and the level-up moment">
        <QuoStates />
      </Section>
    </div>
  );
}

function QuoStates() {
  const reduce = Boolean(useReducedMotion());
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-wrap items-end gap-8 rounded-lg border border-line p-6">
      {(["idle", "jump", "burst"] as const).map((m) => (
        <figure key={m} className="grid justify-items-center gap-2">
          <Quo size={140} mood={m} reduced={reduce} />
          <figcaption className="text-xs text-ink-dim">{m}</figcaption>
        </figure>
      ))}
      <Button variant="secondary" onClick={() => setOpen(true)}>
        Show a level-up (sample)
      </Button>
      <AnimatePresence>{open && <LevelUp level={3} line="12 stops respected in a row." onClose={() => setOpen(false)} />}</AnimatePresence>
    </div>
  );
}

function RevengeStates() {
  const reduce = Boolean(useReducedMotion());
  const [strength, setStrength] = useState(0.35);
  const [measured, setMeasured] = useState(true);
  const [reacting, setReacting] = useState(false);
  return (
    <div className="grid gap-6 rounded-lg border border-line p-6 md:grid-cols-[1fr_16rem]">
      <div className="flex flex-wrap items-end justify-around gap-6">
        {[
          ["Gallery", 104],
          ["Detail", 180],
          ["Phone", 84],
        ].map(([label, size]) => (
          <figure key={label} className="grid justify-items-center gap-2">
            <RevengeTrader size={size as number} strength={measured ? strength : null} hovered={false} reacting={reacting} look={null} reduced={reduce} />
            <figcaption className="text-xs text-ink-dim">
              {label} · {size}px
            </figcaption>
          </figure>
        ))}
      </div>
      <div className="grid content-start gap-4 text-sm">
        <label className="grid gap-2">
          <span className="text-ink-dim">Post-loss re-entry index (sample value, not your data)</span>
          <input type="range" min={0} max={1} step={0.05} value={strength} disabled={!measured} onChange={(e) => setStrength(Number(e.target.value))} />
          <span className="num">{measured ? strength.toFixed(2) : "not measured"}</span>
        </label>
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={!measured} onChange={(e) => setMeasured(!e.target.checked)} /> Not measured (neutral pose)
        </label>
        <Button
          variant="secondary"
          onClick={() => {
            setReacting(true);
            window.setTimeout(() => setReacting(false), 800);
          }}
        >
          Play the selection reaction
        </Button>
      </div>
    </div>
  );
}
