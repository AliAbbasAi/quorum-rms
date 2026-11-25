/**
 * Screen 3: Reveal (DESIGN §5): headline finding -> 3 strongest patterns -> systematic
 * verdict -> prop check -> "see everything".
 */
import { useMemo, useState } from "react";

import { api, type MetricResult, type PropResult, type Report } from "../api/client";
import { EvidenceDrawer } from "../components/EvidenceDrawer";
import { Measured } from "../components/Measured";
import { PropResultView } from "../components/PropResultView";
import { PropRunner } from "../components/PropRunner";
import { RevealSequence, type RevealStep } from "../components/RevealSequence";
import { ErrorNote, Loading } from "../components/Shell";
import { INDEX_TEXT, rankedIndices } from "../lib/explain";
import { navigate, useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";

const STRONG_PATTERN = 0.5; // index level worth leading with; below it the headline says so

function byId(report: Report, id: string): MetricResult | undefined {
  return [...report.behavioral, ...report.indices, ...report.systematic].find((r) => r.id === id);
}

export function RevealScreen({ id }: { id: string }) {
  useTitle("Your results");
  const state = useAsync(() => Promise.all([api.report(id), api.session(id)]), [id]);
  const [drawer, setDrawer] = useState<MetricResult | null>(null);
  const [prop, setProp] = useState<PropResult | null>(null);

  const steps = useMemo<RevealStep[]>(() => {
    if (state.status !== "ready") return [];
    const [report, session] = state.data;
    const ranked = rankedIndices(report.indices);
    const top = ranked[0];
    const open = (r: MetricResult) => () => setDrawer(r);
    const sys = ["S03", "S01", "S02", "S06"].map((k) => byId(report, k)).filter(Boolean) as MetricResult[];
    const edge = byId(report, "S04");

    return [
      {
        key: "headline",
        title: top && (top.measured.value ?? 0) >= STRONG_PATTERN ? "The pattern that stands out" : "No single pattern dominates",
        content: top ? (
          <div className="max-w-xl space-y-4">
            <Measured label={top.label} m={top.measured} size="lg" onEvidence={open(top)} />
            <p className="text-ink-dim">{INDEX_TEXT[top.id]}</p>
            {report.warnings.length > 0 && <p className="text-sm text-amber">{report.warnings[0]}</p>}
          </div>
        ) : (
          <p className="text-ink-dim">None of the pattern indices can be measured from this data yet. The report shows what each one needs.</p>
        ),
      },
      {
        key: "patterns",
        title: "Your three strongest patterns",
        content: (
          <div className="grid gap-4 md:grid-cols-3">
            {ranked.slice(0, 3).map((r) => (
              <Measured key={r.id} label={r.label} m={r.measured} hint={INDEX_TEXT[r.id]} onEvidence={open(r)} />
            ))}
            {ranked.length === 0 && <p className="text-ink-dim">Not enough data to rank patterns.</p>}
          </div>
        ),
      },
      {
        key: "systematic",
        title: "Is there an edge?",
        content: (
          <div className="space-y-4">
            {edge && <p className="max-w-2xl text-lg">{edge.notes[0]}</p>}
            <div className="grid gap-4 md:grid-cols-4">
              {sys.map((r) => (
                <Measured key={r.id} label={r.label} m={r.measured} onEvidence={open(r)} />
              ))}
            </div>
          </div>
        ),
      },
      {
        key: "prop",
        title: "Would it pass an evaluation?",
        content: (
          <div className="space-y-6">
            <PropRunner sessionId={id} defaultSize={session.starting_balance ?? null} onResult={setProp} compact />
            {prop && <PropResultView r={prop} compact />}
          </div>
        ),
      },
    ];
  }, [state, prop, id]);

  if (state.status === "loading") return <Loading what="your results" />;
  if (state.status === "error") return <ErrorNote error={state.error} />;

  return (
    <div className="mx-auto max-w-5xl">
      <h1 className="sr-only">Your results</h1>
      <RevealSequence steps={steps} onFinish={() => navigate(`/s/${id}/report`)} />
      <EvidenceDrawer sessionId={id} result={drawer} onClose={() => setDrawer(null)} />
    </div>
  );
}
