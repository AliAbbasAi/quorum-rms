import type { Measured } from "../api/client";

export const PROVENANCE_LABEL: Record<Measured["provenance"], string> = {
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
    <span className="text-xs text-ink-dim">
      {PROVENANCE_LABEL[m.provenance]}
      {kind ? ` · ${kind}` : ""}
      {m.data_origin === "synthetic" && <span className="text-amber"> · Synthetic data</span>}
    </span>
  );
}
