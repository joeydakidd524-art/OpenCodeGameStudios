'use strict';
/**
 * Server-side pick grading. The relay trusts only the sports feed, never a
 * client-reported result. Everything here is pure and unit tested
 * (grading.test.js); server.js does the network calls.
 */

/** Resolves a market to a value from a player's stats object. */
function statValue(stats, pick) {
  if (!stats || !pick) return null;
  if (Array.isArray(pick.parts) && pick.parts.length) {
    let sum = 0;
    for (const part of pick.parts) {
      const v = Number(stats[part]);
      if (!isFinite(v)) return null;
      sum += v;
    }
    return sum;
  }
  const key = String(pick.stat || pick.market || '');
  if (!key) return null;
  const v = Number(stats[key]);
  return isFinite(v) ? v : null;
}

/** First completed game strictly after the lock, within the window. */
function findGameAfter(games, ts, windowMs) {
  const win = windowMs || 10 * 86400000;
  let best = null;
  for (const g of games || []) {
    if (!g || g.completed === false) continue;
    const t = new Date(g.date || 0).getTime();
    if (!(t > ts) || t - ts > win) continue;
    if (!best || t < best.t) best = { t, game: g };
  }
  return best ? best.game : null;
}

/** hit / miss / void for one pick given the actual value. */
function gradePick(pick, actual) {
  if (!pick || actual == null || !isFinite(actual)) return 'void';
  const line = Number(pick.line);
  if (!isFinite(line)) return 'void';
  if (actual === line) return 'void';
  const hit = pick.dir === 'under' ? actual < line : actual > line;
  return hit ? 'hit' : 'miss';
}

/**
 * ESPN boxscores are parallel key/value arrays. Build the same stats object
 * shape the app uses: raw keys plus "group:key" for grouped categories.
 */
function statsFromKeys(groupName, keys, raw) {
  const out = {};
  (keys || []).forEach((k, i) => {
    const n = parseFloat(String(raw ? raw[i] : '').split('-')[0]);
    if (!isFinite(n)) return;
    out[k] = n;
    if (groupName) out[groupName + ':' + k] = n;
  });
  return out;
}

/** Finds a player's stats in an ESPN boxscore players array by display name. */
function findPlayer(boxscorePlayers, name) {
  const norm = s => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
  const want = norm(name);
  for (const team of boxscorePlayers || []) {
    for (const grp of (team && team.statistics) || []) {
      for (const p of (grp && grp.athletes) || []) {
        const nm = p && (p.athlete ? p.athlete.displayName : p.displayName);
        if (nm && norm(nm) === want) return { stats: statsFromKeys(grp.name || grp.type, grp.keys, p.stats) };
      }
    }
  }
  return null;
}

module.exports = { statValue, findGameAfter, gradePick, statsFromKeys, findPlayer };
