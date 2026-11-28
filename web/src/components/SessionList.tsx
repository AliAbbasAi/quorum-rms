/** Stored sessions, newest first (PD-5 history). Identity and counts only, no metrics. */
import { api } from "../api/client";
import { Link, useTitle } from "../lib/router";
import { useAsync } from "../lib/useAsync";
import { ErrorNote, Loading } from "./Shell";

const DATE = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function SessionList({ exclude, limit }: { exclude?: string; limit?: number }) {
  const list = useAsync(() => api.sessions(), []);
  if (list.status === "loading") return <Loading what="your sessions" />;
  if (list.status === "error") return <ErrorNote error={list.error} />;
  const rows = list.data.filter((s) => s.session_id !== exclude).slice(0, limit);
  if (rows.length === 0) {
    return <p className="text-sm text-ink-dim">{exclude ? "No other sessions yet." : "No sessions yet. Drop a trade file or finish a simulator session."}</p>;
  }
  return (
    <ul className="divide-y divide-line rounded-xl border border-line">
      {rows.map((s) => (
        <li key={s.session_id}>
          <Link
            href={`/s/${s.session_id}/report`}
            className="grid grid-cols-[1fr_auto] items-baseline gap-x-6 gap-y-1 px-4 py-3 transition-colors hover:bg-surface-1 sm:grid-cols-[1fr_8rem_12rem]"
          >
            <span className="min-w-0">
              <span className="block truncate text-sm text-ink">{s.title}</span>
              <span className="block text-xs text-ink-dim">
                {s.kind === "simulator" ? "Simulator" : "Uploaded history"}
                {s.data_origin === "synthetic" ? <span className="text-amber"> · synthetic data</span> : null}
              </span>
            </span>
            <span className="num justify-self-end text-sm text-ink-dim">
              {s.n_trades} trade{s.n_trades === 1 ? "" : "s"}
            </span>
            <span className="num hidden justify-self-end text-xs text-ink-dim sm:block">{DATE.format(new Date(s.created_at))}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function SessionsScreen() {
  useTitle("History");
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-4xl font-black">Your sessions</h1>
        <p className="mt-2 text-ink-dim">Every history you uploaded and every simulator session you finished, newest first.</p>
      </div>
      <SessionList />
    </div>
  );
}
