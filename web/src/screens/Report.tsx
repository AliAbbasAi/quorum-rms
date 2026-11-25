/** Screen 4: Report (DESIGN §5). Every result as a Measured card, filter by lens, evidence drawer. */
import { useState } from "react";

import { api, type MetricResult } from "../api/client";
import { EvidenceDrawer } from "../components/EvidenceDrawer";
import { Measured } from "../components/Measured";
import { ErrorNote, Loading } from "../components/Shell";
import { INDEX_TEXT, LENS_LABEL } from "../lib/explain";
import { useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";

type Lens = "all" | MetricResult["lens"];
const LENSES: Lens[] = ["all", "index", "behavioral", "systematic"];

export function ReportScreen({ id }: { id: string }) {
  useTitle("Report");
  const state = useAsync(() => api.report(id), [id]);
  const [lens, setLens] = useState<Lens>("all");
  const [onlyMeasured, setOnlyMeasured] = useState(false);
  const [drawer, setDrawer] = useState<MetricResult | null>(null);

  if (state.status === "loading") return <Loading what="the report" />;
  if (state.status === "error") return <ErrorNote error={state.error} />;
  const r = state.data;
  const all = [...r.indices, ...r.behavioral, ...r.systematic];
  const shown = all
    .filter((m) => lens === "all" || m.lens === lens)
    .filter((m) => !onlyMeasured || m.measured.status === "computed");
  const computed = all.filter((m) => m.measured.status === "computed").length;

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-medium">Full report</h1>
          <p className="mt-2 text-ink-dim">
            <span className="num">{r.n_trades}</span> trades · <span className="num">{computed}</span> of{" "}
            <span className="num">{all.length}</span> results measurable from this data · rules {r.rules_version}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filter by lens">
          {LENSES.map((l) => (
            <button
              key={l}
              type="button"
              aria-pressed={lens === l}
              onClick={() => setLens(l)}
              className={`min-h-11 rounded-md px-3 text-sm ${lens === l ? "bg-surface-2 text-ink" : "text-ink-dim hover:text-ink"}`}
            >
              {l === "all" ? "All" : LENS_LABEL[l]}
            </button>
          ))}
          <label className="ml-2 flex min-h-11 items-center gap-2 text-sm text-ink-dim">
            <input type="checkbox" checked={onlyMeasured} onChange={(e) => setOnlyMeasured(e.target.checked)} className="h-4 w-4 accent-cyan" />
            Only measured
          </label>
        </div>
      </div>

      {r.warnings.length > 0 && (
        <ul className="mt-6 space-y-2" aria-label="Report notes">
          {r.warnings.map((w) => (
            <li key={w} className="rounded-md border border-line border-l-4 border-l-amber bg-surface-1 px-4 py-2 text-sm">{w}</li>
          ))}
        </ul>
      )}

      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((m) => (
          <Measured key={m.id} label={`${m.label}`} m={m.measured} hint={INDEX_TEXT[m.id]} onEvidence={() => setDrawer(m)} />
        ))}
      </div>
      <EvidenceDrawer sessionId={id} result={drawer} onClose={() => setDrawer(null)} />
    </div>
  );
}
