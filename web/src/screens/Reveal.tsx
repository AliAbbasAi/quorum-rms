/**
 * Screen 3: Reveal (DESIGN §5): headline finding -> patterns ranked -> is there an edge ->
 * prop check -> "see everything". Each step leads with one figure and one visual moment.
 */
import { useReducedMotion } from "motion/react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { api, type MetricResult, type PropResult, type Report } from "../api/client";
import { EquityLine } from "../components/EquityLine";
import { EvidenceDrawer } from "../components/EvidenceDrawer";
import { IntervalLine } from "../components/IntervalLine";
import { useCountUp } from "../components/Measured";
import { PatternBars } from "../components/PatternBars";
import { PropResultView } from "../components/PropResultView";
import { PropRunner } from "../components/PropRunner";
import { RevealSequence, type RevealStep } from "../components/RevealSequence";
import { ErrorNote, Loading } from "../components/Shell";
import { StrengthDots } from "../components/StrengthDots";
import { TradeStrip } from "../components/TradeStrip";
import { INDEX_TEXT, rankedIndices, refsOf, sentence } from "../lib/explain";
import { formatValue } from "../lib/format";
import { Link, navigate, useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";
import { TickRead } from "../components/TickRead";
import { Button } from "../components/Button";

const STRONG_PATTERN = 0.5;

const STRENGTH_TEXT: Record<string, string> = {
  strong: "Strong evidence",
  moderate: "Moderate evidence",
  weak: "Weak evidence: treat as a lead to check, not a conclusion",
  insufficient: "Not enough evidence",
};

function byId(report: Report, id: string): MetricResult | undefined {
  return [...report.behavioral, ...report.indices, ...report.systematic].find((r) => r.id === id);
}

function BigFigure({ r }: { r: MetricResult }) {
  const v = useCountUp(r.measured.value ?? null);
  return (
    <p className="num text-7xl leading-none text-ink" aria-label={`${r.label}: ${formatValue(r.measured.value ?? 0, r.measured.unit)}`}>
      {formatValue(v ?? 0, r.measured.unit)}
    </p>
  );
}

function Figure({ r, onOpen }: { r: MetricResult | undefined; onOpen: (r: MetricResult) => void }) {
  if (!r) return null;
  const m = r.measured;
  const ok = m.status === "computed" && m.value !== null && m.value !== undefined;
  return (
    <button type="button" onClick={() => onOpen(r)} className="rounded-md p-2 text-left transition-colors hover:bg-surface-1">
      <span className="block text-xs text-ink-dim">{r.label}</span>
      <span className="num mt-1 block text-xl text-ink">{ok ? formatValue(m.value as number, m.unit) : "—"}</span>
    </button>
  );
}

const SCAN_MS = 2600;

/** Your trades are read one tick each before the levels open (B+). Every count is the report's own. */
function Scan({ report, onDone }: { report: Report; onDone: () => void }) {
  const reduced = Boolean(useReducedMotion());
  const [p, setP] = useState(0);
  const steps = [
    `Reading ${report.n_trades} trades`,
    `Checking ${report.behavioral.length} behaviors`,
    `Testing for an edge with ${report.systematic.length} measures`,
    `Building ${report.indices.length} pattern indices`,
  ];
  useEffect(() => {
    if (reduced) {
      onDone();
      return;
    }
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const k = Math.min(1, (now - start) / SCAN_MS);
      setP(k);
      if (k < 1) raf = requestAnimationFrame(tick);
      else window.setTimeout(onDone, 350);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [reduced, onDone]);
  return (
    <section aria-label="Scanning your trades" className="grid items-center gap-10 lg:grid-cols-[1fr_1fr]">
      <div className="rounded-xl border border-line bg-surface-1 p-8">
        <p className="num text-sm text-ink-dim">
          trade <span className="text-ink">{Math.max(1, Math.round(p * report.n_trades))}</span> of {report.n_trades}
        </p>
        <div className="mt-6">
          <TickRead n={report.n_trades} read={p * report.n_trades} className="h-28" />
        </div>
      </div>
      <div>
        <h1 className="font-display text-5xl">Scanning your trades</h1>
        <ol className="mt-8 space-y-4" aria-live="polite">
          {steps.map((text, k) => {
            const done = p >= (k + 1) / steps.length;
            const active = !done && p >= k / steps.length;
            return (
              <li key={text} className={`flex items-center gap-3 ${done ? "text-ink" : active ? "text-ink" : "text-ink-dim"}`}>
                <span
                  className={`grid h-6 w-6 place-items-center rounded-full border text-xs ${done ? "border-cyan bg-cyan text-black" : "border-line"}`}
                  aria-hidden="true"
                >
                  {done ? "✓" : ""}
                </span>
                <span>{text}</span>
                <span className="sr-only">{done ? "done" : active ? "in progress" : "waiting"}</span>
              </li>
            );
          })}
        </ol>
        <Button variant="ghost" className="mt-8" onClick={onDone} sound={null}>
          Skip to the results
        </Button>
      </div>
    </section>
  );
}

export function RevealScreen({ id }: { id: string }) {
  useTitle("Your results");
  const state = useAsync(() => Promise.all([api.report(id), api.session(id), api.equity(id)]), [id]);
  const [drawer, setDrawer] = useState<MetricResult | null>(null);
  const [prop, setProp] = useState<PropResult | null>(null);
  // straight after an import the brain scans first; a revisit goes to the levels
  const [scanning, setScanning] = useState(() => new URLSearchParams(window.location.search).has("scan"));
  const endScan = useCallback(() => {
    setScanning(false);
    window.history.replaceState(null, "", `/s/${id}/reveal`);
  }, [id]);

  const steps = useMemo<RevealStep[]>(() => {
    if (state.status !== "ready") return [];
    const [report, session, equity] = state.data;
    const order = equity.points.map((p) => p.trade_id);
    const ranked = rankedIndices(report.indices);
    const top = ranked[0];
    const coverage = top?.components.coverage?.value;
    const expectancy = byId(report, "S03");
    const edge = byId(report, "S04");

    return [
      {
        key: "headline",
        tone: top && (top.measured.value ?? 0) >= STRONG_PATTERN ? "amber" : "cyan",
        title: top && (top.measured.value ?? 0) >= STRONG_PATTERN ? `${top.label.replace(" index", "")} stands out` : "No single pattern dominates",
        content: top ? (
          <div className="max-w-3xl space-y-8">
            <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
              <BigFigure r={top} />
              <div className="pb-2">
                <p className="text-sm text-ink-dim">on a 0 to 1 scale</p>
                <p className="mt-1 flex items-center gap-2 text-sm text-ink-dim">
                  <StrengthDots strength={top.measured.evidence_strength} />
                  {STRENGTH_TEXT[top.measured.evidence_strength]}
                </p>
              </div>
            </div>
            <p className="text-lg text-ink">{INDEX_TEXT[top.id]}</p>
            {refsOf(top).length > 0 && <TradeStrip order={order} lit={refsOf(top)} label="the trades behind this pattern" />}
            <p className="text-sm text-ink-dim">
              {coverage !== null && coverage !== undefined && coverage < 1
                ? `Built from ${Math.round(coverage * 100)}% of its inputs; the rest need data this export does not have. `
                : ""}
              <button type="button" className="text-cyan underline-offset-4 hover:underline" onClick={() => setDrawer(top)}>
                See how it was measured
              </button>
            </p>
          </div>
        ) : (
          <p className="max-w-xl text-ink-dim">None of the pattern indices can be measured from this data yet. The report lists what each one needs.</p>
        ),
      },
      {
        key: "patterns",
        tone: "amber",
        title: "Your patterns, ranked",
        content: (
          <div className="max-w-4xl">
            {ranked.length ? (
              <PatternBars ranked={ranked} onOpen={setDrawer} explain={INDEX_TEXT} />
            ) : (
              <p className="text-ink-dim">Not enough data to rank patterns.</p>
            )}
          </div>
        ),
      },
      {
        key: "systematic",
        tone: "cyan",
        title: "Is there an edge?",
        content: (
          <div className="max-w-4xl space-y-10">
            {edge && <p className="text-2xl leading-snug text-ink">{sentence(edge.notes[0] ?? "")}</p>}
            <EquityLine data={equity} height={180} />
            {expectancy && expectancy.measured.ci95 && (
              <div>
                <p className="text-sm text-ink-dim">
                  Average result per trade: <span className="num text-ink">{formatValue(expectancy.measured.value ?? 0, expectancy.measured.unit)}</span>, with its 95% range
                </p>
                <IntervalLine m={expectancy.measured} label="Average result per trade" />
              </div>
            )}
            <div className="flex flex-wrap gap-x-6 gap-y-2 border-t border-line pt-4">
              {["S01", "S02", "S05", "S06"].map((k) => <Figure key={k} r={byId(report, k)} onOpen={setDrawer} />)}
            </div>
          </div>
        ),
      },
      {
        key: "prop",
        tone: "cyan",
        title: "Would it pass an evaluation?",
        content: (
          <div className="max-w-5xl space-y-6">
            <PropRunner sessionId={id} defaultSize={session.starting_balance ?? null} onResult={setProp} compact />
            {prop && <PropResultView r={prop} compact order={order} />}
          </div>
        ),
      },
    ];
  }, [state, prop, id]);

  if (state.status === "loading") return <Loading what="your results" />;
  if (state.status === "error") return <ErrorNote error={state.error} />;
  if (scanning) return <Scan report={state.data[0]} onDone={endScan} />;

  return (
    <div>
      <h1 className="sr-only">Your results</h1>
      <p className="mb-6 text-right text-xs">
        <Link href={`/s/${id}/preview`} className="text-ink-dim underline-offset-4 hover:text-ink hover:underline">
          Check how your file was read
        </Link>
      </p>
      <RevealSequence steps={steps} onFinish={() => navigate(`/s/${id}/report`)} />
      <EvidenceDrawer sessionId={id} result={drawer} onClose={() => setDrawer(null)} />
    </div>
  );
}
