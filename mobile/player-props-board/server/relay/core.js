'use strict';
/**
 * CONGO relay core - pure logic, no network and no database.
 *
 * Everything in this file is deterministic and unit tested (core.test.js):
 * idempotency keys, priority, the offline queue ordering, moderation gates
 * and the ack state machine. The server (server.js) only wires these to
 * sockets, Redis and Postgres.
 */

/** Delivery states a message can move through, in order. */
const STATES = ['sent', 'delivered', 'read'];
const STATE_RANK = { sent: 0, delivered: 1, read: 2 };

/**
 * Advances a delivery state, never moving backwards.
 * @returns {string|null} the next state, or null if nothing changed.
 */
function nextState(current, incoming) {
  if (!STATES.includes(incoming)) return null;
  const cur = STATE_RANK[current];
  if (cur != null && STATE_RANK[incoming] <= cur) return null;
  return incoming;
}

/**
 * Stable idempotency key for a message. Prefers the sender's id; falls back
 * to a hash of the identifying fields so a retried publish is never
 * delivered twice.
 */
function messageKey(msg) {
  if (msg && msg.id) return String(msg.id).slice(0, 64);
  const s = JSON.stringify([msg && msg.topic, msg && msg.from, msg && msg.ts, msg && msg.text]);
  let h = 5381;
  for (let i = 0; i < s.length; i++) h = ((h * 33) ^ s.charCodeAt(i)) >>> 0;
  return 'h' + h.toString(36);
}

/** Bounded LRU-ish seen set; old ids are evicted in one sweep at the cap. */
function createDeduper(limit = 10000) {
  const seen = new Map();
  return function firstTime(id) {
    if (!id) return true;
    if (seen.has(id)) return false;
    seen.set(id, Date.now());
    if (seen.size > limit) {
      for (const k of [...seen.keys()].slice(0, limit >> 1)) seen.delete(k);
    }
    return true;
  };
}

const PRIORITY = { high: 2, normal: 1, low: 0 };

/** Live-event traffic must jump ahead of presence and background updates. */
function priorityOf(msg) {
  const k = msg && msg.kind;
  if (k === 'trade' || k === 'cardshare' || k === 'ack' || k === 'mention' || k === 'alert') return 'high';
  if (k === 'presence' || k === 'typing') return 'low';
  return 'normal';
}

/**
 * Inserts a queued item in delivery order: high priority first, then oldest
 * first within a priority. Used for both the Redis-backed offline queue and
 * the in-process backlog.
 */
function enqueueOrdered(queue, item) {
  const pri = PRIORITY[item.priority || 'normal'];
  let i = 0;
  while (i < queue.length) {
    const other = queue[i];
    const op = PRIORITY[other.priority || 'normal'];
    if (op < pri || (op === pri && other.ts > item.ts)) break;
    i++;
  }
  queue.splice(i, 0, item);
  return queue;
}

/** Sorts a batch coming out of the queue the same way enqueueOrdered does. */
function drainOrder(batch) {
  return [...batch].sort((a, b) =>
    (PRIORITY[b.priority || 'normal'] - PRIORITY[a.priority || 'normal']) || (a.ts - b.ts));
}

/**
 * Cheap deterministic moderation gate. Runs before any AI classifier, so the
 * expensive model only sees messages that pass the cheap checks.
 * @returns {{action: 'allow'|'flag'|'block', reason: string}}
 */
function moderate(msg, policy = {}) {
  const text = String((msg && msg.text) || '');
  const maxLen = policy.maxLen || 500;
  if (text.length > maxLen) return { action: 'block', reason: 'too_long' };
  const links = text.match(/https?:\/\/\S+/gi) || [];
  const allowed = policy.allowedLinkPrefixes || [];
  if (links.some(l => !allowed.some(p => l.startsWith(p)))) return { action: 'block', reason: 'untrusted_link' };
  if (/(.)\1{14,}/.test(text)) return { action: 'flag', reason: 'spam_repeat' };
  const lower = text.toLowerCase();
  const words = policy.blockedWords || [];
  if (words.some(w => w && lower.includes(String(w).toLowerCase()))) return { action: 'block', reason: 'blocked_word' };
  return { action: 'allow', reason: '' };
}

/** Validates an inbound frame from a client socket. */
function parseFrame(raw) {
  let f;
  try { f = JSON.parse(raw); } catch (e) { return null; }
  if (!f || typeof f !== 'object') return null;
  const type = String(f.type || '');
  if (type === 'publish') {
    if (!f.topic || typeof f.text !== 'string') return null;
    return { type, topic: String(f.topic).slice(0, 120), id: f.id ? String(f.id).slice(0, 64) : '',
      text: f.text.slice(0, 2000), kind: String(f.kind || 'msg').slice(0, 16), ts: Number(f.ts) || Date.now(),
      device: f.device ? String(f.device).slice(0, 80) : '',
      payload: (f.payload && typeof f.payload === 'object') ? f.payload : null };
  }
  if (type === 'ack') {
    if (!f.id) return null;
    return { type, id: String(f.id).slice(0, 64), state: String(f.state || ''), ts: Date.now() };
  }
  if (type === 'subscribe') return { type, topics: Array.isArray(f.topics) ? f.topics.map(t => String(t).slice(0, 120)).slice(0, 20) : [] };
  if (type === 'typing') return { type, topic: String(f.topic || '').slice(0, 120), ts: Date.now() };
  if (type === 'ranked_queue') {
    return { type, streak: Math.max(0, f.streak | 0), name: String(f.name || 'Fan').slice(0, 24),
      slate: Array.isArray(f.slate) ? f.slate.slice(0, 5) : [] };
  }
  if (type === 'ranked_pick') {
    return { type, matchId: String(f.matchId || '').slice(0, 40), idx: Math.max(0, Math.min(4, f.idx | 0)),
      dir: f.dir === 'under' ? 'under' : 'over' };
  }
  if (type === 'ranked_result') {
    return { type, matchId: String(f.matchId || '').slice(0, 40), status: ['hit', 'miss', 'void'].includes(f.status) ? f.status : '' };
  }
  if (type === 'ranked_board') return { type };
  return null;
}

module.exports = { STATES, nextState, messageKey, createDeduper, priorityOf, PRIORITY,
  enqueueOrdered, drainOrder, moderate, parseFrame };
