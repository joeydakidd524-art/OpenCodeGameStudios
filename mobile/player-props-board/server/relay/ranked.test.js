'use strict';
const test = require('node:test');
const assert = require('node:assert');
const rk = require('./ranked');

test('brackets expand with wait time', () => {
  assert.deepEqual(rk.bracketRange(3, 0), [3, 3]);
  assert.deepEqual(rk.bracketRange(3, 31000), [2, 4]);
  assert.deepEqual(rk.bracketRange(3, 91000), [1, 5]);
  assert.deepEqual(rk.bracketRange(3, 181000), [0, Infinity]);
  assert.deepEqual(rk.bracketRange(0, 31000), [0, 1]);
});

test('pairing prefers exact streaks, then expands', () => {
  const now = 1000000;
  const q = [
    { device: 'a', streak: 3, joinedAt: now - 10000 },
    { device: 'b', streak: 5, joinedAt: now - 5000 },
    { device: 'c', streak: 3, joinedAt: now - 1000 },
  ];
  const pair = rk.pairQueue(q, now);
  assert.deepEqual(pair.map(x => x.device), ['a', 'c']); // exact bracket first
});

test('no pair before brackets overlap', () => {
  const now = 1000000;
  const q = [
    { device: 'a', streak: 10, joinedAt: now - 1000 },
    { device: 'b', streak: 0, joinedAt: now - 1000 },
  ];
  assert.equal(rk.pairQueue(q, now), null);
  // after 30s the 10-streak player searches 9..11, still no overlap with 0
  assert.equal(rk.pairQueue(q, now + 31000), null);
  // after the 3 minute expansion everyone matches everyone
  assert.ok(rk.pairQueue(q, now + 181000));
});

test('a device never matches itself', () => {
  const now = 1000000;
  const q = [
    { device: 'a', streak: 1, joinedAt: now - 1000 },
    { device: 'a', streak: 1, joinedAt: now - 2000 },
  ];
  assert.equal(rk.pairQueue(q, now), null);
});

test('slate validation', () => {
  const ok = [
    { key: 'a|pts', name: 'A', market: 'pts', line: 20.5 },
    { key: 'b|reb', name: 'B', market: 'reb', line: 8 },
    { key: 'c|ast', name: 'C', market: 'ast', line: 5 },
  ];
  assert.equal(rk.validateSlate(ok), true);
  assert.equal(rk.validateSlate(ok.slice(0, 2)), false); // too short
  assert.equal(rk.validateSlate([...ok, ...ok]), false); // duplicate keys
  assert.equal(rk.validateSlate([...ok, { key: 'd', name: 'D', market: 'x', line: -1 }]), false);
  assert.equal(rk.validateSlate([...ok, ok[0], { key: 'z', name: 'Z', market: 'z', line: 1 }]), false); // >5
});

test('outcome table', () => {
  assert.equal(rk.resolveRanked('hit', 'miss'), 'win');
  assert.equal(rk.resolveRanked('miss', 'hit'), 'loss');
  assert.equal(rk.resolveRanked('hit', 'hit'), 'draw');
  assert.equal(rk.resolveRanked('miss', 'miss'), 'draw');
  assert.equal(rk.resolveRanked('void', 'hit'), 'draw');
});

test('streaks: win builds, loss resets, draw keeps', () => {
  let p = { streak: 0, best: 0 };
  rk.applyStreak(p, 'win', 1); rk.applyStreak(p, 'win', 2);
  assert.equal(p.streak, 2); assert.equal(p.best, 2); assert.equal(p.reachedAt, 2);
  rk.applyStreak(p, 'draw', 3);
  assert.equal(p.streak, 2);
  const reached = p.reachedAt;
  rk.applyStreak(p, 'loss', 4);
  assert.equal(p.streak, 0); assert.equal(p.best, 2); assert.equal(p.reachedAt, 4);
});

test('board tie-breakers', () => {
  const players = {
    a: { name: 'A', streak: 5, best: 5, reachedAt: 200 },
    b: { name: 'B', streak: 5, best: 7, reachedAt: 300 },
    c: { name: 'C', streak: 5, best: 5, reachedAt: 100 },
    d: { name: 'D', streak: 1, best: 9, reachedAt: 1 },
  };
  assert.deepEqual(rk.boardTop(players).map(x => x.name), ['B', 'C', 'A', 'D']);
});
