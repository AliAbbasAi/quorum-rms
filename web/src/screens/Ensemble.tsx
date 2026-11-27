/**
 * Persona ensemble (P5 VS-1, ENSEMBLE_SPEC §9): one historical moment, three hypothesized personas
 * react from the same starting state, and the meta panel aggregates them. Persona numbers are model
 * outputs, never measurements of the user. Prototype quality until PD (D-027); characters later.
 */
import { Suspense, lazy, useState } from "react";

import { api, type EnsembleRunOut, type Measured as M } from "../api/client";
import { Button } from "../components/Button";
import { ErrorNote, Loading } from "../components/Shell";
import { Panel } from "../components/TerminalParts";
import { useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";

const EventChart = lazy(() => import("../components/EventChart"));

type Reaction = EnsembleRunOut["result"]["reactions"][number];

const EDGE: Record<string, string> = {
  revenge_trader: "border-l-red",
  stable_professional: "border-l-cyan",
  hopium_holder: "border-l-amber",
  hyper_scalper: "border-l-green",
  momentum_chaser: "border-l-cyan-deep",
  hesitant_perfectionist: "border-l-ink-dim",
  post_drawdown_cautious: "border-l-ink",
  narrative_maxi: "border-l-amber",
};
const STATUS_LABEL: Record<string, string> = {
  ok: "ok",
  policy_fallback: "policy fallback",
  failed: "failed",
  timeout: "timed out",
  invalid: "invalid",
};
const ACTION_LABEL: Record<string, string> = {
  ENTER_LONG: "Enter long",
  ENTER_SHORT: "Enter short",
  STAND_ASIDE: "Stand aside",
  HOLD: "Hold",
  ADD: "Add",
  EXIT: "Exit",
  MOVE_STOP_AWAY: "Move stop away",
};

const v = (m: M | null | undefined) => (m && m.status === "computed" && m.value != null ? m.value : null);
const f2 = (m: M | null | undefined) => {
  const x = v(m);
  return x == null ? "n/a" : x.toFixed(2);
};

function Bar({ label, value, accent }: { label: string; value: number; accent?: boolean }) {
  return (
    <div className="grid grid-cols-[8rem_1fr_3rem] items-center gap-2 text-xs">
      <span className={accent ? "text-ink" : "text-ink-dim"}>{label}</span>
      <span className="relative h-1.5 rounded-full bg-surface-2" aria-hidden="true">
        <span className={`absolute inset-y-0 left-0 rounded-full ${accent ? "bg-cyan" : "bg-ink-dim"}`} style={{ width: `${Math.max(2, value * 100)}%` }} />
      </span>
      <span className="num justify-self-end">{value.toFixed(2)}</span>
    </div>
  );
}

function PersonaTile({ r }: { r: Reaction }) {
  const o = r.output;
  const pis = Object.entries(r.pi).sort((a, b) => (v(b[1]) ?? 0) - (v(a[1]) ?? 0));
  return (
    <article className={`rounded-lg border border-line border-l-4 bg-surface-1 p-4 ${EDGE[r.agent_key] ?? "border-l-line"}`} aria-label={r.display}>
      <header className="flex items-baseline justify-between gap-2">
        <h3 className="font-medium">{r.display}</h3>
        <span className={`text-xs ${r.status === "ok" ? "text-ink-dim" : "text-amber"}`}>{STATUS_LABEL[r.status] ?? r.status}</span>
      </header>
      {o ? (
        <>
          <p className="mt-2 text-lg">{ACTION_LABEL[o.action] ?? o.action}</p>
          <p className="num text-xs text-ink-dim">
            size x{f2(o.size_multiplier)}
            {o.stop_atr_mult ? `, stop ${f2(o.stop_atr_mult)} ATR` : ""} · rules {o.rules_fired.join(", ") || "none"}
          </p>
          <div className="mt-3 space-y-1">
            <p className="text-xs text-ink-dim">Policy probabilities</p>
            {pis.map(([a, m]) => (
              <Bar key={a} label={ACTION_LABEL[a] ?? a} value={v(m) ?? 0} accent={a === o.action} />
            ))}
          </div>
          <div className="mt-3 space-y-1">
            <p className="text-xs text-ink-dim">Persona model state (not a reading of you)</p>
            {Object.entries(o.emotional_state).map(([k, m]) => (
              <Bar key={k} label={k} value={v(m) ?? 0} />
            ))}
          </div>
          {o.active_biases.length > 0 && <p className="mt-2 text-xs text-ink-dim">Patterns: {o.active_biases.join(", ").replaceAll("_", " ")}</p>}
          <p className="mt-3 text-sm">{o.rationale}</p>
          <p className="mt-1 text-xs text-ink-dim">Evidence: {o.evidence_refs.join(", ")}</p>
        </>
      ) : (
        <p className="mt-2 text-sm text-ink-dim">No answer{r.error ? `: ${r.error}` : ""}.</p>
      )}
      {r.status === "policy_fallback" && r.error && <p className="mt-2 text-xs text-amber">LLM answer rejected ({r.error}); the policy chose.</p>}
    </article>
  );
}

function Result({ run }: { run: EnsembleRunOut }) {
  const res = run.result;
  const agg = res.meta.aggregate;
  return (
    <div className="mt-8 space-y-6">
      <Panel title={`Scenario: ${res.scenario.label}, as of ${res.scenario.as_of.replace("T", " ").replace("Z", " UTC")}`}>
        <p className="text-sm">{res.scenario.brief_text}</p>
        <p className="mt-1 text-xs text-ink-dim">Brief: {res.scenario.brief_source === "llm" ? "LLM, checked against the facts" : "template"}</p>
        <dl className="mt-3 grid gap-x-6 gap-y-1 text-xs sm:grid-cols-3">
          {res.scenario.facts.map((fct) => (
            <div key={fct.id} className="flex justify-between gap-2">
              <dt className="text-ink-dim">{fct.label}</dt>
              <dd className="num">{fct.text ?? (v(fct.value) != null ? `${v(fct.value)} ${fct.value?.unit === "ratio" || fct.value?.unit === "score 0-1" ? "" : fct.value?.unit}` : "n/a")}</dd>
            </div>
          ))}
        </dl>
      </Panel>
      <p className="text-sm text-ink-dim">
        Persona state: {res.state.label}. Mode: {res.mode === "policy_only" ? "policy only" : "policy-bounded LLM"}, seed {res.seed}. Status {res.status}, coverage {f2(res.coverage)}.
      </p>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {res.reactions.map((r) => (
          <PersonaTile key={r.agent_key} r={r} />
        ))}
      </div>
      <Panel title="Meta agent">
        <p className="text-sm">{res.meta.summary_text}</p>
        <p className="mt-1 text-xs text-ink-dim">Summary: {res.meta.summary_source === "llm" ? "LLM, checked against the aggregate" : "template"}</p>
        <dl className="mt-3 grid gap-x-6 gap-y-1 text-xs sm:grid-cols-3">
          <div className="flex justify-between"><dt className="text-ink-dim">Disagreement (0-1)</dt><dd className="num">{f2(agg.disagreement)}</dd></div>
          <div className="flex justify-between"><dt className="text-ink-dim">Risk-on share</dt><dd className="num">{f2(agg.polarization)}</dd></div>
          <div className="flex justify-between"><dt className="text-ink-dim">Mean size</dt><dd className="num">x{f2(agg.size_mean)}</dd></div>
        </dl>
        {agg.divergence.length > 0 && <p className="mt-2 text-xs">Differs from the benchmark: {agg.divergence.join("; ")}</p>}
      </Panel>
      <p className="text-xs text-ink-dim">
        Personas are hypothesized behavioral patterns with v0 (uncalibrated) parameters, not people. Persona files {Object.entries(res.provenance.persona_hashes).map(([k, h]) => `${k} ${h}`).join(", ")}.
        {res.provenance.model_ids.length > 0 && ` Model ${res.provenance.model_ids.join(", ")}, ${res.provenance.calls.length} calls.`}
      </p>
    </div>
  );
}

export function EnsembleScreen() {
  useTitle("Persona ensemble");
  const cfg = useAsync(() => api.ensembleConfig(), []);
  const [eventId, setEventId] = useState<string | null>(null);
  const [state, setState] = useState("flat_after_loss");
  const [mode, setMode] = useState<"policy_only" | "policy_bounded_llm">("policy_only");
  const [seed, setSeed] = useState("1");
  const [run, setRun] = useState<EnsembleRunOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const ev = eventId ?? (cfg.status === "ready" ? (cfg.data.events[0]?.id ?? null) : null);
  const candles = useAsync(() => (ev ? api.ensembleCandles(ev) : Promise.resolve([])), [ev]);

  if (cfg.status === "loading") return <Loading what="the ensemble" />;
  if (cfg.status === "error") return <ErrorNote error={cfg.error} />;
  const c = cfg.data;
  const event = c.events.find((e) => e.id === ev);

  const go = async () => {
    if (!ev) return;
    setBusy(true);
    setError(null);
    try {
      setRun(await api.ensembleRun({ event_id: ev, state, mode, seed: Math.max(0, Math.floor(Number(seed) || 0)) }));
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <h1 className="text-2xl font-medium">Persona ensemble</h1>
      <p className="mt-2 max-w-3xl text-sm text-ink-dim">
        Eight hypothesized behavioral patterns react to the same historical moment from the same starting state. Each persona's rules set the
        probabilities; the LLM mode may only choose among the permitted actions and explain them.
      </p>
      <div className="mt-6 grid gap-4 sm:grid-cols-4">
        <label className="flex flex-col gap-1 text-sm">
          <span>Event</span>
          <select value={ev ?? ""} onChange={(e) => { setEventId(e.target.value); setRun(null); }} className="min-h-10 rounded-md border border-line bg-surface-2 px-3">
            {c.events.map((e) => (
              <option key={e.id} value={e.id}>{e.label}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span>Persona starting state</span>
          <select value={state} onChange={(e) => setState(e.target.value)} className="min-h-10 rounded-md border border-line bg-surface-2 px-3">
            {c.states.map((s) => (
              <option key={s.id} value={s.id}>{s.label}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span>Mode</span>
          <select value={mode} onChange={(e) => setMode(e.target.value as typeof mode)} className="min-h-10 rounded-md border border-line bg-surface-2 px-3">
            <option value="policy_only">Policy only</option>
            <option value="policy_bounded_llm" disabled={!c.llm_available}>
              Policy-bounded LLM{c.llm_available ? "" : " (needs an API key)"}
            </option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span>Seed</span>
          <input inputMode="numeric" value={seed} onChange={(e) => setSeed(e.target.value)} className="num min-h-10 rounded-md border border-line bg-surface-2 px-3" />
        </label>
      </div>
      {!c.llm_available && <p className="mt-2 text-xs text-ink-dim">LLM mode is off: add ANTHROPIC_API_KEY to the repository's .env file and reload.</p>}
      {event && (
        <div className="mt-6">
          <Panel title={`${event.label} · ${event.symbol} ${event.interval}, ${event.window_days} days up to ${event.as_of.replace("T", " ").replace("Z", " UTC")}`}>
            {candles.status === "ready" ? (
              <Suspense fallback={<Loading what="the chart" />}>
                <EventChart candles={candles.data} label={event.label} />
              </Suspense>
            ) : candles.status === "error" ? (
              <ErrorNote error={candles.error} />
            ) : (
              <Loading what="candles" />
            )}
          </Panel>
        </div>
      )}
      <div className="mt-4">
        <Button onClick={go} disabled={busy || !ev} sound="confirm">
          {busy ? "Running…" : "Run the ensemble"}
        </Button>
      </div>
      {error && <div className="mt-4"><ErrorNote error={error} /></div>}
      {run && <Result run={run} />}
    </div>
  );
}
