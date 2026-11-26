# Design system & interaction model

> **Status (D-027):** screens built before phase PD are prototypes. PD redesigns the product as a trading terminal (the simulator as the main screen, analysis and prop check as its panels) and updates this document first.

Goal: the feel of a well-made learning app (instant feedback, small steps, visible progress) with an
institutional, cinematic trading identity. Not a generic dashboard.

## 1. Principles

1. **Every action answers back** within 100 ms: press state, motion, optional sound, optional haptic.
2. **Reveal, don't dump.** Results arrive one finding at a time, each with its evidence one tap away.
3. **Numbers are characters.** Every metric is a `<Measured/>` component: animated count-up, provenance badge, strength dots, evidence drawer.
4. **Reward discipline, never activity.** No XP for trades. Streaks count rule-respecting behavior ("12 stops respected in a row", "5 sessions without a post-loss re-entry").
5. **Honest by design.** Insufficient data looks intentional ("needs 3 more losses to measure"), not broken.

## 2. Tokens

| Token | Value | Use |
|---|---|---|
| `bg` | `#0B0B0C` matte black | App background |
| `surface-1` / `surface-2` | `#141416` / `#1C1C1F` | Cards / raised |
| `line` | `#2A2A2E` | Hairlines |
| `ink` / `ink-dim` | `#F2F2F0` / `#8E8E93` | Text |
| `cyan` | `#22D3EE` | Primary action, disciplined behavior, benchmark persona |
| `amber` | `#F5A524` | Warnings, leaks, breach |
| `red` | `#F04438` | Breach / loss only — scarce |
| `green` | `#3DD68C` | Pass / win only — scarce |
| Font UI | DM Sans | Body, labels |
| Font numeric | DM Mono (tabular) | Every number, tickers, code |
| Radius | 6 / 10 / 16 / pill | |
| Spacing | 4, 8, 12, 16, 24, 32, 48, 96 | |

No purple gradients, no glassmorphism blobs, no default shadcn look, no emoji as icons.

## 3. Motion

- Library: Motion (Framer Motion). Springs: `snappy {stiffness 500, damping 30}` for presses, `gentle {stiffness 180, damping 24}` for reveals.
- **Button press (the "tactile" feel):** button has a 3–4 px darker bottom edge; on press it translates down by that amount and the edge collapses (physical key), release springs back.
- Count-ups: 600 ms ease-out for metrics; stagger 80 ms between cards.
- Page transitions: shared-element (card → detail), 250 ms.
- `prefers-reduced-motion`: disable translation/scale, keep opacity fades ≤150 ms.

## 4. Sound & haptics

- Short UI sounds (tick, confirm, reveal, breach) — original assets, < 150 ms, −18 LUFS, user toggle in header, remembered locally.
- Haptics: `navigator.vibrate` behind feature detection (works on Android Chrome; iOS Safari and desktop: no-op). Patterns: tap 10 ms, confirm 20 ms, breach [30, 40, 30].
- A native mobile app (later) gets real haptics; the web never depends on them.

## 5. Core screens (P3 ships 1–4 at final quality; others follow their phase)

1. **Upload** — drop zone, auto-detected preset chip, mapping step only if needed, live row-validation counter
2. **Preview** — first 20 canonical trades, field provenance shown as dot colors (reported / derived / missing)
3. **Reveal** — the report as a stepped sequence: headline finding → 3 strongest patterns → systematic verdict → prop check → "see everything"
4. **Report** — ranked sections (patterns as bars; behavior and edge & risk as aligned rows; not-measurable grouped once with reasons), every row a `<Measured/>` that opens the evidence drawer listing the actual trades (D-026)
5. **Prop check** — timeline of the account vs limits, breach marker, attributed trades highlighted
6. **Simulator** — chart (lightweight-charts), decision panel with option chips (size / stop / target), intent capture at entry (reason tag, confidence)
7. **Ensemble** — 8 persona tiles react to the event in parallel, meta synthesis, "you vs benchmark"
8. **Export** — PDF preview + download

## 6. Persona characters

Eight original characters (no likeness to existing mascots or brands), each with a signature color edge and a silhouette readable at 32 px.
P3–P5: static SVG + simple Motion states (idle, react, alert). Later: Rive state machines.

## 7. Components to build first

`Button` (tactile), `Measured`, `EvidenceDrawer`, `StrengthDots`, `ProvenanceBadge`, `RevealSequence`, `UploadDropzone`, `ToastFeedback`, `SoundProvider`, `HapticProvider`.
Added in the P3 design pass (D-026): `TradeStrip` (signature: one tick per trade, evidence lit), `EquityLine` (closed-trade account path), `IntervalLine` (estimate and 95% range against zero), `MetricRow`, `PatternBars`.
Storybook-lite: a `/dev/components` route listing every component state.
