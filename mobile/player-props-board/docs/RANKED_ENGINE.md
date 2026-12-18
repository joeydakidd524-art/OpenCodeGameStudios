# Ranked: 1v1 daily prop match

Competitive mode behind the 🏆 Ranked lens. One ticket per UTC day, one
blind prop pick per side, sudden-death streaks, global streak board.

Implemented in the app (this repo): `ranked*` functions in `www/index.html`.

## Rules

- **Ticket**: one match per UTC day (`rankedDayKey`, resets at 00:00 UTC).
- **Slate**: 3-5 props from the loaded board, one per player-market, biggest
  matchup sample first, line = vs-opponent median rounded to the half point.
- **Blind lock**: each side picks one prop and Over/Under. Neither pick is
  visible until both are locked (`rankedLockPick` reveals them together).
- **Resolution**: the pick is graded from the player's next stored game after
  the lock (same rule as the Oracle call book, `rankedActualFor`).

| Your pick | Rival pick | Result |
|---|---|---|
| hit | miss | **win** - streak +1 |
| miss | hit | **loss** - streak resets to 0 (sudden death) |
| hit | hit | draw - streak kept |
| miss | miss | draw - streak kept |
| void (push, DNP, postponed) | anything | draw - streak kept |

- **Board**: highest active streak first; ties go to the higher best streak,
  then the earliest timestamp (`rankedBoardTop`).

## Matchmaking & blind-lock

MVP (client, no live pool): the rival is a ghost matched to your bracket -
same streak, a pick from the same slate, revealed at lock. The board is
shared over the relay topic `congo-ranked-board-v1`, so streaks from other
devices appear on the global board.

**Implemented in the relay now** (`server/relay/ranked.js`, wired in
`server.js`): the queue, bracket expansion, pairing, frozen slate, blind
locks, reveal, result computation and streak persistence. The app talks to it
with `ranked_queue` and `ranked_pick` frames and shows `ranked_match`,
`ranked_reveal` and `ranked_over`. The relay grades both picks itself
(`grading.js`: ESPN scoreboard + boxscore, the same public feed the app
reads) and sends the verdict - clients no longer report their own results.
When no relay is configured or no rival appears within 20s, the ghost rival
steps in so the daily ticket is never wasted.

The relay protocol (V2 detail):

```
enqueue(ticket) -> Redis list per streak bracket: q:rk:<streak>
pop 30s:       -> try exact bracket
               -> after 30s expand to streak +/- 1
               -> after 90s expand to +/- 2, after 180s any bracket
pair:          -> SETNX lock rk:pair:<a>:<b>, assign match id, both get the
                  same slate snapshot (server-generated, one per day, stored)
lock:          -> each side POSTs {match, idx, dir, hash}; server stores the
                  first lock only; when both are in (or the timer expires) the
                  server broadcasts the reveal with both picks
```

Server keeps the slate and the picks - the client never decides its own line
or sees the rival's pick early. A slot that is not locked by the timer gets a
random pick (no free wins for idling).

## State machine

```
 idle ──has ticket──> slate_shown ──pick──> locked ──both games final──> resolved
   ^                                        │                              │
   │                                    timer/void                        │
   └──────────── ticket resets at UTC midnight ────  history ◄─────────────┘
```

Edge cases and how they are handled:

- **Asymmetric game times** (A finishes at 4 PM, B at 8 PM): the match stays
  `locked` until *both* picks are graded; each side's status shows
  `hit / miss / void / waiting`.
- **Postponed / DNP / push**: no actual value within the window (or the value
  equals the line) grades as `void`; any void makes the match a draw, so
  neither streak moves.
- **No game found**: still waiting; after 7 days the pick is voided.
- **Both sides miss**: draw, not a double loss.
- **Duplicate resolution**: the result is written once (`m.result`) and the
  match is saved before the board is published, so a re-render cannot double
  count a streak.
- **Sport switch**: grading needs the games of the sport the pick came from;
  opening another sport shows "waiting" until that board is loaded.
- **Clock**: the day key is UTC on the device; a manipulated device clock can
  burn its own ticket but never grants a second match with the same day key.

## Database schema (relay V2)

The app's local state is `pb_ranked_v1`:
`{streak, best, ticketDay, match, history[]}`. On the relay:

```sql
create table ranked_player (
  user_id      text primary key,
  streak       int not null default 0,
  best_streak  int not null default 0,
  reached_at   timestamptz,          -- when the current streak was reached (tie-break)
  difficulty   numeric not null default 0, -- cumulative implied odds (tie-break)
  updated_at   timestamptz not null default now()
);

create table ranked_slate (
  day          date primary key,
  sport        text not null,
  props        jsonb not null       -- [{player, market, line, odds}]
);

create table ranked_match (
  id           uuid primary key,
  day          date not null references ranked_slate(day),
  bracket      int not null,        -- streak at pairing time
  a_user       text not null references ranked_player(user_id),
  b_user       text not null references ranked_player(user_id),
  slate        jsonb not null,      -- snapshot, immutable
  a_pick       jsonb,              -- {idx, dir, locked_at}
  b_pick       jsonb,
  status       text not null default 'pending', -- pending|locked|resolved|void
  result       text,               -- a_win|b_win|draw
  resolved_at  timestamptz,
  unique (day, a_user), unique (day, b_user)
);

create table ranked_pick_result (
  match_id   uuid references ranked_match(id) on delete cascade,
  user_id    text references ranked_player(user_id),
  prop_idx   int not null,
  dir        text not null,
  status     text not null default 'pending', -- pending|hit|miss|void
  actual     numeric,
  primary key (match_id, user_id)
);

create index ranked_player_streak_idx on ranked_player (streak desc, best_streak desc, reached_at);
```

## Anti-cheat & integrity

- **Win trading / burner accounts**: one ticket per account per day
  (server-enforced unique index), matchmaking pairs by streak not by choice,
  and repeated pairings between the same two devices are rejected. Streaks
  only count if the account has a verified Play install and the match was
  server-generated.
- **Odds sniping**: the slate is frozen server-side at a daily timestamp and
  the line is stored in the match snapshot - the client cannot pick a line
  that moved after the lock.
- **Last-second injury exploitation**: a pick locks with the server clock;
  lines update only between slates. If a player is ruled out after the lock,
  the pick grades `void` (draw), never a free win.
- **Replay / duplicate messages**: idempotency keys on every publish, and the
  relay dedupes by them.
- **Grading authority**: relay matches are graded server-side from the
  sports feed (`grading.js`), never from a client claim, so a tampered app
  cannot report a win. The ghost fallback (no rival in 20s) is still graded
  on-device and is therefore cosmetic - it never touches the relay
  leaderboard.
- **Slate integrity**: the slate snapshot is frozen in the match when pairing
  happens; the client submits only an index and a side.
