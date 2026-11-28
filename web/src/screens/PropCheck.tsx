/** Screen 5: Prop check (DESIGN §5). */
import { useState } from "react";

import { api, type PropResult } from "../api/client";
import { PropResultView } from "../components/PropResultView";
import { PropRunner } from "../components/PropRunner";
import { ErrorNote, Loading } from "../components/Shell";
import { useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";

export function PropScreen({ id }: { id: string }) {
  useTitle("Prop check");
  const session = useAsync(() => Promise.all([api.session(id), api.equity(id)]), [id]);
  const [result, setResult] = useState<PropResult | null>(null);
  if (session.status === "loading") return <Loading what="your session" />;
  if (session.status === "error") return <ErrorNote error={session.error} />;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="font-display text-4xl font-black">Would this history pass?</h1>
        <p className="mt-2 max-w-3xl text-ink-dim">
          Replays your trades, in order, against an evaluation account&apos;s rules and shows which rule ends the run
          and what behavior came before it. Practice simulation only: no account here is funded.
        </p>
      </div>
      <PropRunner sessionId={id} defaultSize={session.data[0].starting_balance ?? null} onResult={setResult} />
      {result && <PropResultView r={result} order={session.data[1].points.map((p) => p.trade_id)} />}
    </div>
  );
}
