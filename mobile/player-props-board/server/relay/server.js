'use strict';
/**
 * CONGO relay server - WebSocket fan-out + HTTP publish + offline queue.
 *
 * Runs in two modes:
 *   lite  - no REDIS_URL and no DATABASE_URL: in-memory queue and history.
 *           Only `ws` is needed, so it deploys on any free Node host.
 *   full  - REDIS_URL and/or DATABASE_URL set: durable queue in Redis and
 *           messages/receipts in Postgres (schema.sql).
 *
 * The pure logic lives in core.js and is unit tested; this file only wires it
 * to sockets and storage.
 *
 *   POST /publish        publish a payload (Authorization: Bearer <token>)
 *   GET  /ws?topics=a,b  subscribe; drains the offline queue on connect
 *   GET  /healthz
 *
 * Environment:
 *   PORT, RELAY_TOKEN (required outside localhost)
 *   REDIS_URL, DATABASE_URL   optional - enables durable mode
 *   MODERATION_URL           optional AI classifier (POST {text} -> {score})
 *   ALLOWED_LINKS            comma-separated trusted link prefixes
 */

const http = require('node:http');
const crypto = require('node:crypto');
const { WebSocketServer } = require('ws');
const core = require('./core');

const PORT = Number(process.env.PORT || 8787);
const RELAY_TOKEN = process.env.RELAY_TOKEN || '';
const MODERATION_URL = process.env.MODERATION_URL || '';
const ALLOWED_LINKS = (process.env.ALLOWED_LINKS || '').split(',').filter(Boolean);
const QUEUE_CAP = 200;

const Redis = process.env.REDIS_URL ? require('ioredis') : null;
const { Pool } = process.env.DATABASE_URL ? require('pg') : { Pool: null };
const redis = Redis ? new Redis(process.env.REDIS_URL) : null;
const db = Pool ? new Pool({ connectionString: process.env.DATABASE_URL }) : null;
const MODE = db || redis ? 'full' : 'lite';

const firstTime = core.createDeduper(20000);
const sockets = new Map(); // topic -> Set<ws>
const memQueues = new Map(); // topic -> [frame] (lite mode)
const memMessages = []; // {id, payload} (lite mode history)
let memSeq = 0;
const typing = new Map(); // topic -> Map<device, ts>
const policy = { maxLen: 500, allowedLinkPrefixes: ALLOWED_LINKS };

/* ---------------- storage adapters ---------------- */
async function queuePush(key, value) {
  if (redis) { await redis.lpush(key, value); await redis.ltrim(key, 0, QUEUE_CAP - 1); return; }
  const q = memQueues.get(key) || [];
  q.unshift(value);
  memQueues.set(key, q.slice(0, QUEUE_CAP));
}
async function queueDrain(key) {
  if (redis) { const raw = await redis.lrange(key, 0, -1); await redis.del(key); return raw; }
  const q = memQueues.get(key) || [];
  memQueues.delete(key);
  return q;
}
async function storeMessage(payload, priority) {
  if (db) {
    const q = `insert into message (client_id, thread_id, sender_id, kind, body, meta, priority)
               values ($1, $2, $3, $4, $5, $6, $7)
               on conflict (thread_id, sender_id, client_id) do nothing
               returning id`;
    const meta = JSON.stringify({ replyTo: payload.replyTo || null, dev: payload.device || '' });
    const r = await db.query(q, [core.messageKey(payload), payload.topic, payload.device || 'anon',
      payload.kind || 'msg', String(payload.text || JSON.stringify(payload)).slice(0, 2000), meta, priority]);
    return r.rows[0] ? String(r.rows[0].id) : null;
  }
  const id = 'm' + (++memSeq);
  memMessages.push({ id, payload });
  if (memMessages.length > 2000) memMessages.splice(0, memMessages.length - 2000);
  return id;
}
async function recordModeration(payload, verdict) {
  if (!db || verdict.action === 'allow') return;
  await db.query('insert into moderation_event (sender_id, action, reason, score) values ($1,$2,$3,$4)',
    [payload.device || 'anon', verdict.action, verdict.reason, verdict.score || null]);
}
async function recordAck(id, state) {
  if (!db) return;
  await db.query(`update delivery_state set state = $1, updated_at = now()
                  where message_id = $2 and state <> 'read'
                    and (case state when 'sent' then 0 when 'delivered' then 1 else 2 end) <
                        (case $1 when 'sent' then 0 when 'delivered' then 1 else 2 end)`, [state, id]);
}

/* ---------------- moderation ---------------- */
async function aiScore(text) {
  if (!MODERATION_URL) return 0;
  try {
    const r = await fetch(MODERATION_URL, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ text }) });
    return r.ok ? Number((await r.json()).score) || 0 : 0;
  } catch (e) { return 0; } // fail open: a classifier outage must not stop chat
}
async function screen(payload) {
  const text = String(payload.text || '');
  const cheap = core.moderate({ text }, policy);
  if (cheap.action !== 'allow') return cheap;
  const score = await aiScore(text);
  if (score >= 0.9) return { action: 'block', reason: 'ai_toxic', score };
  if (score >= 0.6) return { action: 'flag', reason: 'ai_review', score };
  return { action: 'allow', reason: '', score };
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
  if (receivers === 0) await queuePush('q:' + topic, JSON.stringify(frame));
  return receivers;
}
async function drainQueue(ws, topic) {
  const raw = await queueDrain('q:' + topic);
  if (!raw.length) return;
  const batch = raw.map(s => { try { return JSON.parse(s); } catch (e) { return null; } }).filter(Boolean);
  for (const item of core.drainOrder(batch)) send(ws, item);
}

/* ---------------- HTTP ---------------- */
function authorized(req) {
  const h = String(req.headers.authorization || '');
  const want = 'Bearer ' + RELAY_TOKEN;
  return RELAY_TOKEN && h.length === want.length && crypto.timingSafeEqual(Buffer.from(h), Buffer.from(want));
}

const server = http.createServer((req, res) => {
  if (req.url === '/healthz') { res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify({ ok: true, mode: MODE })); return; }
  if (req.method === 'POST' && req.url === '/publish') {
    if (!authorized(req)) { res.writeHead(401).end(); return; }
    let body = '';
    req.on('data', c => { body += c; if (body.length > 64 * 1024) req.destroy(); });
    req.on('end', async () => {
      try {
        const payload = JSON.parse(body || '{}');
        const msg = core.parseFrame(JSON.stringify({ type: 'publish', ...payload }));
        if (!msg) { res.writeHead(400).end(); return; }
        const key = core.messageKey(msg);
        if (!firstTime(key)) { res.writeHead(200, { 'content-type': 'application/json' }).end('{"duplicate":true}'); return; }
        const verdict = await screen(msg);
        await recordModeration(msg, verdict);
        if (verdict.action === 'block') { res.writeHead(200, { 'content-type': 'application/json' }).end('{"blocked":true}'); return; }
        const priority = core.priorityOf(msg);
        const storedId = await storeMessage(msg, priority);
        // ntfy-shaped envelope so the app's existing handlers work unchanged
        const frame = { id: storedId || key, event: 'message', priority,
          message: JSON.stringify({ ...payload, topic: msg.topic, ts: msg.ts }) };
        const receivers = await deliver(msg.topic, frame);
        res.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify({ id: frame.id, receivers }));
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
    ws.on('close', () => {
      for (const t of ws.topics || []) { const s = sockets.get(t); if (s) { s.delete(ws); if (!s.size) sockets.delete(t); } }
    });
  });
});

async function onFrame(ws, raw) {
  const f = core.parseFrame(raw.toString());
  if (!f) return;
  if (f.type === 'subscribe') {
    for (const t of f.topics) {
      ws.topics.add(t);
      if (!sockets.has(t)) sockets.set(t, new Set());
      sockets.get(t).add(ws);
      drainQueue(ws, t).catch(() => {});
    }
    return;
  }
  if (f.type === 'typing' && f.topic) {
    if (!typing.has(f.topic)) typing.set(f.topic, new Map());
    typing.get(f.topic).set(ws.device || 'x', f.ts);
    broadcast(f.topic, { id: 'ty' + f.ts, event: 'typing', message: JSON.stringify({ kind: 'typing', topic: f.topic, ts: f.ts }) });
    return;
  }
  if (f.type === 'ack') {
    await recordAck(f.id, f.state);
    broadcast('ack:' + f.id, { id: 'ack' + f.id, event: 'ack', message: JSON.stringify({ kind: 'ack', id: f.id, state: f.state }) });
  }
}

/* ---------------- lifecycle ---------------- */
server.listen(PORT, () => console.log('CONGO relay listening on ' + PORT + ' (' + MODE + ' mode)'));
process.on('SIGTERM', async () => { server.close(); if (db) await db.end(); if (redis) redis.disconnect(); process.exit(0); });

module.exports = { server, wss };
