'use strict';
const test = require('node:test');
const assert = require('node:assert');
const g = require('./grading');

test('stat resolution: plain, grouped and composite markets', () => {
  const stats = { PTS: 24, REB: 9, AST: 5, BLK: 2, STL: 1, 'passing:YDS': 287 };
  assert.equal(g.statValue(stats, { stat: 'PTS' }), 24);
  assert.equal(g.statValue(stats, { stat: 'passing:YDS' }), 287);
  assert.equal(g.statValue(stats, { parts: ['PTS', 'REB', 'AST'] }), 38);
  assert.equal(g.statValue(stats, { parts: ['PTS', 'MISSING'] }), null);
  assert.equal(g.statValue(stats, { stat: 'NOPE' }), null);
  assert.equal(g.statValue(null, { stat: 'PTS' }), null);
});

test('only completed games after the lock count', () => {
  const now = Date.UTC(2026, 11, 18, 12);
  const games = [
    { id: 'past', date: new Date(now - 86400000).toISOString(), completed: true },
    { id: 'live', date: new Date(now + 3600000).toISOString(), completed: false },
    { id: 'next', date: new Date(now + 7200000).toISOString(), completed: true },
    { id: 'later', date: new Date(now + 5 * 86400000).toISOString(), completed: true },
  ];
  assert.equal(g.findGameAfter(games, now).id, 'next');
  assert.equal(g.findGameAfter(games, now + 8 * 86400000), null); // outside the window
  assert.equal(g.findGameAfter([], now), null);
});

test('grading follows the over/under line', () => {
  const over = { line: 20.5, dir: 'over' };
  const under = { line: 20.5, dir: 'under' };
  assert.equal(g.gradePick(over, 24), 'hit');
  assert.equal(g.gradePick(over, 18), 'miss');
  assert.equal(g.gradePick(under, 18), 'hit');
  assert.equal(g.gradePick(under, 24), 'miss');
  assert.equal(g.gradePick(over, 20.5), 'void'); // exact line is a push
  assert.equal(g.gradePick(over, null), 'void');
  assert.equal(g.gradePick({ line: 'x', dir: 'over' }, 5), 'void');
});

test('ESPN boxscore parsing', () => {
  const stats = g.statsFromKeys('passing', ['ATT', 'YDS'], ['32', '287']);
  assert.equal(stats['passing:YDS'], 287);
  assert.equal(stats.ATT, 32);
  const players = [{ statistics: [{ name: 'passing', keys: ['ATT', 'YDS'], athletes: [{ athlete: { displayName: 'Patrick Mahomes' }, stats: ['32', '287'] }] }] }];
  const found = g.findPlayer(players, 'patrick  mahomes');
  assert.equal(found.stats['passing:YDS'], 287);
  assert.equal(g.findPlayer(players, 'Nobody'), null);
});
