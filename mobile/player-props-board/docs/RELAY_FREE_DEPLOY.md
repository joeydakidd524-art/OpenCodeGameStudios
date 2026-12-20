# Deploying the relay for free

The relay (`server/relay`) runs with **zero external services** - only the
`ws` package - so it fits inside free hosting tiers. Two paths, both $0:

## Option A - Render free web service (no card needed)

Render's free web services need no credit card. Limits: the instance spins
down after ~15 minutes without traffic and cold-starts on the next request
(30-60s), so expect one slow message after quiet periods.

1. Push this repo to GitHub (already done).
2. render.com -> **New -> Web Service** -> connect the repo.
3. Settings:
   - **Root directory**: `mobile/player-props-board/server/relay`
   - **Runtime**: Node
   - **Build command**: `npm install`
   - **Start command**: `node server.js`
   - **Health check path**: `/healthz`
4. Environment variables:
   - `RELAY_TOKEN` = a long random string (e.g. `openssl rand -hex 24`)
   - optional: `ALLOWED_LINKS` = comma separated trusted link prefixes
5. Deploy, then note the URL, e.g. `https://amgpickz-relay.onrender.com`.

## Option B - Fly.io Free plan (card required, always on)

The Free plan includes $5 of monthly usage; one `shared-cpu-1x` 256 MB
Machine costs about $2.19/month, so the relay fits with no charge. A credit
card is required to unlock the $5.

```sh
cd mobile/player-props-board/server/relay
fly launch --no-deploy --name amgpickz-relay
fly deploy --ha=false
fly secrets set RELAY_TOKEN=$(openssl rand -hex 24)
```

## Optional: durable storage (still free)

Lite mode keeps the offline queue in memory and history is not persisted.
For durability, attach free managed stores and restart - no code change:

| Store | Free tier | Env var |
|---|---|---|
| Neon Postgres | 1 GB, no expiry | `DATABASE_URL` |
| Upstash Redis | 250 MB, ~500K commands/month | `REDIS_URL` |

With `DATABASE_URL`, run the schema once:
`psql "$DATABASE_URL" -f server/relay/schema.sql`

The relay reports its mode at `/healthz` (`{"ok":true,"mode":"lite"|"full"}`).

## Point the app at it (no rebuild)

In the app's console (or a one-off code snippet) set:

```js
localStorage.pb_relay_base = "https://amgpickz-relay.onrender.com";
localStorage.pb_relay_token = "<the RELAY_TOKEN>";
```

From then on chat and inbox traffic uses the relay; removing
`pb_relay_base` switches straight back to ntfy. Everything else - retries,
dedupe, priority, the offline queue - already works with either transport.

## Notes

- Lite mode is a single instance: the in-memory queue is lost on restart.
  That is the trade-off for a card-free deployment; add Redis/Postgres when
  it matters.
- Keep `RELAY_TOKEN` secret - anyone with it can publish and subscribe.
- The AI moderation classifier is optional (`MODERATION_URL`); the cheap
  deterministic gate always runs.
