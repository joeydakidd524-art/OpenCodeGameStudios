'use strict';
/**
 * Ranked matchmaking - pure logic, no network and no database.
 *
 * The relay owns the queue, the pairing, the frozen slate and the blind
 * lock. Clients only submit a slate candidate when they enter the queue and
 * their pick once matched; the server decides the rest.
 */

const MAX_STREAK_GAP = 2;

/** Bracket for a streak, and the range it may search after waiting. */
function bracketRange(streak, waitedMs) {
  const s = Math.max(0, streak | 0);
  const w = Math.max(0, waitedMs | 0);
  if (w < 30000) return [s, s];
  if (w < 90000) return [Math.max(0, s - 1), s + 1];
  if (w < 180000) return [Math.max(0, s - MAX_STREAK_GAP), s + MAX_STREAK_GAP];
  return [0, Infinity];
}

/** True when either player's expanded range accepts the other's streak. */
function compatible(a, b, now) {
  const ra = bracketRange(a.streak, now - a.joinedAt);
  const rb = bracketRange(b.streak, now - b.joinedAt);
  return (b.streak >= ra[0] && b.streak <= ra[1]) || (a.streak >= rb[0] && a.streak <= rb[1]);
}

/**
 * Pairs the oldest waiting player with the closest compatible opponent.
 * Mutates nothing; returns the two queue entries or null.
 * @param {Array<{device:string, streak:number, joinedAt:number}>} queue
 */
function pairQueue(queue, now) {
  const q = [...(queue || [])].sort((a, b) => a.joinedAt - b.joinedAt);
  for (let i = 0; i < q.length; i++) {
    for (let j = i + 1; j < q.length; j++) {
      if (q[i].device === q[j].device) continue;
      if (compatible(q[i], q[j], now)) return [q[i], q[j]];
    }
  }
  return null;
}

/** A slate is valid when it has 3-5 unique player-market props with sane lines. */
function validateSlate(slate) {
  if (!Array.isArray(slate) || slate.length < 3 || slate.length > 5) return false;
  const seen = new Set();
  return slate.every(p => {
    if (!p || typeof p !== 'object') return false;
    const key = String(p.key || p.name + '|' + p.market);
    if (!p.name || !p.market || seen.has(key)) return false;
    seen.add(key);
    return isFinite(Number(p.line)) && Number(p.line) > 0;
  });
}

/** Same outcome table as the app (docs/RANKED_ENGINE.md). */
function resolveRanked(mine, theirs) {
  if (mine === 'void' || theirs === 'void') return 'draw';
  if (mine === 'hit' && theirs === 'miss') return 'win';
  if (mine === 'miss' && theirs === 'hit') return 'loss';
  return 'draw';
}

/** Applies a match result to a player record (streak, best, tie-break stamp). */
function applyStreak(player, result, now) {
  const p = player || {};
  if (result === 'win') {
    p.streak = (p.streak | 0) + 1;
    if (p.streak > (p.best | 0)) { p.best = p.streak; p.reachedAt = now; }
  } else if (result === 'loss') {
    p.streak = 0;
    p.reachedAt = now;
  }
  p.updatedAt = now;
  return p;
}

/** Board order: streak, then best, then earliest reach time. */
function boardTop(players, n) {
  return Object.values(players || {})
    .sort((a, b) => (b.streak - a.streak) || (b.best - a.best) || ((a.reachedAt || 0) - (b.reachedAt || 0)))
    .slice(0, n || 20)
    .map(p => ({ name: p.name || 'Fan', streak: p.streak | 0, best: p.best | 0 }));
}

module.exports = { bracketRange, compatible, pairQueue, validateSlate, resolveRanked, applyStreak, boardTop };
