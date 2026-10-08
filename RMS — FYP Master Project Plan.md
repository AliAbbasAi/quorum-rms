# RMS — FYP Master Project Plan

**How to read this doc:** RMS already has a 7-phase *startup* roadmap (Content Engine → Unicorn Vision) in your project files. That's good pitch material, but it's not an FYP scope — a jury evaluates a working system one student can demo in two semesters alongside a full course load, not a venture plan. This document cuts a defensible academic slice out of that roadmap and builds the delivery plan around it. Everywhere I've made a call (the scope cut, the agent-count architecture, the team-size assumption), I've flagged it — check it and push back where it's wrong.

**Assumption:** built for solo execution. Every message you've sent about this has been "I," and nothing in your files ties a teammate to RMS specifically. If you've got 1–2 groupmates, tell me and I'll re-split the workstreams and defense speaking parts.

---

## 1. Classification

Pitch this to your committee as a hybrid, not a single box:

| Layer | Classification | Why |
| --- | --- | --- |
| Primary | Applied AI / Multi-Agent Systems | The core technical contribution is the agent-swarm architecture — persona agents + a meta-agent synthesis layer |
| Secondary | FinTech / Behavioral Analytics | Domain application — this is what ties it to a Business Analytics degree instead of a CS one |
| Methodological | **Research & Development (R&D)** | You're not applying a known algorithm to a new dataset (pure dev), and you're not writing a literature survey (pure research) — you're grounding agent behavior rules in published behavioral finance / neuroscience literature *and* shipping a working system that implements and tests them |

If your program lets you pick a track at registration, R&D is the right box — state it on the proposal cover page. It's also the stronger position with a jury: it forces you to show both a literature-grounded design *and* a working artifact, which is a higher bar than either alone, and it's the natural rebuttal if anyone on the committee calls this "just an LLM wrapper."

---

## 2. Scope: FYP core vs. roadmap vision

This is the single most important cut in this document. The roadmap's 7 phases span an Instagram content engine, a 100K-audience play, an enterprise SaaS tier, and a "$1B unicorn vision." None of that is gradeable. What a jury grades is a working system with a defensible technical core. Here's the split:

### Core (build this, demo this)

1. **Data ingestion** — upload trade journal / CSV broker export / screenshots, parsed into structured trade records
2. **Diagnosis Engine** — a trained classifier (not just LLM prompting) that scores Fear Profile, Hesitation Score, Revenge Trade Probability, Confidence Instability, Execution Consistency from parsed trade data, plus rule-based archetype matching
3. **Agent Swarm Simulation Engine** — the archetype agents (LLM-driven, via Claude API) reacting to a market event, orchestrated by a meta-agent
4. **Frontend** — upload → diagnosis output → run a market-event simulation → view swarm reactions, in one flow
5. **Validation study** — literature-grounded rule design + a small face-validity user study (this directly closes the gap flagged earlier: your confidence metrics are currently illustrative, not validated — see §9)
6. **PDF report export** — reuse your existing WeasyPrint pipeline for the behavioral profile output

### Stretch (mention as extended goals, build only if ahead of schedule)

- TradingView webhook as a live trigger (already on your roadmap — treat it as v2, not MVP)
- A lightweight version of the AI Trader Twin (predictive, personalized) — full version is too much scope for FYP alone
- A Power BI-facing analytics view alongside the React dashboard — low-lift given you already know Power BI, and it's a direct, visible tie to your degree that a Business Analytics jury will register immediately

### Explicitly out of scope (say so in the proposal so nobody expects it)

- Instagram content engine / 50-reel strategy / audience growth (Phase 01–02) — that's a GTM activity for a separate content channel, not an academic deliverable. Track it as \[\[content-channel\]\], not here.
- Enterprise SaaS / prop-firm B2B tier (Phase 06)
- "Unicorn vision" (Phase 07) — fine as one closing slide, not a claim you defend

**Why this matters for the jury:** the single most common failure mode in FYP defenses is scope that's too broad to demo convincingly. Cutting the roadmap down to what's in §2 gives you something you can *actually finish and demonstrate live*, which reads as more competent than an ambitious system that's 30% working across ten features.

---

## 3. Objectives

**General objective:** design and implement a multi-agent behavioral simulation system that models retail trader psychology during market events, grounded in behavioral finance and stress-response neuroscience literature, and validate its outputs against both real market event data and user-reported face validity.

**Specific objectives:**

1. Build a data pipeline that converts raw trading records (CSV/journal/screenshot) into structured behavioral features
2. Train and evaluate a classical ML model (not just LLM inference) that scores behavioral risk metrics from those features
3. Design and implement 8 psychologically distinct LLM agents, each with literature-traceable bias rules, orchestrated by a meta-agent
4. Replay real historical market events (FTX collapse, ETF approval, CPI volatility) through the swarm and compare outputs against documented real-world retail behavior
5. Run a small primary user study to assess face validity of the diagnosis output
6. Ship a working, demoable end-to-end system with a report-generation output

Objective 4 and 5 are what convert this from "cool demo" to "defensible research" — don't cut them under time pressure even if the swarm itself is running late.

---

## 4. Research foundation (the "R" in R&D)

Anchor your literature review chapter in these — all foundational, uncontroversial, and directly mappable to specific archetypes:

| Concept | Source | Maps to |
| --- | --- | --- |
| Prospect Theory / loss aversion | Kahneman & Tversky, 1979 | Revenge Trader, Hopium Holder |
| Disposition effect (holding losers, selling winners early) | Shefrin & Statman, 1985 | Hopium Holder, Burned Prop Trader |
| Overconfidence and overtrading | Barber & Odean, 2000 | Beginner FOMO, Hyper Scalper |
| Sunk cost fallacy | Arkes & Blumer, 1985 | Hopium Holder, Narrative Maxi |
| Confirmation bias | Nickerson, 1998 | Narrative Maxi |
| Availability heuristic / recency bias | Tversky & Kahneman, 1973 | Beginner FOMO |
| Amygdala threat response under volatility | standard affective neuroscience literature | cross-agent stress modeling |
| Cortisol and cognitive bandwidth under sustained stress | standard stress-neuroscience literature | Revenge Trader, Burned Prop Trader |

For each of your 8 archetypes, write one paragraph in the report tracing its behavior rules back to a named source. This is what makes "confidence: 87%" defensible instead of a made-up number — you're not claiming the number is empirically calibrated, you're showing the *rule that produced it* is literature-grounded, and then testing the *output* against real events (§9).

---

## 5. System architecture

```
 Upload (CSV / journal / screenshots)
        │
        v
 ┌───────────────┐      ┌───────────────────┐
 │  FastAPI       │ ───> │  PostgreSQL         │
 │  backend       │      │  (profiles, trades, │
 │  (async)       │      │   sim logs)          │
 └───────┬───────┘      └───────────────────┘
         │
         v
 ┌────────────────────┐
 │ Diagnosis Engine     │   scikit-learn classifier
 │ (behavioral scoring) │   + rule-based archetype match
 └─────────┬──────────┘
           │
           v
 ┌──────────────────────────────────────┐
 │  Agent Swarm (LangGraph orchestration) │
 │  8 archetype agents (Claude API)       │
 │  + 1 meta-agent (synthesis)            │
 │  + 1 event agent (builds the market     │
 │    scenario the swarm reacts to)        │
 │  = 10-node graph                        │
 └─────────────────┬──────────────────────┘
                    │
                    v
 ┌───────────────────────┐
 │  React frontend         │
 │  (upload → diagnosis →  │
 │   sim replay → report)  │
 └───────────────────────┘
```

**On the "8 vs 10 agents" question:** your files list 8 named archetypes consistently everywhere. The cleanest architecture — and the one I'd defend to a jury — is 8 persona agents + 1 meta-agent that synthesizes the swarm's outputs + 1 event agent that constructs the market scenario being reacted to (candle data, headline, volatility regime). That's 10 nodes in the orchestration graph, 8 of which are the "trader identities" you present publicly. Say it this way and the number stops being a discrepancy and becomes a deliberate design choice you can explain on a whiteboard.

**Why FastAPI specifically:** you need to fan out concurrent calls to the Claude API across up to 10 agents per simulation run. FastAPI's native async/await handles that fan-out properly; your ML-course Flask backend was fine for 4 sequential REST endpoints but would serialize the swarm calls and make every simulation slow. This is a real technical upgrade, not just matching a name you mentioned — put one sentence on this in the proposal, it's a credible feasibility/design-maturity signal to a technical jury.

---

## 6. Tech stack

| Layer | Choice | Status |
| --- | --- | --- |
| Backend API | FastAPI (Python, async) | New — natural extension of your Flask experience |
| Agent orchestration | LangChain / LangGraph | Already on your radar |
| LLM | Claude API | Already in use |
| Classical ML | scikit-learn (Random Forest, same family as your ML-course model) | Proven — you already shipped 89.9% R² with this approach |
| Database | PostgreSQL | Already a skill (RavenStack) |
| Frontend | React | Already a skill; reuse the dark/cyan visual language from your existing pitch site for the demo UI |
| Data parsing | pandas | Already a skill |
| PDF reporting | WeasyPrint | Already a skill — reuse your trader-profile PDF pipeline directly |
| Market data | ccxt (Bybit), CoinGecko API | Already integrated elsewhere in your work |
| Analytics view (stretch) | Power BI | Already a skill — strong, low-lift tie to your degree |
| Deployment | Docker; a free-tier host (Render/Railway/Fly.io) for the demo build | New |
| Auth (if multi-user demo) | JWT via FastAPI | New, minimal |

Every row except FastAPI, LangGraph orchestration, and Docker is something you've already shipped in some form. That's worth a slide: "every core technology in this stack has a working precedent in my own prior work" is a strong feasibility argument and directly rebuts the most common jury objection (can this actually get built in two semesters).

---

## 7. Integrated APIs

| API | Purpose |
| --- | --- |
| Anthropic Claude API | Agent reasoning for all 8 archetype agents + meta-agent |
| ccxt (Bybit) | Historical/live price data for market-event replay |
| CoinGecko API | Supplementary market data |
| TradingView webhooks | Stretch — live trigger mechanism, not MVP |

Keep this list short and real in the proposal. Padding it with APIs you won't actually call reads worse than a short, accurate list.

**Cost note to manage during build:** a single simulation run fans out to \~10 LLM calls. Use a cheaper/faster Claude model for the 8 parallel persona agents and reserve a stronger model for the meta-agent's synthesis step — keeps per-run cost and latency down without weakening the part of the output that actually needs the most reasoning quality.

---

## 8. Data model (high level)

- `users` — auth, profile
- `trade_journals` — raw uploaded records, parsed trade rows
- `behavioral_profiles` — diagnosis engine output (scores, archetype match) per user per run
- `market_events` — the scenario library (FTX collapse, ETF approval, CPI volatility, custom)
- `simulation_runs` — one row per swarm execution, links to a market event
- `agent_reactions` — one row per agent per run (the actual swarm output)

Six tables is enough to demo the full flow and defend an ERD without overengineering a schema you won't finish.

---

## 9. Validation & evaluation methodology

This section exists because of a gap already flagged in your own notes: RMS's behavioral outputs and confidence scores are currently **illustrative, not empirically validated** — that's fine for a pitch site, but a jury will probe it directly. Don't wait for them to find it; put the methodology in the proposal up front.

1. **Rule provenance** — every archetype's bias rules trace to a named source (§4). Document this as a table in the appendix: archetype → bias → source → behavior rule.
2. **Historical backtesting** — replay FTX Nov 2022, Spot ETF Jan 2024, and a CPI print through the swarm; compare the swarm's predicted reactions against documented real-world retail behavior from that event (news coverage, published post-mortems, broker aggregate commentary where available). You already have this scenario library built.
3. **Benchmark condition** — use the Stable Professional archetype as your control: it's already defined as the benchmark/minimal-bias agent in your own materials, so use it as the baseline the other 7 are compared against in write-ups and charts.
4. **Face-validity user study** — recruit a small sample (even 10–15 people — classmates, a trading-focused student society) to run the diagnosis flow and rate agreement with their output on a short scale. This is a real primary-research component, gives you actual data for your Business Research Methods coursework to double as prep, and is the single cheapest thing you can do that most FYP teams skip.
5. **Honest framing in the UI and report** — label outputs "model-estimated" rather than implying clinical validity. Naming the limitation and showing your mitigation is a stronger academic position than pretending the number is more rigorous than it is.

---

## 10. Development methodology

Agile-lite, 2-week sprints, solo-adjusted (no standups — just a running sprint log with what shipped / what slipped). Track it as a simple markdown or Notion board; don't overinvest tooling for a one-person team.

---

## 11. Timeline

Framed as **FYP-I** and **FYP-II** (the standard two-semester FAST-NUCES structure — confirm your program's exact week numbers and defense dates against your own FYP handbook once published; this is the shape, not the calendar).

### FYP-I

| Weeks | Focus | Deliverable |
| --- | --- | --- |
| 1–2 | Advisor/committee selection, problem refinement | Signed-off problem statement |
| 3–5 | Literature review, requirements, architecture finalization | Design doc v1 |
| 6–9 | FastAPI + Postgres skeleton, 2–3 agents wired end-to-end, ingestion pipeline | Working vertical slice |
| 10–12 | Diagnosis Engine v1 (classifier trained + evaluated) | Trained model + eval metrics |
| 13–14 | Proposal Defense prep + defense | Proposal document + slides |
| 15 | SRS drafting begins | SRS draft |

### FYP-II

| Weeks | Focus | Deliverable |
| --- | --- | --- |
| 1–3 | Remaining agents built out to full 10-node graph | Full swarm running |
| 4–6 | React dashboard, upload flow, simulation replay UI | End-to-end demo build |
| 7–8 | Validation study (backtest + user study) + PDF report generation | Validation results chapter |
| 9 | Mid-Defense | SRS + progress demo |
| 10–11 | Stretch features (Power BI view, webhook if time) + polish | — |
| 12–13 | Final report writing, demo video | Final report draft |
| 14 | Final Defense | Full demo + report + slides |
| 15 | Open House / poster session | Poster |

---

## 12. Team & roles

Written for solo execution — every workstream below is sized to be ownable by one person across two semesters part-time:

| Workstream | Content |
| --- | --- |
| Backend/infra | FastAPI, Postgres, Docker, deployment |
| ML | Diagnosis Engine classifier, feature engineering |
| Agent systems | LangGraph orchestration, 10 agent prompts, meta-agent |
| Frontend | React dashboard, PDF report trigger |
| Research | Lit review, rule provenance table, validation study design + execution |
| Docs/defense | Proposal, SRS, final report, slides, demo video |

If you bring on 1–2 groupmates, the natural split is: Person A owns Backend/infra + Agent systems, Person B owns ML + Frontend, and Research/Docs gets shared — tell me your actual headcount and I'll rebuild this with named ownership and a RACI-style breakdown for the defense (juries usually ask each member to speak to their own piece).

---

## 13. Risk register

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Validation/rigor gap (confidence scores read as arbitrary) | High — most likely jury objection | §9 methodology; label outputs honestly |
| Scope creep from the 7-phase roadmap | High | §2 scope cut; say "future work" out loud in the proposal instead of quietly trying to build it |
| LLM API cost/latency at swarm scale | Medium | Cheaper model for persona agents, stronger model for meta-agent only |
| Time squeeze against coursework load | Medium | Sprint buffer weeks built into §11; cut stretch items first, never the validation study |
| "Just an LLM wrapper" critique | Medium | Diagnosis Engine's classical ML component + literature-grounded rules are the direct rebuttal — feature them prominently, don't bury them behind the agent demo |

---

## 14. Deliverables checklist by milestone

- **Proposal Defense:** proposal document (problem, objectives, scope, lit review excerpt, architecture diagram, timeline, feasibility argument), slide deck
- **Mid-Defense:** SRS document, working core demo (ingestion → diagnosis → 2–3 agents reacting to one event), lit review chapter draft
- **Final Defense:** full working system demo, final report, slide deck, demo video, poster for open house

---

## 15. Defense / jury strategy

Your own prior notes already nailed the right posture for academic audiences: lead with the concrete prototype, skip the startup-pitch tone, and don't oversell. A few adds specific to a jury (vs. an advisor meeting):

- Open with the working prototype, not the vision. Jury attention is highest in the first two minutes — spend them on what's built, not what's aspirational.
- Feature the Diagnosis Engine's classical ML component early and explicitly. A jury that only sees the LLM agent swarm may read the whole project as "prompting," which understates the actual technical range on display.
- Have the §9 validation methodology ready as a direct answer the moment anyone asks "how do you know these numbers mean anything" — don't get caught flat-footed on this, it's the single most predictable question.
- Keep the roadmap's Phase 06/07 material (enterprise SaaS, unicorn vision) to one closing "future work" slide, framed as future work, not as something you're claiming credit for building.
- The existing pitch site and roadmap site are good source material for visual polish on the demo frontend and for that one closing slide — not for the technical scope claims.

---

## 16. Next steps

This plan is the frame. Two things still need to get built from it:

1. **Formal proposal document** — full write-up in whatever format/template your program requires (SRS-adjacent or research-paper-adjacent — tell me which your BA program actually uses and I'll match the template)
2. **Proposal Defense slide deck** — typically 10–15 slides for this kind of defense

Confirm or correct: solo vs. group size, and which proposal template format your program uses — then I'll build the proposal doc and the deck next.