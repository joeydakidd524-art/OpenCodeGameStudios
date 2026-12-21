/* Unit tests for the app's odds helpers in www/core.js.
 *
 * Run from mobile/nba-edge-board: node tests/core.test.js
 */
"use strict";
const assert = require("assert");
const core = require("../www/core.js");

let failures = 0;
function test(name, fn) {
  try {
    fn();
    console.log(`ok - ${name}`);
  } catch (err) {
    failures += 1;
    console.error(`FAIL - ${name}\n  ${err.message}`);
  }
}

test("american/decimal roundtrip", () => {
  for (const a of [-400, -165, -110, 100, 139, 250]) {
    assert.ok(Math.abs(core.decimalToAmerican(core.americanToDecimal(a)) - a) < 1e-6);
  }
});

test("devig sums to one and keeps the favorite", () => {
  const [home, away] = core.devigTwoWay(1 / 1.606, 1 / 2.39);
  assert.ok(Math.abs(home + away - 1) < 1e-12);
  assert.ok(home > away);
});

test("bookComparison: book at the sharp fair price has ~zero EV", () => {
  const cmp = core.bookComparison(-165, 139, -165, 139);
  // At the sharp book's own vigged price both sides are -EV by the vig share.
  assert.ok(cmp.sides.every((s) => s.ev < 0 && s.ev > -0.06));
  const fairHomeMl = core.decimalToAmerican(1 / cmp.sharpHome);
  const fair = core.bookComparison(-165, 139, fairHomeMl, core.decimalToAmerican(1 / cmp.sharpAway));
  assert.ok(Math.abs(fair.sides[0].ev) < 1e-9);
  assert.ok(Math.abs(fair.sides[1].ev) < 1e-9);
  assert.ok(Math.abs(cmp.sharpHome - 0.598) < 0.01);
});

test("bookComparison: better book price on home is +EV", () => {
  const cmp = core.bookComparison(-165, 139, -140, 120);
  const home = cmp.sides.find((s) => s.side === "home");
  assert.ok(home.ev > 0, `expected positive EV, got ${home.ev}`);
  assert.strictEqual(cmp.best.side, "home");
});

test("bookComparison: worse book prices are all -EV", () => {
  const cmp = core.bookComparison(-165, 139, -200, 120);
  assert.ok(cmp.sides.every((s) => s.ev < 0));
});

test("bookComparison: missing line returns null", () => {
  assert.strictEqual(core.bookComparison(-165, 139, null, 100), null);
});

test("evaluate: best side has the larger edge with positive price EV", () => {
  const res = core.evaluate(0.6, 100, 100);
  assert.strictEqual(res.best.side, "home");
  assert.ok(Math.abs(res.best.edge - 0.1) < 1e-9);
  assert.ok(res.best.ev > 0);
});

test("bookComparison: fair override replaces the de-vig", () => {
  const base = core.bookComparison(-165, 139, -140, 120);
  const overridden = core.bookComparison(-165, 139, -140, 120, { home: 0.5, away: 0.5 });
  assert.notStrictEqual(base.sides[0].ev, overridden.sides[0].ev);
  assert.ok(Math.abs(overridden.sides[0].ev - (0.5 * (core.americanToDecimal(-140) - 1) - 0.5)) < 1e-12);
});

test("bestPrices: picks the highest payout per side", () => {
  const books = [
    { name: "A", homeMl: -165, awayMl: 139 },
    { name: "B", homeMl: -150, awayMl: 130 },
    { name: "C", homeMl: -170, awayMl: 150 },
  ];
  const best = core.bestPrices(books);
  assert.strictEqual(best.home.book, "B");
  assert.strictEqual(best.home.ml, -150);
  assert.strictEqual(best.away.book, "C");
  assert.strictEqual(best.away.ml, 150);
  assert.strictEqual(core.bestPrices([]), null);
});

test("consensusFair: averages de-vigged books and sums to one", () => {
  const books = [
    { name: "A", homeMl: -165, awayMl: 139 },
    { name: "B", homeMl: -150, awayMl: 130 },
  ];
  const c = core.consensusFair(books);
  assert.strictEqual(c.books, 2);
  assert.ok(Math.abs(c.home + c.away - 1) < 1e-9);
  assert.ok(c.home > c.away);
  assert.strictEqual(core.consensusFair([{ name: "X", homeMl: null, awayMl: 100 }]), null);
});

test("teamKey: matches teams across sources by mascot", () => {
  assert.strictEqual(core.teamKey("Phoenix Suns"), "suns");
  assert.strictEqual(core.teamKey("Los Angeles Clippers"), "clippers");
  assert.strictEqual(core.teamKey("  Portland Trail Blazers "), "blazers");
  assert.strictEqual(core.teamKey(""), "");
});

if (failures) {
  console.error(`${failures} test(s) failed`);
  process.exit(1);
}
console.log("all core tests passed");
