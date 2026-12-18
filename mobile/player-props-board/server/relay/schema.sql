-- CONGO relay schema (PostgreSQL 15+)
-- Only durable facts live here. Ephemeral state (typing, presence, the
-- offline queue) lives in Redis; see docs/MESSAGING_RELAY.md.

create table if not exists relay_user (
  id            text primary key,            -- device id / account id from the app
  display_name  text not null default 'Fan',
  created_at    timestamptz not null default now(),
  last_seen_at  timestamptz
);

create table if not exists thread (
  id          text primary key,              -- chat room / trade room key
  kind        text not null default 'room',  -- room | trade | inbox
  created_at  timestamptz not null default now()
);

create table if not exists message (
  id            bigserial primary key,
  client_id     text not null,               -- sender-generated idempotency key
  thread_id     text not null references thread(id) on delete cascade,
  sender_id     text not null references relay_user(id),
  kind          text not null default 'msg',
  body          text not null,
  meta          jsonb not null default '{}'::jsonb,
  priority      text not null default 'normal' check (priority in ('high','normal','low')),
  sent_at       timestamptz not null default now(),
  -- One row per sender id, no matter how often a flaky client retries.
  unique (thread_id, sender_id, client_id)
);

create index if not exists message_thread_time_idx on message (thread_id, sent_at desc);

create table if not exists delivery_state (
  message_id  bigint not null references message(id) on delete cascade,
  user_id     text not null references relay_user(id) on delete cascade,
  state       text not null default 'sent' check (state in ('sent','delivered','read')),
  updated_at  timestamptz not null default now(),
  primary key (message_id, user_id)
);

create index if not exists delivery_state_user_idx on delivery_state (user_id, state);

create table if not exists moderation_event (
  id          bigserial primary key,
  message_id  bigint references message(id) on delete set null,
  sender_id   text,
  action      text not null,                 -- allow | flag | block
  reason      text not null default '',
  score       real,
  created_at  timestamptz not null default now()
);

create index if not exists moderation_event_time_idx on moderation_event (created_at desc);

-- Retention: message bodies are pruned by a scheduled job; delivery rows
-- cascade. Keep moderation events longer than messages (audit trail).

-- Ranked matchmaking (see docs/RANKED_ENGINE.md for the full V2 schema)
create table if not exists ranked_player (
  user_id      text primary key,
  streak       int not null default 0,
  best_streak  int not null default 0,
  reached_at   timestamptz,
  difficulty   numeric not null default 0,
  updated_at   timestamptz not null default now()
);
create index if not exists ranked_player_streak_idx on ranked_player (streak desc, best_streak desc, reached_at);
