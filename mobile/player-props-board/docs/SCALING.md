# Scaling notes (chat + app at large concurrency)

## Architecture today
- **Sports data** comes from ESPN’s public CDN-backed APIs with client-side caches
  (boards 6h, rosters 12h, streams 5min). This scales to arbitrary user counts —
  ESPN absorbs read fan-out; per-client fetch pools are bounded.
- **Chat** uses the public ntfy.sh relay, one topic per sport room
  (`amgpickz-{sport}-room-v1`), WebSocket subscribe with a 25s polling fallback.
  There is no AMGPICKZ server to saturate.

## Client-side hardening (build 195)
- Remote messages are **drained in batches of 25** (≈500/sec max ingest processing)
  from a queue capped at 1,000 (oldest dropped) — bursts can’t backlog unboundedly
- **Renders coalesce** to at most one per animation frame; DOM rebuild is capped
  because threads are capped at **50 messages per room** on device
- **localStorage saves debounce to 800ms** during bursts (flushed on chat close)
- **Viewer-count DOM updates throttle to 1/sec** under presence floods
- **Presence heartbeats jitter (15–25s)** so thousands of clients don’t synchronize
- **Poll fallback caps backlog processing at 300 lines** per poll
- **Autoscroll only follows when already near the bottom**, so reading history
  isn’t fought by incoming volume
- All ingest payloads are size-clipped (text 500 chars, names 24, ids 40) and
  malformed payloads are dropped inside per-message try/catch

## Honest limits (read before marketing “100k concurrent”)
The phone/client side is bounded and will not crash from volume: worst case it
drops oldest queued messages and keeps the newest 50 per room. The **public
ntfy.sh relay is the ceiling** — at very large concurrent chat volume the free
public instance rate-limits/delays delivery for everyone, and every client
receives every message in its room (fan-out bandwidth). Rooms are already sharded
by sport (8 rooms), which helps.

## Path to true 100k concurrent chat (when revenue justifies it)
1. Self-host ntfy on a small VPS (per-user cost is tiny; eliminates public-instance
   rate limits) and point `chatTopic`/base URL at it — client changes are a constant.
2. Or move chat to a managed fan-out service (e.g. Ably/Pusher/Supabase Realtime)
   with the same client queue/render discipline retained.
3. Keep presence on the existing heartbeat model (distinct-device sliding window);
   at six-figure concurrency, move presence counting server-side.
