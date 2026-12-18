'use strict';
/**
 * CONGO relay server - WebSocket fan-out + HTTP publish + offline queue.
 *
 * Reference implementation for deployment (Node 20+, `ws`, `ioredis`, `pg`).
 * The pure logic lives in core.js and is unit tested; this file only wires it
 * to sockets, Redis and Postgres.
 *
 *   POST /publish        publish a message (Authorization: Bearer <token>)
 *   GET  /ws?topics=a,b  subscribe; drains the offline queue on connect
 *
 * Environment:
 *   PORT, REDIS_URL, DATABASE_URL, RELAY_TOKEN
 *   MODERATION_URL     optional AI classifier (POST {text} -> {score})
 *   ALLOWED_LINKS      comma-separated trusted link prefixes
 */

const http = require('node:http');
const crypto = require('node:crypto');
const { WebSocketServer } = require('ws');
const Redis = require('ioredis');
const { Pool } = require('pg');
const core = require('./core');

const PORT = Number(process.env.PORT || 8787);
const RELAY_TOKEN = process.env.RELAY_TOKEN || '';
const MODERATION_URL = process.env.MODERATION_URL || '';
const ALLOWED_LINKS = (process.env.ALLOWED_LINKS || '').split(',').filter(Boolean);
const QUEUE_CAP = 200;

const redis = new Redis(process.env.REDIS_URL || 'redis://127.0.0.1:6379');
const pub = redis.duplicate();
const sub = redis.duplicate();
const db = new Pool({ connectionString: process.env.DATABASE_URL });

const firstTime = core.createDeduper(20000);
const sockets = new Map(); // topic -> Set<ws>
const policy = { maxLen: 500, allowedLinkPrefixes: ALLOWED_LINKS };

/* ---------------- moderation ---------------- */
async function aiScore(text) {
  if (!MODERATION_URL) return 0;
  try {
    const r = await fetch(MODERATION_URL, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ text }) });
    return r.ok ? Number((await r.json()).score) || 0 : 0;
  } catch (e) { return 0; } // fail open: a classifier outage must not stop chat
}

async function screen(msg) {
  const cheap = core.moderate({ text: msg.text }, policy);
  if (cheap.action !== 'allow') return cheap;
  const score = await aiScore(msg.text);
  if (score >= 0.9) return { action: 'block', reason: 'ai_toxic', score };
  if (score >= 0.6) return { action: 'flag', reason: 'ai_review', score };
  return { action: 'allow', reason: '', score };
}

/* ---------------- persistence ---------------- */
async function storeMessage(msg, priority) {
  const q = `insert into message (client_id, thread_id, sender_id, kind, body, meta, priority)
             values ($1, $2, $3, $4, $5, $6, $7)
             on conflict (thread_id, sender_id, client_id) do nothing
             returning id`;
  const meta = JSON.stringify({ replyTo: msg.replyTo || null, dev: msg.device || '' });
  const r = await db.query(q, [core.messageKey(msg), msg.topic, msg.device || 'anon', msg.kind, msg.text, meta, priority]);
  return r.rows[0] ? String(r.rows[0].id) : null;
}

async function recordModeration(msg, verdict) {
  if (verdict.action === 'allow') return;
  await db.query('insert into moderation_event (sender_id, action, reason, score) values ($1,$2,$3,$4)',
    [msg.device || 'anon', verdict.action, verdict.reason, verdict.score || null]);
}

/* ---------------- fan-out ---------------- */
function send(ws, obj) {
  if (ws.readyState === 1) ws.send(JSON.stringify(obj));
}

function broadcast(topic, frame) {
  const set = sockets.get(topic);
  if (!set) return 0;
  let n = 0;
  for (const ws of set) { send(ws, frame); n++; }
  return n;
}

async function deliver(topic, frame) {
  const receivers = broadcast(topic, frame);
  if (receivers === 0) {
    /* Nobody listening: queue for offline users, oldest dropped at the cap. */
    const key = 'q:' + topic;
    await redis.lpush(key, JSON.stringify(frame));
    await redis.ltrim(key, 0, QUEUE_CAP - 1);
  }
  return receivers;
}

async function drainQueue(ws, topic) {
  const key = 'q:' + topic;
  const raw = await redis.lrange(key, 0, -1);
  if (!raw.length) return;
  const batch = raw.map(s => { try { return JSON.parse(s); } catch (e) { return null; } }).filter(Boolean);
  for (const item of core.drainOrder(batch)) send(ws, item);
  await redis.del(key);
}

/* ---------------- HTTP ---------------- */
function authorized(req) {
  const h = String(req.headers.authorization || '');
  return RELAY_TOKEN && crypto.timingSafeEqual(Buffer.from(h), Buffer.from('Bearer ' + RELAY_TOKEN).slice(0, h.length)) && h.length === ('Bearer ' + RELAY_TOKEN).length;
}

const server = http.createServer((req, res) => {
  if (req.method === 'POST' && req.url === '/publish') {
    if (!authorized(req)) { res.writeHead(401).end(); return; }
    let body = '';
    req.on('data', c => { body += c; if (body.length > 64 * 1024) req.destroy(); });
    req.on('end', async () => {
      try {
        const msg = core.parseFrame(JSON.stringify({ type: 'publish', ...JSON.parse(body || '{}') }));
        if (!msg) { res.writeHead(400).end(); return; }
        if (!firstTime(core.messageKey(msg))) { res.writeHead(200, { 'content-type': 'application/json' }).end('{"duplicate":true}'); return; }
        const verdict = await screen(msg);
        await recordModeration(msg, verdict);
        if (verdict.action === 'block') { res.writeHead(200, { 'content-type': 'application/json' }).end('{"blocked":true}'); return; }
        const priority = core.priorityOf(msg);
        const id = await storeMessage(msg, priority);
        const frame = { type: 'message', id, topic: msg.topic, text: msg.text, kind: msg.kind, priority, ts: msg.ts, from: msg.device || '' };
        const receivers = await deliver(msg.topic, frame);
        res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify({ id, receivers }));
      } catch (e) { res.writeHead(500).end(); }
    });
    return;
  }
  res.writeHead(404).end();
});

/* ---------------- WebSocket ---------------- */
const wss = new WebSocketServer({ noServer: true });

server.on('upgrade', (req, sock, head) => {
  const url = new URL(req.url, 'http://localhost');
  if (url.pathname !== '/ws') { sock.destroy(); return; }
  if (!authorized(req) && url.searchParams.get('token') !== RELAY_TOKEN) { sock.destroy(); return; }
  wss.handleUpgrade(req, sock, head, ws => {
    ws.topics = new Set((url.searchParams.get('topics') || '').split(',').filter(Boolean).slice(0, 20));
    for (const t of ws.topics) {
      if (!sockets.has(t)) sockets.set(t, new Set());
      sockets.get(t).add(ws);
      drainQueue(ws, t).catch(() => {});
    }
    ws.on('message', raw => onFrame(ws, raw));
    ws.on('close', () => { for (const t of ws.topics || []) { const s = sockets.get(t); if (s) { s.delete(ws); if (!s.size) sockets.delete(t); } } });
  });
});

async function onFrame(ws, raw) {
  const f = core.parseFrame(raw.toString());
  if (!f) return;
  if (f.type === 'subscribe') {
    for (const t of f.topics) { ws.topics.add(t); if (!sockets.has(t)) sockets.set(t, new Set()); sockets.get(t).add(ws); drainQueue(ws, t).catch(() => {}); }
    return;
  }
  if (f.type === 'typing' && f.topic) {
    await redis.set('typing:' + f.topic + ':' + (ws.device || 'x'), '1', 'EX', 4);
    broadcast(f.topic, { type: 'typing', topic: f.topic, ts: f.ts });
    return;
  }
  if (f.type === 'ack') {
    await db.query(`update delivery_state set state = $1, updated_at = now()
                    where message_id = $2 and state <> 'read'
                      and (case state when 'sent' then 0 when 'delivered' then 1 else 2 end) <
                          (case $1 when 'sent' then 0 when 'delivered' then 1 else 2 end)`,
      [f.state, f.id]);
    broadcast('ack:' + f.id, { type: 'ack', id: f.id, state: f.state });
  }
}
// Note: acks are matched to the sender through the ack:<id> topic, which the
// sender subscribes to when it publishes.

/* ---------------- lifecycle ---------------- */
server.listen(PORT, () => console.log('CONGO relay listening on ' + PORT));
process.on('SIGTERM', async () => { server.close(); await db.end(); redis.disconnect(); process.exit(0); });

module.exports = { server, wss };
