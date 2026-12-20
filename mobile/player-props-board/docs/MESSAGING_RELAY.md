# Messaging Relay

How AMGPICKZ messages move today, and the target relay architecture.

## Today (in the app)

AMGPICKZ has no owned backend. The app uses the public ntfy pub/sub service
(`ntfy.envs.net`) as a relay:

- **Chat**: one topic per room. Outgoing messages are published with an HTTP
  POST; incoming ones arrive over a WebSocket, or by polling when the socket
  is down.
- **Trades / card shares**: one inbox topic per device, so a trade reaches a
  user even when both are not in the same room. Messages for offline users
  stay in the topic's history and are read on the next poll.
- **Local durability**: every thread is stored in `localStorage`
  (`pb_comments_v1`), capped at `CHAT_CAP`.

Upgrades implemented in the app (this repo):

- **Connection resilience**: WebSocket reconnect with exponential backoff and
  jitter (1s → 60s cap), attempt counter reset on open. The chat socket keeps
  retrying while the poll keeps the room alive instead of degrading to
  polling forever.
- **Idempotency**: envelope-level dedupe (bounded seen-set) so a reconnect or
  a poll running alongside the socket never processes the same message twice.
- **Priority**: trade, card-share and ack traffic is published with
  `Priority: high`, so the relay delivers it ahead of background traffic.
- **Offline send queue**: a failed publish is stored (`pb_publish_queue_v1`)
  and retried on reconnect / `online`, instead of being lost.
- **Moderation**: `isBlockedText` gates both sending and receiving; blocked
  links and spam are never rendered.

Limits of the current setup: the relay is shared infrastructure (rate limits,
no delivery guarantees), there is no true sent/delivered/read state, and
moderation and priority run only on the client, where a modified client can
bypass them.

## Target relay

Owned relay with authentication, an offline queue, moderation in the pipeline
and end-to-end receipts. Reference implementation lives in
`server/relay/` (`core.js` is pure and unit tested, `server.js` wires it to
WebSocket, Redis and Postgres, `schema.sql` is the database).

```mermaid
flowchart LR
    A[Sender app] -->|"publish: idempotency key, kind, priority"| B[Relay API / WebSocket]
    B --> C{Dedupe key seen?}
    C -->|yes| B2[200 duplicate]
    C -->|no| D[Moderation gate]
    D --> E[AI classifier optional]
    E -->|block| F[Drop + moderation_event]
    E -->|flag| G[Deliver, mark flagged]
    E -->|allow| H[(Postgres: message)]
    H --> I{Subscribers online?}
    I -->|yes| J[WebSocket fan-out]
    I -->|no| K[(Redis: offline queue per topic)]
    K -->|on connect, priority order| J
    J --> L[Receiver app]
    L -->|"ack: delivered / read"| M[(delivery_state)]
    M -->|ack topic| A
```

Sequence for one message:

```mermaid
sequenceDiagram
    participant S as Sender
    participant R as Relay (WS)
    participant Q as Redis queue
    participant AI as Moderation
    participant DB as Postgres
    participant C as Receiver
    S->>R: publish {id, topic, kind, text, ts}
    R->>R: dedupe by idempotency key
    R->>AI: cheap checks, then optional classifier
    AI-->>R: allow / flag / block
    R->>DB: insert message (unique thread+sender+client_id)
    alt receiver online
        R->>C: fan-out over WebSocket
    else receiver offline
        R->>Q: LPUSH (trimmed at cap)
    end
    C->>R: ack delivered
    R->>DB: delivery_state upsert (monotonic)
    R-->>S: ack on the ack topic
    C->>R: ack read
    R-->>S: read receipt
```

## Design rules

- **Postgres is the only source of truth** for messages and receipts;
  Redis holds only ephemeral state (presence, typing with TTL, the offline
  queue). Losing Redis loses no history.
- **Idempotency everywhere**: the sender's id plus a unique index
  (`thread_id, sender_id, client_id`) makes retries free.
- **Receipts are monotonic**: `sent → delivered → read`, never backwards
  (`nextState` in `core.js`).
- **Priority in the queue**: high (trades, alerts, mentions) drains before
  normal chat, before presence/typing.
- **Moderation fails open**: if the classifier is down, messages still flow;
  the cheap deterministic gate always runs.
- **Caps and TTLs**: 200 queued messages per topic, typing keys expire in 4s,
  message bodies have a retention job; moderation events outlive messages.

## Phased rollout

**MVP (now)**: client reliability upgrades above on the existing ntfy relay.
No infrastructure, ships with the web payload.

**V1**: deploy `server/relay` (one small VM or Fly.io), point chat + inbox
topics at it, keep localStorage as the local mirror. Add receipts UI for
trades first (they already have ids).

**V2**: moderation dashboard, push notifications for offline users, and
move the Oracle's data block behind the same authenticated relay so AI calls
share one rate-limited, cached path.
