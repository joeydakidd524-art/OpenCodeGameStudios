/* Parity check: the JS inference core must agree with the Python model.
 *
 * Generates 300 deterministic synthetic games, asks Python (the real
 * FeatureBuilder + LogisticModel hydrated from the exported snapshot) for its
 * feature vectors and probabilities, and compares against www/core.js.
 *
 * Run from mobile/nba-edge-board: node tests/parity.test.js
 */
"use strict";
const { execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const core = require("../www/core.js");

function lcg(seed) {
  let s = seed >>> 0;
  return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;
}

const modelPath = path.join(__dirname, "..", "www", "data", "model.json");
const snapshot = JSON.parse(fs.readFileSync(modelPath, "utf8"));
const teams = Object.keys(snapshot.state.elo);
const rand = lcg(42);
const games = [];
for (let i = 0; i < 300; i++) {
  const home = teams[Math.floor(rand() * teams.length)];
  let away = teams[Math.floor(rand() * teams.length)];
  if (away === home) away = teams[(teams.indexOf(home) + 1) % teams.length];
  const month = 1 + Math.floor(rand() * 12);
  const day = 1 + Math.floor(rand() * 28);
  games.push({
    home,
    away,
    date: `2027-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`,
  });
}

const tmp = path.join(os.tmpdir(), `nba-edge-parity-${process.pid}.json`);
fs.writeFileSync(tmp, JSON.stringify(games));
const expected = JSON.parse(
  execFileSync("python3", [path.join(__dirname, "parity_reference.py"), tmp, modelPath], {
    encoding: "utf8",
  })
);
fs.unlinkSync(tmp);

let worst = 0;
let worstExplain = 0;
games.forEach((game, i) => {
  const features = core.featureVector(snapshot, game);
  for (const name of snapshot.features) {
    worst = Math.max(worst, Math.abs(features[name] - expected[i].features[name]));
  }
  worst = Math.max(worst, Math.abs(core.predictHome(snapshot, features) - expected[i].p_home));
  // The per-feature explanation must recombine to the same probability.
  const ex = core.explainHome(snapshot, features);
  const etaSum = ex.intercept + ex.parts.reduce((s, p) => s + p.contribution, 0);
  worstExplain = Math.max(worstExplain,
    Math.abs(etaSum - ex.eta),
    Math.abs(ex.probHome - core.predictHome(snapshot, features)));
});

if (worstExplain > 1e-12) {
  console.error(`FAIL: explanation does not recombine, max error = ${worstExplain}`);
  process.exit(1);
}

if (worst > 1e-9) {
  console.error(`FAIL: max |js - python| = ${worst} over ${games.length} games`);
  process.exit(1);
}
console.log(`OK: ${games.length} games, max |js - python| = ${worst.toExponential(2)}`);
