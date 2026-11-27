/**
 * Landing (PD-1, DESIGN.md §2.1). The brain bursts on scroll and gathers into two doors: drop your
 * trades, or trade the simulator. Native scroll drives a CSS variable `--p` (0 brain -> 1 doors);
 * nothing re-renders while you scroll. Under reduced motion the brain is a still frame and the
 * doors sit below it.
 */
import { useReducedMotion } from "motion/react";
import { useEffect, useRef } from "react";

import { ParticleStage } from "../landing/ParticleStage";
import { Link, navigate } from "../lib/router";

const PERSONAS: [string, string, string][] = [
  ["Revenge Trader", "Re-enters fast, bigger and the same way after a loss", "#f6465d"],
  ["Hopium Holder", "Holds and averages down losers, cuts winners early", "#f5a524"],
  ["Hyper Scalper", "Trades constantly; the fees eat the edge", "#2ebd85"],
  ["Momentum Chaser", "Jumps in after the big move has already happened", "#0e8ea3"],
  ["Hesitant Perfectionist", "Waits for the perfect setup and still skips it", "#9a9ca3"],
  ["Post-Drawdown Cautious", "Shrinks and exits early after a losing run", "#f4f4f1"],
  ["Narrative Maxi", "Holds against the price because the story says so", "#f5a524"],
  ["Stable Professional", "The benchmark: fixed risk, stops always, selective", "#22d3ee"],
];

function Mark({ size = 22 }: { size?: number }) {
  // the wordmark's sign: a small cluster of particles
  const dots: [number, number, number][] = [
    [16, 9, 2.4], [10, 13, 1.8], [22, 13, 2], [13, 19, 2.2], [19, 19, 1.8], [16, 24, 1.6], [8, 19, 1.2], [24, 20, 1.3],
  ];
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      {dots.map(([x, y, r], i) => (
        <circle key={i} cx={x} cy={y} r={r} fill="var(--color-cyan)" opacity={0.55 + (i % 3) * 0.15} />
      ))}
    </svg>
  );
}

function Swarm({ color, seed }: { color: string; seed: number }) {
  // a persona's placeholder character: a little swarm in its colour (characters come in PD-5)
  const dots = Array.from({ length: 14 }, (_, i) => {
    const a = (i * 2.399 + seed) % (2 * Math.PI);
    const r = 4 + ((i * 7 + seed * 3) % 9);
    return [20 + Math.cos(a) * r, 20 + Math.sin(a) * r * 0.85, 1.2 + ((i + seed) % 3) * 0.5] as const;
  });
  return (
    <svg width="40" height="40" viewBox="0 0 40 40" aria-hidden="true">
      {dots.map(([x, y, r], i) => (
        <circle key={i} cx={x} cy={y} r={r} fill={color} opacity={0.5 + (i % 4) * 0.12} />
      ))}
    </svg>
  );
}

function DoorIcon({ kind }: { kind: "file" | "chart" }) {
  return kind === "file" ? (
    <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
      <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
      <path d="M14 3v5h5M12 18v-6M9 14l3-3 3 3" />
    </svg>
  ) : (
    <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
      <path d="M7 4v3M7 15v5M17 3v4M17 13v8" />
      <rect x="5" y="7" width="4" height="8" rx="1" />
      <rect x="15" y="7" width="4" height="6" rx="1" />
    </svg>
  );
}

function Door({
  href, icon, title, line, meta, innerRef, onFocus,
}: {
  href: string; icon: "file" | "chart"; title: string; line: string; meta: string;
  innerRef: (el: HTMLAnchorElement | null) => void; onFocus: () => void;
}) {
  return (
    <Link
      href={href}
      ref={innerRef}
      onFocus={onFocus}
      className="group relative flex min-h-56 flex-col justify-between rounded-3xl border border-line bg-surface-1/85 p-7 shadow-[0_6px_0_0_var(--color-surface-3)] transition-transform duration-150 hover:-translate-y-1 active:translate-y-1.5 active:shadow-none"
    >
      <span className="text-cyan">
        <DoorIcon kind={icon} />
      </span>
      <span>
        <span className="block font-display text-3xl font-black tracking-tight">{title}</span>
        <span className="mt-2 block text-ink-dim">{line}</span>
        <span className="mt-4 flex items-center justify-between text-sm text-ink-dim">
          <span>{meta}</span>
          <span className="text-cyan transition-transform group-hover:translate-x-1" aria-hidden="true">→</span>
        </span>
      </span>
    </Link>
  );
}

export function Landing() {
  const reduced = Boolean(useReducedMotion());
  const section = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const progress = useRef(0);
  const doorsBox = useRef<HTMLDivElement>(null);
  const header = useRef<HTMLElement>(null);
  const doorEls = useRef<(HTMLElement | null)[]>([null, null]);

  useEffect(() => {
    document.title = "Quorum · your trades have habits";
  }, []);

  useEffect(() => {
    const solid = () => {
      // the header is see-through over the brain, solid once the page scrolls past it
      const s = section.current;
      header.current?.toggleAttribute("data-solid", Boolean(s && s.getBoundingClientRect().bottom < 80));
    };
    if (reduced) {
      stage.current?.style.setProperty("--p", "1");
      solid();
      window.addEventListener("scroll", solid, { passive: true });
      return () => window.removeEventListener("scroll", solid);
    }
    const update = () => {
      const s = section.current;
      if (!s) return;
      solid();
      const r = s.getBoundingClientRect();
      const total = Math.max(1, r.height - window.innerHeight);
      const p = Math.min(1, Math.max(0, -r.top / total));
      progress.current = p;
      stage.current?.style.setProperty("--p", p.toFixed(4));
      // the doors take clicks once they have gathered (keyboard focus works throughout)
      if (doorsBox.current) doorsBox.current.style.pointerEvents = p > 0.8 ? "auto" : "none";
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    return () => {
      window.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, [reduced]);

  // keyboard users land on a door before it has gathered: take them to the doors
  const openDoors = () => {
    const s = section.current;
    if (reduced || !s || progress.current > 0.8) return;
    window.scrollTo({ top: s.offsetTop + s.offsetHeight - window.innerHeight, behavior: "instant" });
  };

  return (
    <div className="min-h-screen bg-bg text-ink">
      <a
        href="#doors"
        onClick={openDoors}
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-surface-2 focus:px-3 focus:py-2"
      >
        Skip to the two choices
      </a>
      <header
        ref={header}
        className="fixed inset-x-0 top-0 z-20 border-b border-transparent transition-colors data-[solid]:border-line data-[solid]:bg-bg"
      >
        <nav aria-label="Main" className="mx-auto flex max-w-7xl items-center justify-between px-6 py-5">
          <Link href="/" className="flex items-center gap-2 font-display text-xl font-black" aria-label="Quorum home">
            <Mark /> Quorum
          </Link>
          <span className="flex items-center gap-1 text-sm">
            <Link href="/ensemble" className="hidden rounded-md px-3 py-2 text-ink-dim hover:text-ink sm:inline">Personas</Link>
            <Link href="/sim" className="hidden rounded-md px-3 py-2 text-ink-dim hover:text-ink sm:inline">Simulator</Link>
            <Link href="/upload" className="ml-2 rounded-full border border-line px-4 py-2 hover:border-cyan">Upload trades</Link>
          </span>
        </nav>
      </header>

      <section ref={section} aria-label="Quorum" className={reduced ? "" : "h-[300vh]"}>
        <div
          ref={stage}
          className={`${reduced ? "relative min-h-screen pb-16" : "sticky top-0 h-screen overflow-hidden"} [--p:0]`}
        >
          <div className={reduced ? "relative h-[70vh]" : "absolute inset-0"}>
            <ParticleStage progress={progress} doors={doorEls} reduced={reduced} />
          </div>
          <div
            className="pointer-events-none absolute inset-0 mx-auto flex max-w-7xl flex-col justify-end px-6 pb-20 md:justify-center md:pb-0"
            style={{ opacity: reduced ? 1 : "clamp(0, calc(1 - var(--p) * 5), 1)" }}
          >
            <div className="max-w-xl">
              <h1 className="font-display text-5xl font-black leading-[1.02] tracking-tight sm:text-7xl">
                Your trades have habits.
                <span className="block text-cyan">Meet them.</span>
              </h1>
              <p className="mt-6 max-w-md text-lg text-ink-dim">
                Quorum reads your trade history, or watches you trade a simulator on real prices, and shows the
                patterns that cost you money, with the trades behind each one.
              </p>
              {!reduced && (
                <p className="mt-10 flex items-center gap-2 text-sm text-ink-dim">
                  <span className="inline-block animate-bounce" aria-hidden="true">↓</span> Scroll to choose
                </p>
              )}
            </div>
          </div>
          <div
            id="doors"
            ref={doorsBox}
            className={`${reduced ? "relative" : "absolute inset-0"} mx-auto flex max-w-5xl flex-col justify-center px-6`}
            style={
              reduced
                ? undefined
                : {
                    opacity: "clamp(0, calc((var(--p) - 0.8) * 6), 1)",
                    transform: "translateY(calc((1 - clamp(0, calc((var(--p) - 0.8) * 6), 1)) * 24px))",
                  }
            }
          >
            <h2 className="mb-10 text-center font-display text-4xl font-black tracking-tight sm:text-5xl">
              Pick a door.
            </h2>
            <div className="flex flex-col items-stretch gap-6 sm:flex-row">
            <div className="flex-1">
              <Door
                href="/upload"
                icon="file"
                title="Drop your trades"
                line="A CSV or Excel export from your exchange or journal."
                meta="Stays on your computer"
                innerRef={(el) => (doorEls.current[0] = el)}
                onFocus={openDoors}
              />
            </div>
            <div className="flex-1">
              <Door
                href="/sim"
                icon="chart"
                title="Trade the simulator"
                line="Real Binance prices, replayed. Practice money, real habits."
                meta="BTC and ETH, 1m to 1D"
                innerRef={(el) => (doorEls.current[1] = el)}
                onFocus={openDoors}
              />
            </div>
            </div>
          </div>
        </div>
      </section>

      <section aria-labelledby="how" className="mx-auto max-w-6xl px-6 py-28">
        <h2 id="how" className="font-display text-4xl font-black tracking-tight">How it works</h2>
        <ol className="mt-12 grid gap-10 md:grid-cols-3">
          {[
            ["Bring your trades or practice", "Drop an export from your exchange, or trade a replay of real BTC and ETH prices."],
            ["See the habits, with proof", "Re-entering after a loss, moving stops, chasing moves: each pattern links to the trades behind it."],
            ["Meet the personas", "Eight trading characters react to the same market. See which ones your decisions resemble."],
          ].map(([title, text], i) => (
            <li key={title} className="border-t border-line pt-6">
              <span className="num text-sm text-cyan">0{i + 1}</span>
              <h3 className="mt-3 text-xl font-medium">{title}</h3>
              <p className="mt-2 text-ink-dim">{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="cast" className="mx-auto max-w-6xl px-6 pb-28">
        <h2 id="cast" className="font-display text-4xl font-black tracking-tight">The cast</h2>
        <p className="mt-3 max-w-2xl text-ink-dim">
          Eight hypothesized trading patterns, not types of people. Seven are habits; one is the disciplined benchmark.
        </p>
        <ul className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {PERSONAS.map(([name, line, color], i) => (
            <li key={name} className="rounded-2xl border border-line bg-surface-1 p-5">
              <Swarm color={color} seed={i + 1} />
              <p className="mt-3 font-medium">{name}</p>
              <p className="mt-1 text-sm text-ink-dim">{line}</p>
            </li>
          ))}
        </ul>
        <p className="mt-8">
          <button type="button" onClick={() => navigate("/ensemble")} className="rounded-full border border-line px-5 py-3 text-sm hover:border-cyan">
            Watch them react to the FTX collapse →
          </button>
        </p>
      </section>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-8 text-sm text-ink-dim">
          <span className="flex items-center gap-2">
            <Mark size={18} /> Quorum, a FAST-NUCES final-year project
          </span>
          <span>Patterns in your data, not a diagnosis. Not financial advice. Your files stay on this computer.</span>
        </div>
      </footer>
    </div>
  );
}
