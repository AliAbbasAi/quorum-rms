/**
 * Screen 3: Reveal (DESIGN §5): headline finding -> patterns ranked -> is there an edge ->
 * prop check -> "see everything". Each step leads with one figure and one visual moment.
 */
import { useMemo, useState } from "react";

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
import { navigate, useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";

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

export function RevealScreen({ id }: { id: string }) {
  useTitle("Your results");
  const state = useAsync(() => Promise.all([api.report(id), api.session(id), api.equity(id)]), [id]);
  const [drawer, setDrawer] = useState<MetricResult | null>(null);
  const [prop, setProp] = useState<PropResult | null>(null);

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

  return (
    <div>
      <h1 className="sr-only">Your results</h1>
      <RevealSequence steps={steps} onFinish={() => navigate(`/s/${id}/report`)} />
      <EvidenceDrawer sessionId={id} result={drawer} onClose={() => setDrawer(null)} />
    </div>
  );
}
