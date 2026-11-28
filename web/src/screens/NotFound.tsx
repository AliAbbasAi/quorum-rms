/** A dead end that explains itself (PD-6): Quo, one sentence, and the way back. */
import { useReducedMotion } from "motion/react";

import { Quo } from "../components/Quo";
import { Link, useTitle } from "../lib/router";

export function NotFound() {
  useTitle("Page not found");
  const reduce = Boolean(useReducedMotion());
  return (
    <div className="grid justify-items-start gap-4 py-10 sm:grid-cols-[auto_1fr] sm:items-center sm:gap-8">
      <Quo size={120} reduced={reduce} label="Quo, the Quorum mascot" />
      <div>
        <h1 className="font-display text-4xl font-black">Page not found</h1>
        <p className="mt-2 text-ink-dim">That address does not exist here.</p>
        <p className="mt-4 flex flex-wrap gap-4 text-sm">
          <Link href="/" className="text-cyan underline">
            Back to the start
          </Link>
          <Link href="/sessions" className="text-cyan underline">
            Your sessions
          </Link>
        </p>
      </div>
    </div>
  );
}
