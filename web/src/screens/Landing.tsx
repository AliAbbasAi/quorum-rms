/**
 * Landing (B+, D-045, DESIGN.md §1). The headline names why prop challenges fail; the one moment is
 * the challenge replay that breaks the daily-loss floor. The two hero links are the two doors:
 * replay my challenge (upload) and practise in the simulator.
 */
import { useEffect } from "react";

import { Mark } from "../components/Mark";
import { PersonaGallery } from "../components/PersonaGallery";
import { PersonaMark } from "../components/PersonaMark";
import { Link, navigate } from "../lib/router";

const FACTS: [string, string][] = [
  ["Habit before it", "Size ×2.1"],
  ["Re-entry after the loss", "38 s"],
  ["Pass chance, other orders", "38%"],
];

/** The landing's one moment (DESIGN.md §1): a practice challenge replays until it breaks the daily-loss floor. */
function Replay() {
  return (
    <figure className="rounded-xl border border-line bg-surface-1 p-5 shadow-[0_30px_80px_-40px_rgba(0,0,0,0.9)] sm:p-6">
      <figcaption className="flex justify-between gap-4 text-sm text-ink-dim">
        <span>Practice evaluation · 5,000 account</span>
        <span className="num">illustration</span>
      </figcaption>
      <svg viewBox="0 0 520 290" className="mt-3 h-auto w-full" role="img" aria-label="An equity line rises, then falls through the daily loss floor at trade 41, three trades after a loss">
        <g stroke="var(--color-surface-3)">
          <path d="M0 50H520M0 120H520M0 190H520M0 260H520" />
        </g>
        <path d="M0 226H520" stroke="var(--color-amber)" strokeDasharray="5 5" />
        <text x="520" y="218" fill="var(--color-amber)" fontFamily="JetBrains Mono" fontSize="12" textAnchor="end">daily loss floor</text>
        <rect className="replay-win" x="320" y="70" width="100" height="200" fill="var(--color-lime)" />
        <path
          className="replay-draw"
          d="M0 140 L40 130 L80 142 L120 110 L160 118 L200 90 L240 102 L280 82 L320 94 L340 120 L360 156 L380 194 L400 238 L420 252"
          fill="none"
          stroke="var(--color-ink)"
          strokeWidth="2.2"
          pathLength={100}
        />
        <g className="replay-hit">
          <circle cx="400" cy="238" r="7" fill="var(--color-bg)" stroke="var(--color-lime)" strokeWidth="2.4" />
          <text x="390" y="278" fill="var(--color-lime)" fontFamily="JetBrains Mono" fontSize="12" textAnchor="end">breach · trade 41</text>
        </g>
      </svg>
      <dl className="mt-2 grid grid-cols-3 gap-3 border-t border-line pt-4">
        {FACTS.map(([k, v], i) => (
          <div key={k} className="replay-fact" style={{ animationDelay: `${i * 0.15}s` }}>
            <dt className="text-xs text-ink-dim">{k}</dt>
            <dd className="font-display text-2xl sm:text-3xl">{v}</dd>
          </div>
        ))}
      </dl>
    </figure>
  );
}

const STRIP = [
  "revenge_trader",
  "hopium_holder",
  "hyper_scalper",
  "momentum_chaser",
  "hesitant_perfectionist",
  "post_drawdown_cautious",
  "narrative_maxi",
  "stable_professional",
];

export function Landing() {
  useEffect(() => {
    document.title = "Quorum · why your challenge failed";
  }, []);

  return (
    <div className="min-h-screen bg-bg text-ink">
      <a
        href="#doors"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-surface-2 focus:px-3 focus:py-2"
      >
        Skip to the two choices
      </a>
      <header className="sticky top-0 z-20 border-b border-line bg-bg">
        <nav aria-label="Main" className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <Link href="/" className="flex items-center gap-2 text-lg font-semibold" aria-label="Quorum home">
            <Mark /> Quorum
          </Link>
          <span className="flex items-center gap-1 text-sm">
            <a href="#how" className="hidden rounded-md px-3 py-2 text-ink-dim hover:text-ink sm:inline">Method</a>
            <a href="#cast" className="hidden rounded-md px-3 py-2 text-ink-dim hover:text-ink sm:inline">Personas</a>
            <Link href="/sessions" className="ml-2 rounded-md border border-line px-4 py-2 hover:border-ink-dim">Your sessions</Link>
          </span>
        </nav>
        <p className="num hidden border-t border-line px-6 py-2 text-xs text-ink-dim md:block">
          <span className="mx-auto flex max-w-7xl gap-8">
            <span>PRACTICE MODELS <span className="text-ink">FTMO · Breakout · FundingPips rules</span></span>
            <span>DATA <span className="text-ink">Binance USD-M, public</span></span>
            <span>YOUR FILE <span className="text-ink">stays on this computer</span></span>
          </span>
        </p>
      </header>

      <section aria-labelledby="hero" className="relative overflow-hidden">
        <div className="pointer-events-none absolute -right-40 top-10 h-[640px] w-[860px] bg-[radial-gradient(closest-side,rgba(183,255,57,0.07),rgba(108,195,180,0.04)_45%,transparent_75%)]" aria-hidden="true" />
        <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-6 pb-16 pt-14 lg:grid-cols-[1.05fr_1fr] lg:pt-20">
          <div>
            <h1 id="hero" className="font-display text-6xl leading-[0.95] sm:text-7xl lg:text-[5.5rem]">
              Your challenge didn&apos;t fail on <em className="sweep text-lime">edge</em>.
            </h1>
            <p className="mt-6 max-w-[44ch] text-lg text-ink-dim">
              It failed three trades after a loss. Quorum replays your history against prop-firm rules, shows the moment
              it broke and the habit behind it, then trains you until it doesn&apos;t.
            </p>
            <div id="doors" className="mt-8 flex flex-wrap gap-3">
              <Link href="/upload" className="rounded-lg bg-lime px-5 py-3.5 font-medium text-bg transition-transform hover:-translate-y-0.5">
                Replay my challenge
              </Link>
              <Link href="/sim" className="rounded-lg border border-line px-5 py-3.5 font-medium hover:border-ink-dim">
                Practise in the simulator
              </Link>
            </div>
            <p className="num mt-6 text-xs text-ink-dim">Drop a CSV or Excel export · every number links to its trades</p>
          </div>
          <Replay />
        </div>
        <div className="relative mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-6 border-t border-line px-6 py-6">
          <span className="flex flex-wrap gap-3" aria-hidden="true">
            {STRIP.map((k) => (
              <PersonaMark key={k} persona={k} size={40} />
            ))}
          </span>
          <a href="#cast" className="text-sm text-ink-dim hover:text-ink">
            Eight behavioural patterns, each grounded in the literature. Find out which one you trade like →
          </a>
        </div>
      </section>

      <section aria-labelledby="how" className="mx-auto max-w-6xl scroll-mt-32 px-6 py-24">
        <h2 id="how" className="scroll-mt-32 font-display text-5xl">How it works</h2>
        <ol className="mt-12 grid gap-10 md:grid-cols-3">
          {[
            ["Replay your challenge", "Drop an export from your exchange. Quorum replays it against FTMO, Breakout or FundingPips style rules."],
            ["See the habit that broke it", "Re-entering after a loss, sizing up in a losing streak, moving stops: each pattern links to the trades behind it."],
            ["Practise until it holds", "Trade a replay of real BTC and ETH prices. Discipline earns XP; wins and trade count never do."],
          ].map(([title, text], i) => (
            <li key={title} className="border-t border-line pt-6">
              <span className="num text-sm text-cyan">0{i + 1}</span>
              <h3 className="mt-3 text-xl font-medium">{title}</h3>
              <p className="mt-2 text-ink-dim">{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="cast" className="mx-auto max-w-6xl scroll-mt-32 px-6 pb-28">
        <h2 id="cast" className="scroll-mt-32 font-display text-5xl">The cast</h2>
        <p className="mt-3 max-w-2xl text-ink-dim">
          Eight hypothesized trading patterns, not types of people. Seven are habits; one is the disciplined benchmark.
        </p>
        <div className="mt-10">
          <PersonaGallery />
        </div>
        <p className="mt-8">
          <button type="button" onClick={() => navigate("/ensemble")} className="rounded-lg border border-line px-5 py-3 text-sm hover:border-ink-dim">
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
