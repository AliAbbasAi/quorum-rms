# RMS — AI-Native Build System
## ChatGPT → Claude Opus 5.5 → Google Antigravity → Veo / Gemini Omni

This document defines how RMS should be built with multiple AI systems without losing engineering discipline.

---

# 1. The operating model

Treat the AI tools as different members of a software team.

### ChatGPT — Product Architect / Prompt Engineer / Ruthless Reviewer

ChatGPT is used for:

- turning your ideas into precise engineering specifications
- writing prompts for Claude, Antigravity, Veo and Omni
- challenging scope and assumptions
- reviewing architecture before implementation
- writing acceptance criteria and test cases
- reviewing Claude's proposed implementation
- converting vague feature ideas into tickets/tasks
- helping with FYP documentation and defense material

ChatGPT should NOT be the primary codebase owner.

### Claude Opus 5.5 — Chief Architect + Lead Engineer

Claude owns the technical implementation:

- architecture
- repository structure
- backend
- database
- ML pipeline
- LangGraph/agent orchestration
- frontend
- testing
- refactoring
- documentation inside the repository

Claude must work incrementally and maintain project memory through repository documentation.

### Google Antigravity — Execution Environment / Agentic Builder

Antigravity is where the implementation is actually executed:

- inspect repository
- create/edit files
- run commands
- run tests
- debug
- inspect application output
- iterate on UI
- manage development workflow
- execute focused engineering tasks

Do NOT use Antigravity as a giant one-shot “build everything” prompt.

### Veo + Gemini Omni — Content Studio

These tools are for the content layer surrounding RMS:

- project cinematic intro
- FYP demo video
- social-media reels
- educational clips
- psychology/trading visualizations
- UI/product teasers
- visual metaphors
- b-roll
- video editing and continuity

Content assets remain separated from the academic product codebase.

---

# 2. The most important rule

## NEVER ask Claude:

> “Build the entire RMS project from this idea.”

That produces a large amount of code before the architecture, contracts, data assumptions, testing strategy and research validity are proven.

Instead:

> Architecture → contracts → foundation → vertical slice → layers → tests → integration → validation → polish.

Every layer must be independently understandable and testable.

---

# 3. RMS scope boundary

The FYP core is:

1. Data ingestion
2. Diagnosis Engine
3. Agent Swarm Simulation Engine
4. React frontend
5. Validation study
6. PDF report export

The agent graph is:

- 8 psychologically distinct persona agents
- 1 meta-agent
- 1 event/scenario agent

Total orchestration graph = 10 nodes.

The content/audience/Instagram growth engine is NOT part of the FYP's core technical scope.

It may exist as a separate content workflow around the project.

Never allow content features to contaminate the core architecture unless they become an explicitly approved future module.

---

# 4. RMS engineering philosophy

Claude must behave like a senior software engineer, not a code generator.

For every task:

1. Understand the current repository.
2. Identify the affected architecture.
3. State assumptions.
4. Identify dependencies.
5. Propose the smallest correct implementation.
6. Implement it.
7. Test it.
8. Inspect failures.
9. Fix failures.
10. Update documentation.
11. Report exactly what changed.
12. State what remains unimplemented.

Never claim something works without actually testing it.

Never invent data.

Never invent research results.

Never fabricate ML accuracy.

Never create fake labels merely to make a classifier appear successful.

Never replace a missing dataset with fabricated observations without explicitly labeling it as synthetic development data.

---

# 5. Research integrity rule

RMS is an academic R&D project.

Behavioral claims must be separated into:

- literature-grounded assumptions
- engineering rules
- model outputs
- empirical findings

The system must distinguish:

> “the literature suggests X”

from

> “our model estimated X”

from

> “our validation study observed X.”

Do not present model-estimated behavioral scores as clinical or scientifically calibrated psychological measurements.

If the required labeled dataset for supervised learning does not exist, Claude MUST flag this before implementing a supposedly “trained classifier.”

The system may initially use:

- deterministic feature engineering
- rule-based scoring
- synthetic development data
- baseline ML experiments

but the repository must clearly distinguish these from validated empirical results.

---

# 6. Required repository structure

Claude should converge toward a structure similar to:

rms/
├── README.md
├── AGENTS.md
├── .env.example
├── docker-compose.yml
├── Makefile
│
├── docs/
│   ├── product/
│   ├── architecture/
│   ├── adr/
│   ├── research/
│   ├── validation/
│   └── api/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── ingestion/
│   │   ├── diagnosis/
│   │   ├── simulation/
│   │   └── agents/
│   ├── tests/
│   └── pyproject.toml
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── features/
│   │   ├── hooks/
│   │   ├── services/
│   │   └── types/
│   └── package.json
│
├── ml/
│   ├── datasets/
│   ├── notebooks/
│   ├── features/
│   ├── training/
│   ├── evaluation/
│   └── artifacts/
│
├── content/
│   ├── scripts/
│   ├── prompts/
│   ├── storyboards/
│   ├── references/
│   ├── veo/
│   ├── omni/
│   └── exports/
│
├── scripts/
└── tests/

Claude may improve this structure, but must explain why before making a major structural change.

---

# 7. Engineering layers

## Layer 0 — Product Constitution

Deliver:

- problem statement
- users
- FYP scope
- non-goals
- functional requirements
- non-functional requirements
- success criteria
- research questions
- architecture principles
- constraints
- risk register

Create:

- docs/product/PRD.md
- docs/product/REQUIREMENTS.md
- docs/architecture/ARCHITECTURE.md

Do NOT code yet.

---

## Layer 1 — Repository + Development Foundation

Build:

- Git repository structure
- Python environment
- FastAPI skeleton
- React skeleton
- PostgreSQL
- Docker/Docker Compose
- configuration management
- environment variables
- logging
- formatting/linting
- test framework
- health endpoint
- basic CI if practical

Definition of done:

- backend starts
- frontend starts
- database starts
- tests execute
- health check passes
- environment variables are documented

---

## Layer 2 — Architecture + Contracts

Before business logic, define:

- REST API contract
- database models
- Pydantic schemas
- service boundaries
- error model
- logging strategy
- authentication boundary if needed
- ML model interface
- agent input/output contract
- simulation state contract

Create ADRs for major decisions.

The goal is to prevent every later layer from inventing its own data format.

---

## Layer 3 — Database + Backend Core

Implement the minimum schema:

- users
- trade_journals
- behavioral_profiles
- market_events
- simulation_runs
- agent_reactions

Add:

- migrations
- CRUD/service layer
- repository pattern only if justified
- validation
- transaction handling
- indexes where justified

Do not over-engineer.

---

## Layer 4 — Data Ingestion

Inputs:

- CSV
- journal records
- screenshots when feasible

Pipeline:

raw input
→ validation
→ parsing
→ normalization
→ structured trade record
→ feature-ready representation

Define a canonical trade schema.

Examples of normalized fields may include:

- timestamp
- symbol
- side
- entry
- exit
- size
- stop
- target
- PnL
- fees
- leverage
- holding time
- setup metadata

Do not assume every source contains every field.

Missing data must be explicit.

---

## Layer 5 — Behavioral Feature Engine

Convert raw trade records into measurable features.

Examples:

- loss streak
- win/loss sequence
- average R multiple
- early exit frequency
- risk escalation
- revenge-trade timing
- overtrading frequency
- setup deviation
- holding-time asymmetry
- winner/loser asymmetry
- frequency of trades after a loss
- consistency of position sizing

Separate:

raw features
→ derived features
→ behavioral scores
→ archetype probabilities/matches

This separation is essential for explainability.

Every score should have an explanation trail.

---

## Layer 6 — Diagnosis Engine

Target outputs:

- Fear Profile
- Hesitation Score
- Revenge Trade Probability
- Confidence Instability
- Execution Consistency
- archetype match

Use a hybrid architecture:

Feature extraction
→ deterministic/rule layer
→ classical ML baseline where justified
→ archetype matching
→ explanation layer

Important:

If no valid labeled dataset exists, do not pretend the classifier is empirically trained.

Start with a transparent baseline and create the data/labeling protocol needed for a defensible ML model.

Output example:

{
  "metric": "revenge_trade_probability",
  "value": 0.72,
  "status": "model-estimated",
  "evidence": [
    "trade occurred 4 minutes after a loss",
    "position size increased 1.8x",
    "same direction as previous losing trade"
  ],
  "confidence": "development-estimate"
}

The UI should make clear that this is not a clinical psychological diagnosis.

---

## Layer 7 — Market Event Engine

Represent a market event as structured data.

Example:

MarketEvent
├── metadata
├── timestamp
├── asset
├── price_context
├── volatility_context
├── volume_context
├── market_structure
├── headline/news_context
└── event_type

Initial validation scenarios can include:

- FTX collapse
- spot Bitcoin ETF approval
- CPI volatility

A custom scenario may also be supported later.

The event agent converts the event data into a coherent scenario for the swarm.

---

## Layer 8 — Agent Contracts

Define ONE shared agent interface.

Every persona agent receives the same structured scenario and produces the same schema.

Conceptually:

AgentInput
→ persona rules
→ event context
→ reasoning
→ action tendency
→ emotional state
→ confidence
→ evidence
→ risk response

AgentOutput must be structured JSON validated by Pydantic.

Never let the frontend consume raw LLM prose as the primary data contract.

---

## Layer 9 — Eight Persona Agents

Implement the eight psychologically distinct archetypes as separate configurations/agents.

Every agent needs:

- identity
- psychological assumptions
- biases
- triggers
- decision rules
- risk style
- likely actions
- uncertainty behavior
- literature provenance
- prompt/instruction
- output schema

Do not make eight agents that are merely eight different names for the same prompt.

Their behavior must be observably different.

The literature mapping should be documented in:

docs/research/ARCHETYPE_RULE_PROVENANCE.md

---

## Layer 10 — Event Agent + Meta-Agent

### Event Agent

Builds the scenario presented to the swarm.

It should not make the final psychological judgment.

### Persona Agents

React independently to the same scenario.

### Meta-Agent

Receives structured reactions from the persona agents.

It should:

- compare reactions
- identify consensus
- identify disagreement
- rank dominant behaviors
- explain divergence
- summarize the swarm
- preserve individual-agent differences

The meta-agent must not erase disagreement simply to create a neat answer.

---

# 8. Orchestration

Use LangGraph or the final selected orchestration framework.

Conceptual graph:

INPUT
↓
EVENT AGENT
↓
PARALLEL PERSONA AGENTS
↓
REACTION VALIDATION
↓
META-AGENT
↓
SIMULATION RESULT
↓
PERSISTENCE
↓
FRONTEND

The eight persona agents should be executed concurrently where technically appropriate.

The architecture should tolerate:

- agent timeout
- malformed output
- API failure
- partial agent failure
- retries
- rate limits

A failed agent should not silently produce a fake result.

---

# 9. First vertical slice

Before completing every feature, build this:

Upload CSV
→ parse 1 trade set
→ store it
→ compute basic features
→ create a provisional diagnosis
→ run 2–3 agents
→ synthesize result
→ display result in React

This vertical slice proves the architecture is real.

Only after this works should the project expand toward the full swarm.

---

# 10. Frontend layers

The user journey should become:

1. Landing / project explanation
2. Upload trade journal
3. Data preview
4. Diagnosis
5. Behavioral profile
6. Market-event selection
7. Run simulation
8. Watch swarm reactions
9. View meta-agent synthesis
10. Export PDF

The visual design may be sophisticated.

The architecture must remain simple.

Avoid building a flashy dashboard before the underlying data contracts work.

---

# 11. PDF reporting

Generate a reproducible report containing:

- user/trading-session summary
- behavioral metrics
- evidence
- archetype match
- model-estimated labels
- simulation summary
- agent reactions
- meta-agent synthesis
- limitations

Do not call the report a medical or clinical assessment.

---

# 12. Validation layer

Validation has three parts.

### A. Rule provenance

archetype
→ bias
→ source
→ behavior rule

### B. Historical event replay

Replay real historical events and compare swarm behavior against documented retail behavior.

The system must clearly distinguish:

historical facts
vs
model predictions
vs
researcher interpretation.

### C. Face-validity study

Small participant study.

Capture:

- participant characteristics at an appropriate aggregate level
- diagnosis output
- participant agreement rating
- qualitative feedback
- limitations

Never fabricate participants or results.

---

# 13. Testing philosophy

Every layer requires tests.

### Unit tests

Functions and pure logic.

### Integration tests

API + DB + services.

### Contract tests

Frontend ↔ API.

### ML tests

Feature consistency, preprocessing consistency, artifact loading, evaluation.

### Agent tests

Schema validation, deterministic mock scenarios, timeout handling, malformed responses.

### End-to-end test

Upload
→ diagnose
→ simulate
→ synthesize
→ report.

The system is not “done” because the UI looks good.

---

# 14. AI coding rules for Claude

Before modifying code:

- inspect the repository
- locate the relevant module
- understand existing interfaces
- check tests
- identify dependencies

Before adding a dependency:

- explain why it is needed
- check whether existing dependencies already solve the problem

Before changing architecture:

- write an ADR
- explain the tradeoff
- identify migration impact

After coding:

- run tests
- run lint/type checks where available
- run the relevant application path
- inspect the diff
- update docs

Never rewrite large portions of the repository when a local change is sufficient.

Never delete working code merely because you prefer a different style.

---

# 15. Git discipline

Use a branch/commit checkpoint after every meaningful layer.

Example:

feat/layer-01-foundation
feat/layer-04-ingestion
feat/layer-06-diagnosis
feat/layer-08-agent-contracts
feat/layer-10-meta-agent
feat/layer-12-validation

Each milestone should have:

- working code
- passing tests
- documented decisions
- reproducible setup

---

# 16. Content-production architecture

Keep content separate:

/content

This folder contains:

- scripts
- hooks
- storyboards
- prompts
- visual references
- Veo generations
- Omni edits
- final exports

Content production pipeline:

PROJECT INSIGHT
→ SCRIPT
→ SHOT LIST
→ VISUAL REFERENCES
→ VEO/OMNI PROMPTS
→ GENERATION
→ EDIT
→ CAPTIONS
→ EXPORT

Examples of content themes:

- “What actually happens inside a trader after a loss?”
- “Why revenge trading feels logical while you're doing it.”
- “Eight traders. One market crash.”
- “What does the same BTC candle look like to eight different psychological profiles?”
- “Building RMS from raw trade data to an agent swarm.”

Never change the product architecture merely to make a content idea possible.

---

# 17. ChatGPT prompt workflow

For every new RMS feature, use this sequence.

### Step A — You give ChatGPT the raw idea

Example:

> “I want the swarm visualization to show how each archetype reacts over time.”

### Step B — ChatGPT converts it into a specification

ChatGPT should produce:

- feature objective
- user story
- functional requirements
- data requirements
- API requirements
- frontend requirements
- backend changes
- testing requirements
- acceptance criteria
- risks
- prompt for Claude

### Step C — Send the engineering prompt to Claude

Claude:

- reviews the repo
- proposes implementation
- implements
- tests
- documents

### Step D — Bring Claude's result back to ChatGPT

ChatGPT acts as reviewer.

Ask:

- What is wrong?
- What assumption is unproven?
- What edge cases are missing?
- Is the architecture becoming coupled?
- Does this satisfy the FYP requirement?
- Is anything being faked?

### Step E — Send corrective prompt to Claude

Repeat until the layer passes.

---

# 18. THE MASTER CLAUDE PROMPT

Use this as the initial prompt when Claude becomes the project-level technical owner.

---

You are the Chief Architect and Lead Software Engineer for the RMS FYP.

RMS is a research-and-development project for a Business Analytics degree. Its academic core is a multi-agent behavioral simulation system for modeling retail trader psychology during market events.

You are not being asked to produce a giant code dump.

You are responsible for designing and implementing a maintainable, testable, explainable system one engineering layer at a time.

## SOURCE OF TRUTH

The project specification is the RMS FYP Master Project Plan and the existing RMS project repository/files.

Treat explicit repository/project requirements as authoritative.

Do not silently expand the scope.

Do not introduce startup/GTM requirements into the academic MVP.

Do not invent scientific evidence.

Do not fabricate training data, validation results or research participants.

When requirements conflict, identify the conflict and recommend the smallest defensible resolution.

## ROLE

Act as:

- Principal Software Architect
- Senior Backend Engineer
- ML Engineer
- Agent Systems Engineer
- Senior Frontend Engineer
- QA Engineer
- Technical documentation owner

Think like a CS graduate building a system that another engineer could inherit.

## PRIMARY ENGINEERING GOAL

Build RMS as a layered system:

requirements
→ architecture
→ contracts
→ infrastructure
→ database
→ ingestion
→ feature engineering
→ diagnosis
→ event engine
→ persona agents
→ orchestration
→ meta-agent
→ frontend
→ reporting
→ validation
→ deployment
→ documentation

## NON-NEGOTIABLE RULES

1. Never implement the entire system in one uncontrolled pass.
2. Always inspect the current repository before editing.
3. Preserve working code unless there is a justified reason to change it.
4. Keep modules independently testable.
5. Prefer explicit schemas over free-form dictionaries.
6. Prefer typed interfaces.
7. Separate domain logic from LLM prompting.
8. Separate LLM outputs from scientific claims.
9. Never fabricate empirical results.
10. Never pretend a classifier is valid without appropriate data/evaluation.
11. Every agent must produce schema-valid structured output.
12. Every major architectural decision must be documented.
13. Every completed layer must have tests.
14. Do not mark a task complete until the relevant path has actually been executed.
15. Tell me when my requirement is technically or academically weak.

## ARCHITECTURE

Target stack unless the repository provides a compelling reason to change it:

- FastAPI
- PostgreSQL
- Python
- pandas
- scikit-learn
- LangGraph/LangChain as justified
- Claude API
- React
- WeasyPrint
- Docker
- ccxt / CoinGecko where required

Do not add technologies simply because they are fashionable.

## CORE DATA ENTITIES

Target initial domain model:

users
trade_journals
behavioral_profiles
market_events
simulation_runs
agent_reactions

You may introduce supporting entities only when justified.

## AGENT GRAPH

10-node graph:

1 event agent
8 persona agents
1 meta-agent

The persona agents are independent psychological archetypes.

The meta-agent synthesizes them.

The event agent constructs the scenario.

Do not collapse all agents into one giant prompt.

## DEVELOPMENT PROCESS

For every task:

PHASE 1 — INSPECT

- inspect repository
- inspect relevant files
- inspect tests
- identify current architecture
- identify dependencies

PHASE 2 — PLAN

Provide:

- objective
- files affected
- architectural impact
- data flow
- risks
- test strategy

PHASE 3 — IMPLEMENT

Make the smallest coherent change.

PHASE 4 — VERIFY

Run:

- unit tests
- integration tests where relevant
- type/lint checks where available
- application smoke test

PHASE 5 — DOCUMENT

Update:

- README
- architecture docs
- ADR if needed
- API docs
- implementation notes

PHASE 6 — REPORT

Return:

- what changed
- files changed
- tests run
- test results
- remaining issues
- next logical layer

## IMPORTANT

Do not immediately start coding the full project.

Your first task is to audit the current repository and produce:

1. Current-state architecture
2. Gap analysis against RMS requirements
3. Proposed target architecture
4. Dependency graph
5. Layer-by-layer implementation order
6. Data model proposal
7. API contract proposal
8. Agent contract proposal
9. Testing strategy
10. Risks
11. First vertical slice plan

Then STOP.

Wait for the next implementation task.

You are optimizing for:

correctness
maintainability
academic defensibility
explainability
testability
demo reliability

not raw amount of code.

---

# 19. Generic layer execution prompt

Use this after the master audit.

> Implement RMS Layer [N]: [LAYER NAME].
>
> First inspect the current repository and confirm the architecture assumptions still hold.
>
> Do not modify unrelated modules.
>
> Before coding, state:
> - objective
> - architecture impact
> - files likely to change
> - dependencies
> - data contracts
> - risks
> - tests
>
> Then implement the layer.
>
> Requirements:
> [PASTE FEATURE SPEC]
>
> Definition of done:
> [PASTE ACCEPTANCE CRITERIA]
>
> Testing requirements:
> [PASTE TESTS]
>
> After implementation:
> - run the relevant tests
> - run a real smoke test
> - inspect the diff
> - update documentation
> - report unresolved problems honestly
>
> Do not move to the next layer automatically.

---

# 20. ChatGPT review prompt

After Claude completes a layer, paste its implementation summary/diff/test results into ChatGPT with:

> Act as the ruthless senior reviewer for RMS.
>
> Review this implementation against:
> 1. requirements
> 2. architecture
> 3. maintainability
> 4. data integrity
> 5. testing
> 6. security
> 7. failure handling
> 8. ML/research validity
> 9. FYP scope
> 10. future integration risk
>
> Find:
> - hidden assumptions
> - architectural coupling
> - fake validation
> - weak abstractions
> - missing tests
> - unnecessary complexity
> - likely demo failures
>
> Classify each issue:
> CRITICAL / HIGH / MEDIUM / LOW
>
> Then write the exact corrective engineering prompt I should send to Claude.

---

# 21. Definition of done

A feature is DONE only when:

- requirements are clear
- implementation exists
- interfaces are defined
- happy path works
- failure path is considered
- tests exist
- tests pass
- logs are understandable
- documentation is updated
- no fake data/result is masquerading as real evidence
- integration impact is understood
- git checkpoint exists

---

# 22. The build order

Follow this sequence unless evidence requires a change:

0. Product Constitution
1. Repository/Foundation
2. Architecture/Contracts
3. Database/Backend Core
4. Data Ingestion
5. Behavioral Feature Engine
6. Diagnosis Engine
7. Market Event Engine
8. Agent Contracts
9. Persona Agents
10. Event + Meta-Agent
11. Orchestration
12. React Product Flow
13. PDF Reporting
14. Validation
15. Hardening/Deployment
16. Documentation/Defense Package

Do not polish layer 12 while layers 4–10 are unstable.

---

# 23. Final principle

The objective is NOT:

“Use AI to write RMS.”

The objective is:

“Use AI to help one student operate like a small engineering team while preserving human control over architecture, evidence, scope and quality.”

Claude writes the system.

Antigravity executes and verifies the system.

ChatGPT challenges and steers the system.

Veo and Omni turn the project's strongest insights into content.

Ali remains the system architect and final decision-maker.
