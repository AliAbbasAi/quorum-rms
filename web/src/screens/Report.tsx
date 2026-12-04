/**
 * The profile (DESIGN.md §2, PD-5; was "Report", D-026). A summary strip first (strongest pattern,
 * edge, closest persona), then the ranked sections: patterns, you vs personas, behavior, edge and
 * risk, the prop check and your other sessions. Everything that cannot be measured from this data
 * is grouped once, with its reason. Every figure opens the evidence drawer.
 */
import { useState, type ReactNode } from "react";

import { api, type Comparison, type MetricResult } from "../api/client";
import { EvidenceDrawer } from "../components/EvidenceDrawer";
import { MetricRow } from "../components/MetricRow";
import { PatternBars } from "../components/PatternBars";
import { PersonaMark } from "../components/PersonaMark";
import { PersonaCompare } from "../components/PersonaCompare";
import { SessionList } from "../components/SessionList";
import { ErrorNote, Loading } from "../components/Shell";
import { StrengthDots } from "../components/StrengthDots";
import { TradeStrip } from "../components/TradeStrip";
import { INDEX_TEXT, isComputed, rankedIndices, refsOf, sentence } from "../lib/explain";
import { formatValue } from "../lib/format";
import { Link, useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";

function Section({ id, title, lead, children }: { id: string; title: string; lead: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="border-t border-line pt-8">
      <div className="grid gap-6 lg:grid-cols-[16rem_1fr]">
        <header>
          <h2 id={id} className="text-lg font-medium">
            {title}
          </h2>
          <p className="mt-2 text-sm text-ink-dim">{lead}</p>
        </header>
        <div className="min-w-0">{children}</div>
      </div>
    </section>
  );
}

function closest(c: Comparison | null) {
  if (!c || c.label === "none") return null;
  return c.scores.find((s) => s.shown) ?? null;
}

export function ReportScreen({ id }: { id: string }) {
  useTitle("Profile");
  const state = useAsync(() => api.report(id), [id]);
  const compare = useAsync(() => api.compare(id), [id]);
  const isSim = state.status === "ready" && state.data.source.kind === "sim";
  const simFit = useAsync(() => (isSim ? api.compareSimulator() : Promise.resolve(null)), [isSim]);
  const [drawer, setDrawer] = useState<MetricResult | null>(null);
  const equity = useAsync(() => api.equity(id), [id]);
  const order = equity.status === "ready" ? equity.data.points.map((p) => p.trade_id) : [];

  if (state.status === "loading") return <Loading what="your profile" />;
  if (state.status === "error") return <ErrorNote error={state.error} />;
  const r = state.data;
  const all = [...r.indices, ...r.behavioral, ...r.systematic];
  const measured = all.filter(isComputed).length;
  const ranked = rankedIndices(r.indices);
  const behavior = r.behavioral.filter(isComputed);
  const edge = r.systematic.filter(isComputed);
  const missing = all.filter((m) => !isComputed(m));
  const top = ranked[0] ?? null;
  const expectancy = r.systematic.find((m) => m.id === "S03") ?? null;
  const confidence = r.systematic.find((m) => m.id === "S04") ?? null;
  const persona = closest(compare.status === "ready" ? compare.data : null);
  const personaValue = persona?.similarity?.status === "computed" ? persona.similarity.value : null;

  return (
    <div className="space-y-10">
      <header className="flex flex-wrap items-end justify-between gap-6">
        <div>
          <h1 className="font-display text-5xl leading-none sm:text-6xl">
            What your trades <em className="sweep text-lime">say</em>
          </h1>
          <p className="mt-2 text-ink-dim">
            {r.source.kind === "sim" ? "Simulator session" : "Uploaded history"} · <span className="num text-ink">{r.n_trades}</span> trades ·{" "}
            <span className="num text-ink">{measured}</span> of <span className="num">{all.length}</span> results measurable from this data
          </p>
        </div>
        <p className="num text-xs text-ink-dim">{r.rules_version}</p>
      </header>

      {r.warnings.length > 0 && (
        <ul className="space-y-1 text-sm text-amber" aria-label="Report notes">
          {r.warnings.map((w) => (
            <li key={w}>{sentence(w)}</li>
          ))}
        </ul>
      )}

      <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr]" role="list" aria-label="Summary">
        <div role="listitem">
          {top ? (
            <button
              type="button"
              onClick={() => setDrawer(top)}
              className="block h-full w-full rounded-xl border border-line p-6 text-left transition-colors hover:border-ink-dim sm:p-7"
              style={{ background: "radial-gradient(120% 80% at 15% 0%, color-mix(in srgb, var(--color-sell) 10%, transparent), transparent 60%), var(--color-surface-1)" }}
            >
              <span className="block text-sm text-ink-dim">Strongest pattern</span>
              <span className="mt-1 flex items-end justify-between gap-6">
                <span className="font-display text-4xl leading-none sm:text-5xl">{top.label.replace(" index", "")}</span>
                <span className="font-display text-6xl leading-none">{(top.measured.value ?? 0).toFixed(2)}</span>
              </span>
              <span className="mt-4 block max-w-[60ch] text-ink-dim">{INDEX_TEXT[top.id] ?? ""}</span>
              {order.length > 0 && (
                <span className="mt-5 block">
                  <TradeStrip order={order} lit={refsOf(top)} label="the trades behind this pattern" animate />
                </span>
              )}
              <span className="mt-3 flex items-center gap-3 text-sm text-ink-dim">
                Evidence <StrengthDots strength={top.measured.evidence_strength} />
                <span className="sr-only">. Show the evidence</span>
              </span>
            </button>
          ) : (
            <div className="h-full rounded-xl border border-line bg-surface-1 p-7 text-ink-dim">
              <span className="block text-sm">Strongest pattern</span>
              <span className="mt-2 block">No pattern index can be measured from this data.</span>
            </div>
          )}
        </div>
        <div role="listitem" className="grid content-start gap-6 rounded-xl border border-line bg-surface-1 p-6 sm:p-7">
          <div>
            <span className="block text-sm text-ink-dim">Edge (expectancy per trade)</span>
            {expectancy && isComputed(expectancy) ? (
              <button type="button" onClick={() => setDrawer(expectancy)} className="mt-1 block text-left">
                <span className="font-display block text-5xl leading-none">{formatValue(expectancy.measured.value as number, expectancy.measured.unit)}</span>
                <span className="mt-2 block text-sm text-ink-dim">
                  {confidence && isComputed(confidence)
                    ? `${formatValue(confidence.measured.value as number, confidence.measured.unit)} of resamples above zero`
                    : "Too few trades to tell an edge from luck"}
                </span>
                <span className="sr-only">. Show the evidence</span>
              </button>
            ) : (
              <span className="mt-2 block text-sm text-ink-dim">{sentence(expectancy?.measured.reason ?? "not measurable from this data")}</span>
            )}
          </div>
          <div className="border-t border-line pt-5">
            <span className="block text-sm text-ink-dim">Closest persona</span>
            {persona ? (
              <span className="mt-2 flex items-center gap-3">
                <PersonaMark persona={persona.persona} size={48} still />
                <span>
                  <span className="block font-display text-3xl leading-none">{persona.display}</span>
                  <span className="mt-1 block text-sm text-ink-dim">
                    A resemblance{personaValue != null ? <span className="num text-ink"> {personaValue.toFixed(2)}</span> : null}, not a label
                  </span>
                </span>
              </span>
            ) : (
              <span className="mt-2 block text-sm text-ink-dim">
                {compare.status === "ready" ? compare.data.summary : compare.status === "error" ? "Comparison unavailable." : "Comparing…"}
              </span>
            )}
          </div>
        </div>
      </div>

      <Section
        id="patterns"
        title="Patterns"
        lead="Each index runs from 0 (no sign of it in your data) to 1 (the strongest the rules can show). Select one to see the trades behind it."
      >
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
        <p className="mt-4 text-sm">
          <Link href="/ensemble" className="text-cyan underline">
            Watch the personas react to a real market moment
          </Link>
        </p>
      </Section>

      <Section id="behavior" title="Behavior" lead="The measurements the patterns are built from, with their 95% range and how much evidence stands behind each.">
        <ul className="divide-y divide-line rounded-lg border border-line">
          {behavior.map((m) => (
            <MetricRow key={m.id} r={m} onOpen={setDrawer} />
          ))}
        </ul>
      </Section>

      <Section id="edge" title="Edge and risk" lead="Whether your results show an edge, and what your risk looks like.">
        <ul className="divide-y divide-line rounded-lg border border-line">
          {edge.map((m) => (
            <MetricRow key={m.id} r={m} onOpen={setDrawer} />
          ))}
        </ul>
      </Section>

      <Section id="prop" title="Prop check" lead="Replays these trades against an evaluation account's rules. Practice simulation only.">
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-line bg-surface-1 p-5">
          <p className="max-w-xl text-sm text-ink-dim">
            See which rule would end the run, when, and what behavior came just before it, plus the chance of passing if the same trades came in a
            different order.
          </p>
          <Link href={`/s/${id}/prop`} className="rounded-[10px] bg-cyan px-4 py-2.5 text-sm font-medium text-black">
            Run a prop check
          </Link>
        </div>
      </Section>

      {missing.length > 0 && (
        <section aria-labelledby="missing" className="border-t border-line pt-8">
          <details className="group">
            <summary className="cursor-pointer list-none">
              <h2 id="missing" className="inline text-lg font-medium">
                Not measurable from this data
              </h2>
              <span className="num ml-3 text-sm text-ink-dim">{missing.length}</span>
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

      <Section id="history" title="Your other sessions" lead="Each one has its own profile.">
        <SessionList exclude={id} limit={5} />
        <p className="mt-3 text-sm">
          <Link href="/sessions" className="text-cyan underline">
            All sessions
          </Link>
        </p>
      </Section>

      <EvidenceDrawer sessionId={id} result={drawer} onClose={() => setDrawer(null)} />
    </div>
  );
}
