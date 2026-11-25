import type { Measured } from "../api/client";

const PROVENANCE: Record<Measured["provenance"], string> = {
  literature: "Literature",
  engineering_rule: "Rule-based",
  synthetic_dev: "Synthetic dev",
  empirical_model: "Empirical model",
  observed_finding: "Observed",
};

const KIND: Partial<Record<Measured["kind"], string>> = { model_prediction: "Model estimate", index: "Index" };

/** Where a number comes from (provenance), its kind, and a loud flag for synthetic data. */
export function ProvenanceBadge({ m }: { m: Pick<Measured, "provenance" | "kind" | "data_origin"> }) {
  const kind = KIND[m.kind];
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5 text-xs text-ink-dim">
      <span className="rounded-sm border border-line px-1.5 py-0.5">{PROVENANCE[m.provenance]}</span>
      {kind && <span className="rounded-sm border border-line px-1.5 py-0.5">{kind}</span>}
      {m.data_origin === "synthetic" && (
        <span className="rounded-sm border border-amber px-1.5 py-0.5 text-amber">Synthetic data</span>
      )}
    </span>
  );
}
