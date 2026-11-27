/**
 * Screen 4: Report (DESIGN §5, revised D-026). Three ranked sections instead of a card grid:
 * patterns as bars, behavior and edge & risk as aligned rows. Everything that cannot be measured
 * from this data is grouped once, with its reason. Every row opens the evidence drawer.
 */
import { useState } from "react";

import { api, type MetricResult } from "../api/client";
import { EvidenceDrawer } from "../components/EvidenceDrawer";
import { MetricRow } from "../components/MetricRow";
import { PatternBars } from "../components/PatternBars";
import { PersonaCompare } from "../components/PersonaCompare";
import { ErrorNote, Loading } from "../components/Shell";
import { INDEX_TEXT, isComputed, rankedIndices, sentence } from "../lib/explain";
import { useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";

function Section({ id, title, lead, children }: { id: string; title: string; lead: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="border-t border-line pt-8">
      <div className="grid gap-6 lg:grid-cols-[16rem_1fr]">
        <header>
          <h2 id={id} className="text-lg font-medium">{title}</h2>
          <p className="mt-2 text-sm text-ink-dim">{lead}</p>
        </header>
        <div>{children}</div>
      </div>
    </section>
  );
}

export function ReportScreen({ id }: { id: string }) {
  useTitle("Report");
  const state = useAsync(() => api.report(id), [id]);
  const compare = useAsync(() => api.compare(id), [id]);
  const isSim = state.status === "ready" && state.data.source.kind === "sim";
  const simFit = useAsync(() => (isSim ? api.compareSimulator() : Promise.resolve(null)), [isSim]);
  const [drawer, setDrawer] = useState<MetricResult | null>(null);

  if (state.status === "loading") return <Loading what="the report" />;
  if (state.status === "error") return <ErrorNote error={state.error} />;
  const r = state.data;
  const all = [...r.indices, ...r.behavioral, ...r.systematic];
  const measured = all.filter(isComputed).length;
  const ranked = rankedIndices(r.indices);
  const behavior = r.behavioral.filter(isComputed);
  const edge = r.systematic.filter(isComputed);
  const missing = all.filter((m) => !isComputed(m));

  return (
    <div className="space-y-10">
      <header className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <h1 className="text-3xl font-medium">Report</h1>
          <p className="mt-2 text-ink-dim">
            <span className="num text-ink">{r.n_trades}</span> trades ·{" "}
            <span className="num text-ink">{measured}</span> of <span className="num">{all.length}</span> results measurable from this data
          </p>
        </div>
        <p className="num text-xs text-ink-dim">{r.rules_version}</p>
      </header>

      {r.warnings.length > 0 && (
        <ul className="space-y-1 text-sm text-amber" aria-label="Report notes">
          {r.warnings.map((w) => <li key={w}>{sentence(w)}</li>)}
        </ul>
      )}

      <Section id="patterns" title="Patterns" lead="Each index runs from 0 (no sign of it in your data) to 1 (the strongest the rules can show). Select one to see the trades behind it.">
        {ranked.length ? (
          <PatternBars ranked={ranked} onOpen={setDrawer} explain={INDEX_TEXT} emphasise={ranked.length} />
        ) : (
          <p className="text-sm text-ink-dim">No pattern index can be measured from this data.</p>
        )}
      </Section>

      <Section id="personas" title="You vs personas" lead="How much your decisions resemble each of the hypothesized trading patterns. A resemblance, not a label.">
        {compare.status === "ready" ? (
          <PersonaCompare c={compare.data} title="Resemblance from this report" />
        ) : compare.status === "error" ? (
          <ErrorNote error={compare.error} />
        ) : (
          <Loading what="the comparison" />
        )}
        {simFit.status === "ready" && simFit.data && (
          <div className="mt-8 border-t border-line pt-6">
            <h3 className="mb-2 text-sm font-medium">Across your simulator sessions</h3>
            <PersonaCompare c={simFit.data} title="Resemblance from your simulator decisions" />
          </div>
        )}
      </Section>

      <Section id="behavior" title="Behavior" lead="The measurements the patterns are built from, with their 95% range and how much evidence stands behind each.">
        <ul className="divide-y divide-line rounded-lg border border-line">
          {behavior.map((m) => <MetricRow key={m.id} r={m} onOpen={setDrawer} />)}
        </ul>
      </Section>

      <Section id="edge" title="Edge and risk" lead="Whether your results show an edge, and what your risk looks like.">
        <ul className="divide-y divide-line rounded-lg border border-line">
          {edge.map((m) => <MetricRow key={m.id} r={m} onOpen={setDrawer} />)}
        </ul>
      </Section>

      {missing.length > 0 && (
        <section aria-labelledby="missing" className="border-t border-line pt-8">
          <details className="group">
            <summary className="cursor-pointer list-none">
              <h2 id="missing" className="inline text-lg font-medium">Not measurable from this data</h2>
              <span className="ml-3 num text-sm text-ink-dim">{missing.length}</span>
              <span className="ml-3 text-sm text-cyan group-open:hidden">Show</span>
              <span className="ml-3 hidden text-sm text-cyan group-open:inline">Hide</span>
            </summary>
            <ul className="mt-4 grid gap-x-8 gap-y-3 md:grid-cols-2">
              {missing.map((m) => (
                <li key={m.id} className="text-sm">
                  <span className="text-ink">{m.label}</span>
                  <span className="block text-xs text-ink-dim">{sentence(m.measured.reason ?? "not computable")}</span>
                </li>
              ))}
            </ul>
          </details>
        </section>
      )}

      <EvidenceDrawer sessionId={id} result={drawer} onClose={() => setDrawer(null)} />
    </div>
  );
}
