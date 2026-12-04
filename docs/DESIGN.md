# Design system & interaction model — PD (design phase)

> **2026-12-04: a redesign direction (B+) is approved (D-045)** and replaces this system when its build phase starts; until then this document describes what ships.

> **Status: approved 2026-11-27 (defaults for §9: progress off in study mode, mascot "Quo", hero copy as below). PD-1 to PD-6 built; signed off by Ali 2026-11-28 (`docs/design/SIGNOFF.md`).** Replaces the prototype-era design (D-027; the old version is
> in git history). The engine (ingestion, metrics, prop check, simulator, personas) is unchanged; PD redesigns the
> experience around it. Nothing here changes a number, a rule or a measurement.

## 0. Two layers

| Layer | What it is | Status |
|---|---|---|
| **Experience** | Landing, the two doors, the simulator terminal, the reveal, progress and celebrations | PD (this document) |
| **Engine** | CSV import, behavior and edge metrics, prop check, simulator, persona ensemble | Built (P1–P6), untouched |

## 1. Direction

- **Product.** Shows traders the habits that cost them money — from their own trade history or from a practice simulator.
- **Character.** Playful, fast, honest. A game that tells the truth.
- **World.** A night trading desk inside an arcade: matte-black terminal surfaces, candles glowing on the chart, small bursts of light when you do something right.
- **Moments** (where colour and craft go; everything else stays quiet):
  1. the **particle brain** on the landing page;
  2. the **"level up / pattern caught" celebrations** with the mascot;
  3. the **chart** in the terminal.
- **Signature.** **Particles.** The brain is made of them, the mascot is made of them, celebrations burst into them, and the loader is a small swarm of them. One idea, used everywhere.

What stays from before: reward discipline never activity; honest "not enough data yet" states; every number is a
`Measured` with its evidence one tap away; "pattern", never "diagnosis".

## 2. Flow (information architecture)

```
quorum.io /
  Landing: particle brain ── scroll ──> particles burst ──> two doors
     ├── Door A  "Drop your trades"   -> drop zone -> (mapping only if needed) -> brain "scans" -> Reveal -> Profile
     └── Door B  "Trade the simulator" -> pick account & market -> Terminal -> session ends -> Reveal -> Profile
  Profile: your patterns (levels), edge & risk, prop check, you vs personas, history of sessions
  Ensemble: 8 persona characters react to a historical moment
```

### 2.1 Landing (`/`)
- **Hero (full viewport):** a brain of ~5,000 particles, slowly rotating in 3D, breathing; it leans toward the
  cursor. Headline on the empty side: **"Your trades have habits. Meet them."** (copy to refine with Ali).
- **Scroll:** as you scroll, the brain's particles drift apart and **burst across the screen**, then pull together into
  **two doors** — two large tactile cards: **Drop your trades** (CSV / Excel, stays on your computer) and **Trade the
  simulator** (real Binance prices, practice money). Scrolling back reverses it: the doors dissolve into the brain.
- **Below the doors:** how it works in 3 steps; the 8 personas as characters with one line each; a short honesty
  note ("Patterns in your data, not a diagnosis. Not financial advice.").
- No logo walls, no fake testimonials, no "trusted by" counts.

### 2.2 The terminal (Door B) — Binance-style layout
```
┌ BTCUSDT ▾  68,531.2  +2.41%   24h H/L  Vol   |  Account 10,000  Daily limit ███░  Max loss █░░  ┐
├──────────────────────────────────────────────────────────────┬────────────────────────────────┤
│  Chart (timeframes, indicators, drawings, replay speed)       │  Order panel                   │
│                                                              │  Buy / Sell · Market/Limit/Stop│
│                                                              │  Size · Leverage · TP / SL     │
│                                                              │  Order review → Confirm        │
├──────────────────────────────────────────────────────────────┴────────────────────────────────┤
│  Positions | Open orders | Order history | Fills | Ledger | Events        [ persona strip ▸ ]  │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```
Dense, quiet, numbers in mono; colour only for buy/sell, P&L and limits. The progress layer (§3) lives in a slim
strip and in moments, never on top of the chart while a position is open.

### 2.3 The reveal (after a CSV or a session)
The brain "scans" (particles stream across the trades), then patterns arrive **one at a time like levels**: a card
flips, the bar fills, the mascot reacts, and the evidence is one tap away. Ends on the **profile**.

## 3. Progress layer (the Duolingo part) — integrity rules

Fun comes from **visible progress, small wins and celebration** — but only for **discipline**, never for profit,
activity or risk (a design that rewards trading more would build the very leaks Quorum measures).

| Earns XP / streaks / badges | Never earns anything |
|---|---|
| Kept a stop until it was hit or the plan exited | Winning trades, P&L, return |
| Stood aside when there was no setup | Number of trades, leverage, size |
| No re-entry right after a loss | Logging in, time spent |
| Finished a session inside the prop limits | Breaking a rule and getting lucky |
| Respected a practice risk limit | |

- **Levels:** Discipline level 1→N from XP. Level-up = full-screen moment: particles burst, the mascot jumps, "Level 3 —
  12 stops respected in a row". Under 2 s, skippable, quiet under reduced motion.
- **Streaks:** "5 sessions without a post-loss re-entry". Broken streaks are stated calmly, never shamed.
- **Losses and breaches** get a calm explanation and the evidence, no sad sounds or red flashes.
- XP is computed **deterministically** from decision events the engine already records; no LLM, no hidden scoring.
- Open question (§9 A): the face-validity study may need the progress layer **off**, so the excitement does not bias
  participants' ratings. A setting `progress: on|off`, off by default in study mode.

## 4. Mascot

An original character made of the same particles (working name **"Quo"**): a small glowing creature that can
assemble, jump, wobble, and burst. It reacts to progress moments and explains empty states. **No likeness to any
existing mascot** (not a bird, not green-owl-shaped); designed from scratch. The 8 personas become characters in the
same family. PD-5 first drew them as particle avatars (amber habits, cyan benchmark); D-043 replaced those with the
expressive characters below. All eight are on `/dev/components` with a strength slider and their reactions.

**Expressive characters (D-043, built; approved by Ali 2026-11-28).** The particle avatars are replaced by eight small
mascots drawn as layered SVG with soft 3D shading and animated with Motion (`components/characters/`, shared pieces in
`kit.tsx`: shaded fills, glow, ground shadow, eyes that track the pointer, blink and do the persona's own gaze). Each
has its own colour, a signature pose and a signature motion that is the habit:

| Persona | Character | Idle | Selected |
|---|---|---|---|
| Revenge Trader | red, flame hair, fists | leans in, impatient hops, darting eyes | crouch, jump, fist pump, shout |
| Hopium Holder | lavender marshmallow sprite on a cloud, halo (not a bird or owl) | slow float, eyes up, sparkles | drifts up, happy closed eyes, halo turns |
| Hyper Scalper | yellow sprinter, spikes, see-through shades | quick bounces, legs pumping, flicking eyes | zips forward and back |
| Momentum Chaser | green, horns, snout, rising arrow ahead | leans toward the arrow, eager bob | leaps after it |
| Hesitant Perfectionist | white cat, round glasses, tablet, "?" | head tilt, glance aside, long pauses | step forward, stop, step back, nod |
| Post-Drawdown Cautious | hooded cloak, small ears, shield | small breaths, guarded lid, steps back | raises the shield, shrinks, peeks |
| Narrative Maxi | kid with messy hair, glasses, book, lightbulb | talks, wags a finger, bulb flickers | jumps as the bulb lights up |
| Stable Professional | white robot, visor, cyan ring | floats, breathes, eyes closed, slow ring | opens its eyes, nods twice |

Hover: the head and eyes turn to the pointer. Expression strength follows the persona's own first measured index in the
report (`characterStrength`, lib/personas.ts), neutral when not measured; shown as pattern strength, never an emotion.
Where they appear: landing gallery (selectable, detail panel), profile (closest persona, you vs personas), ensemble
tiles. Sizes: gallery 104 px (120 selected), detail 180 px, profile 64 px, lists 32-44 px. Idle loops pause off screen;
reduced motion gives still poses.

Built (PD-4, `components/Quo.tsx`): a rounded droplet of ~300 particles (520 when large) with a traced outline and a
brighter core, two ink eyes that blink, and a small spark orbiting its head. Moods: **idle** (breathes and bobs),
**jump** (crouch, leap, land), **burst** (flies apart and gathers again). Cyan by default, lime in level-up moments. One
still frame under reduced motion. All three moods are on `/dev/components`.

## 5. Visual tokens

| Token | Value | Use |
|---|---|---|
| `bg` | `#07080A` | App background (near-black, not pure) |
| `surface-1` / `surface-2` / `surface-3` | `#101114` / `#16181C` / `#1E2126` | Panels / raised / hover |
| `line` | `#262930` | Hairlines |
| `ink` / `ink-dim` / `ink-faint` | `#F4F4F1` / `#9A9CA3` / `#62656D` | Text roles |
| `cyan` | `#22D3EE` | Primary action, discipline, the brain's core glow |
| `lime` | `#A3E635` | Level-up and streak moments only |
| `amber` | `#F5A524` | Leaks, warnings |
| `buy` / `sell` | `#2EBD85` / `#F6465D` | Order side and P&L only (terminal convention) |
| Fonts | **Nunito 800/900** display (rounded, playful) · **DM Sans** UI · **DM Mono** every number | self-hosted |
| Radius | controls 10 · cards 16 · doors 24 · pills for chips only | |
| Spacing | 4-px grid: 4, 8, 12, 16, 24, 32, 48, 64, 96 | |

No purple-to-blue gradients, no glassmorphism, no glow on chrome, no emoji as icons (Lucide line icons, one size and
stroke). Colour and glow live in the three moments only.

## 6. Motion and tech

- **Particles:** one shared Canvas 2D engine, procedural 3D point cloud projected to 2D (no three.js, no new
  dependency); ~5k points, device-pixel-ratio capped at 2, pauses when off-screen or the tab is hidden, frame budget
  ≤ 8 ms on a mid laptop; mobile drops to ~1.5k points.
- **Scroll:** native scroll position drives the brain → burst → doors morph (no scroll-jacking; the page scrolls
  normally, the canvas follows).
- **UI motion:** Motion (already installed). Springs: snappy for presses, gentle for reveals; exits faster than
  entries. Tactile buttons keep their pressable bottom edge.
- **Reduced motion:** a static brain image, the doors shown directly, celebrations become a short fade + text.
- **New dependencies:** only the three font families, self-hosted via `@fontsource/*` (no Google request at
  runtime, so nothing about the user leaves the machine).
- **Performance budget:** landing LCP < 2.5 s, CLS < 0.1, landing JS < 150 KB gzip; the terminal chunk loads after.

## 7. Accessibility (unchanged bar)

WCAG 2.1 AA, axe clean on every screen; keyboard paths for both doors, the order panel and every celebration (skip);
text alternatives for the brain and the mascot; colour never the only signal; minimum 44 px targets.

## 8. Build order (each step: screenshots for Ali before the next)

| Step | Delivers |
|---|---|
| **PD-1** ☑ | Landing: particle brain, scroll burst, two doors, how-it-works, honesty note (landing JS 76 KB gzip; other screens load on demand) |
| **PD-2** ☑ | Terminal re-layout (Binance-style): ticker bar with 24h stats, equity and prop-room meters; chart + positions/closed/history tabs left, order ticket + account + limits right; full width; buy/sell colours; app shell with the particle mark |
| **PD-3** ☑ | Door A flow: drop page with a particle swarm (gathers on drag-over, spins while reading) → brain scan with the report's own counts (skippable, skipped under reduced motion) → results as levels (node path, "Level 2 of 4", particle pop coloured by meaning: amber habit, cyan neutral, lime strength) → full report; the trade preview stays one link away |
| **PD-4** ☑ | Progress layer (D-042): discipline XP from finished simulator sessions (stop respected +10, calm after a loss +5, stood aside without a setup +2 capped at 20, inside prop limits +25); levels at 50·(n−1)²; two streaks and four badges; progress card beside the start form; what a session earned in the finished banner, with calm notes when a streak restarts; full-screen level-up (Quo jumps, lime burst, closes itself under 2 s, Continue or Esc, once per session); Progress switch in the header (on by default, off in study mode at PD-6) |
| **PD-5** ☑ | Profile (the session report, renamed): summary strip (strongest pattern, expectancy with edge confidence, closest persona), patterns, you vs personas, behavior, edge and risk, a prop-check card, your other sessions; History page (`/sessions`, read-only `GET /api/sessions`: identity and counts only); prop check verdict calm (no red: breach gets a soft amber border, the breached trade and chart arrow in ink, max-loss floor dashed grey); eight persona characters (`PersonaAvatar`) in the landing cast, you vs personas and the ensemble tiles |
| **PD-6** ☑ | Chart drawing tools fold into one menu button on phones; study mode (`?study=1`, D-044: progress and sound off, switches hidden); consistent display headings; a not-found page with Quo; accessible names start with the visible text (WCAG 2.5.3); Lighthouse accessibility 100 on all 13 screens; sign-off walkthrough with screenshots in `docs/design/SIGNOFF.md` (generated by `web/e2e/signoff.spec.ts`) |

DoD (BUILD_PLAN PD): Ali signs off the design from screenshots and a live walkthrough before the face-validity study.

## 9. Open questions

A. Progress layer during the face-validity study: off (recommended, avoids biasing ratings) or on?
B. Mascot: a particle creature "Quo" (recommended) or no mascot, personas only?
C. Hero copy: "Your trades have habits. Meet them." or yours.
