# AMGPICKZ AI Ecosystem

Principal-architect blueprint for a "super intelligent" sports-social layer in
AMGPICKZ. Everything is phased: **MVP** means shippable in the current
client-first architecture (static PWA + Capacitor shell, user-owned AI key,
ESPN public data, localStorage). **V2** means it needs a backend.

Current MVP implemented in this repo: **Oracle Agents** (`Stat-Check`,
`Debate`, `Hype` lenses over the existing Oracle engine), see
`ORACLE_ANALYST_IDEAS.md` for the analyst-desk rules they build on.

---

## 1. Real-Time Data & Context Engine (RAG / live feeds)

**What AMGPICKZ already has:** rows cache warmed per sport, injury report,
live-game ticker (`_tickerSeen`), vs-opponent medians, last-5 form, ESPN wire
headlines, and `oracleContextForLLM()` which already compresses the board into
a prompt-sized DATA block.

**MVP**
- Keep the board as the only source of truth for numbers. Every AI surface
  receives the same compact DATA block; the model is never allowed to invent a
  stat (system prompt: "answer only from DATA").
- Agent lenses shape *how* DATA is used, not *what* is true (Stat-Check
  verifies, Debate argues both sides, Hype dramatizes exact numbers).
- Injury/live changes already refresh in the background; the Oracle reads the
  latest board each time it is asked.

**V2**
- Server-side ingestion worker subscribing to play-by-play + injury feeds,
  writing normalized events to a time-series store.
- Retrieval: embed game notes, wire stories and user posts into a vector store
  (pgvector or Qdrant); retrieve top-k passages per question and merge with
  the structured DATA block.
- Real-time fact-checking of chat messages: entity extraction (player, team,
  market) → numeric claim parser → board lookup → inline "✅ 34 median (3
  meetings)" or "⚠️ not on the board" chip. Debounced, never blocks the message.
- Contextual alerts during games: user follows a player → push when he
  crosses a threshold, exits injured, or a game goes final.

**Latency rule:** structured DATA is always injected directly (cheap, exact);
RAG passages are additive budget capped at ~1.5k tokens.

## 2. Autonomous Social Agents & Matchmaking

**Agents as personalities, not chatbots.** Each agent has one job, a strict
output contract and an audit trail in the Oracle log.

| Agent | MVP (client) | V2 (server) |
|---|---|---|
| Stat-Check | Lens that verifies numbers in an answer | Watches chat, auto-replies with board evidence |
| Debate Moderator | Lens: FOR / AGAINST / verdict | Opens and scores 1v1 debate rooms |
| Hype Curator | Lens: one broadcast line | Generates live-game highlight captions |
| Matchmaker | - | Clusters fans by team/player/tone into rooms |

**Matchmaking design (V2):** embedding of each user's recent activity
(teams, players, tone, engagement style) → similarity search for "same vibe"
rooms, inverse similarity for "rival" rooms. Room creation is opt-in; the agent
only *suggests* ("3 Sixers fans are arguing about tonight's line - join?").

**Guardrails:** agents never pretend to be people (visible AI badge), never
invent quotes, and never moderate alone - a human report path stays primary.

## 3. Hyper-Personalized Content & Feed Curation

**MVP**
- The Oracle already learns from use (`oracleLearn` → learned chips). Extend
  the same store with explicit preferences: favorite teams, tone
  (analytical vs meme), and which agents a user picks.
- Feed and suggestions reorder by those signals locally; "Summarize what I
  missed" is a one-shot Oracle prompt over the board + wire.

**V2**
- A per-user preference vector (teams, players, tone, controversy appetite)
  updated from implicit actions (dwell, taps, saves) with decay.
- Ranked feed: candidate posts → score = affinity × freshness × quality.
- Weekly "your fandom" digest generated from the vector; user can inspect and
  edit it (transparency beats magic).

## 4. Interactive AI Features & Gamification

Implemented / near-term:
1. **Oracle Agents** (MVP, shipped here) - switch lenses on every question.
2. **Pick'em Coach** (MVP next) - Simulate panel already projects rows;
   let it recommend the best 3 picks with one-line reasons from medians.
3. **Predictive game simulations** (V2) - Monte Carlo over player distributions,
   shown as win probability and median bands; drives a daily prediction streak.
4. **AI highlight captions / memes** (V2) - from real play-by-play events, with
   the "exact numbers only" rule; user approves before it becomes a card.
5. **Fantasy coach** (V2) - weekly lineup advice from form, matchups and
   injuries, explaining each swap.

Engagement loop: daily prediction streak → card pack after a watched game
clears the median (already the card system's rule - never mint for free).

## 5. Technical Stack, Latency & Cost

**MVP (current)**
- Client-only: single `index.html`, BYO-key OpenAI-compatible LLM, ESPN JSON.
- Cost control is inherent: no server key, one request per explicit question,
  context capped (~2.4k chars), `max_tokens` 220, temperature 0.4.
- Fallback: the local rule-based `oracleAnswer` runs when no key or the provider
  fails, so the app never dead-ends.

**V2**
- Edge API (Cloudflare Worker or Fly.io) holding the platform key; clients
  authenticate with Play integrity + device token.
- Streaming SSE for chat; prompt caching for the system + DATA block.
- Model ladder: small model for classification/fact-check, large model only
  for debate/summary; per-user token budget with graceful degradation.
- Cache layers: 30-60s TTL on live board snapshots, per-game aggregates,
  embedding cache keyed by content hash.
- Cost guards during spikes: queue non-interactive jobs (summaries, captions)
  behind a rate limiter; shed them first under load.

---

## Phased rollout

**MVP (now, client-first)**
- Oracle Agents lenses ✔ (this change)
- Preference store + personalized ordering
- Pick'em Coach over the existing simulator
- "Summarize what I missed" prompt

**V2 (backend)**
- Ingestion worker + vector retrieval + chat fact-check chips
- Matchmaking rooms with AI agents and human moderation
- Predictive sims, highlight captions, fantasy coach
- Push alerts tied to followed players

Success metrics per phase: questions per session, saves per answer,
prediction streak retention, chat fact-check accuracy (sampled audits).
