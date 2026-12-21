/* NBA Edge inference core.
 *
 * Must mirror apps/nba-edge/nba_edge/model/features.py, moneyline.py and
 * market/odds.py exactly. tests/parity.test.js checks the numbers against the
 * Python implementation. Works in the browser (window.NBAEdgeCore) and Node.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.NBAEdgeCore = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const MAX_REST = 7, DEFAULT_REST = 3;

  function sigmoid(z) { return 1 / (1 + Math.exp(-z)); }

  function dayNumber(isoDate) {
    const p = String(isoDate).slice(0, 10).split("-").map(Number);
    return Math.floor(Date.UTC(p[0], (p[1] || 1) - 1, p[2] || 1) / 86400000);
  }

  function restDays(state, team, gameDay) {
    const last = state.last_date[team];
    if (!last) return DEFAULT_REST;
    const days = gameDay - dayNumber(last);
    return Math.min(Math.max(days, 0), MAX_REST);
  }

  function h2hDiff(state, home, away) {
    const hw = state.h2h[home + "|" + away] || 0;
    const aw = state.h2h[away + "|" + home] || 0;
    const total = hw + aw;
    return total === 0 ? 0 : (hw - aw) / total;
  }

  function featureVector(snapshot, game) {
    const st = snapshot.state, day = dayNumber(game.date);
    const elo = (t) => (t in st.elo ? st.elo[t] : 1500);
    const net = (t) => (t in st.net ? st.net[t] : 0);
    const wp = (t) => (t in st.win_pct ? st.win_pct[t] : 0);
    const rh = restDays(st, game.home, day), ra = restDays(st, game.away, day);
    return {
      elo_diff: elo(game.home) - elo(game.away) + snapshot.home_advantage_elo,
      net_diff: net(game.home) - net(game.away),
      win_pct_diff: wp(game.home) - wp(game.away),
      rest_home: rh,
      rest_away: ra,
      b2b_home: rh <= 1 ? 1 : 0,
      b2b_away: ra <= 1 ? 1 : 0,
      h2h_diff: h2hDiff(st, game.home, game.away),
    };
  }

  function predictHome(snapshot, features) {
    const m = snapshot.model;
    let eta = m.intercept;
    snapshot.features.forEach((name, i) => {
      const z = (features[name] - m.mean[i]) / (m.std[i] || 1);
      eta += z * m.coef[i];
    });
    if (m.calibration) eta = m.calibration.a * eta + m.calibration.b;
    return sigmoid(eta);
  }

  // Same linear predictor as predictHome, split per feature so the board can
  // explain a pick. The optional Platt calibration is folded into every term,
  // so sigmoid(eta) always equals predictHome(snapshot, features): this only
  // exposes the additive log-odds contributions, it never changes them.
  function explainHome(snapshot, features) {
    const m = snapshot.model;
    const cal = m.calibration || { a: 1, b: 0 };
    const parts = snapshot.features.map((name, i) => {
      const z = (features[name] - m.mean[i]) / (m.std[i] || 1);
      return { name, value: features[name], z, contribution: cal.a * z * m.coef[i] };
    });
    const base = cal.a * m.intercept + cal.b;
    const eta = base + parts.reduce((sum, p) => sum + p.contribution, 0);
    return { intercept: base, eta, probHome: sigmoid(eta), parts };
  }

  function americanToDecimal(a) {
    const v = Number(a);
    return v > 0 ? 1 + v / 100 : 1 + 100 / -v;
  }

  function decimalToAmerican(d) {
    return d >= 2 ? (d - 1) * 100 : -100 / (d - 1);
  }

  function devigTwoWay(pHome, pAway) {
    const total = pHome + pAway;
    return [pHome / total, pAway / total];
  }

  function evaluate(modelPHome, homeMl, awayMl) {
    if (homeMl == null || awayMl == null) return null;
    const homeDec = americanToDecimal(homeMl), awayDec = americanToDecimal(awayMl);
    const [mHome, mAway] = devigTwoWay(1 / homeDec, 1 / awayDec);
    const p = Math.min(Math.max(modelPHome, 1e-6), 1 - 1e-6);
    const sides = [
      { side: "home", modelProb: p, marketProb: mHome, price: homeDec },
      { side: "away", modelProb: 1 - p, marketProb: mAway, price: awayDec },
    ].map((s) => Object.assign({}, s, {
      edge: s.modelProb - s.marketProb,
      ev: s.modelProb * (s.price - 1) - (1 - s.modelProb),
      kelly: Math.max(0, (s.modelProb * s.price - 1) / (s.price - 1)),
    }));
    const best = sides.reduce((a, b) => (b.edge > a.edge ? b : a));
    return { sides, best, marketHome: mHome, marketAway: mAway };
  }

  // Compare a book's two-way price against a sharp reference market.
  // The sharp fair probabilities are the benchmark; a book side is +EV when
  // its price pays more than that fair probability implies. Pass `fair`
  // ({home, away}) to override the de-vig of the given sharp pair, e.g. with
  // a multi-book consensus.
  function bookComparison(sharpHomeMl, sharpAwayMl, bookHomeMl, bookAwayMl, fair) {
    if (sharpHomeMl == null || sharpAwayMl == null || bookHomeMl == null || bookAwayMl == null) {
      return null;
    }
    const [sharpHome, sharpAway] = fair
      ? [fair.home, fair.away]
      : devigTwoWay(1 / americanToDecimal(sharpHomeMl), 1 / americanToDecimal(sharpAwayMl));
    const sides = [
      { side: "home", sharpProb: sharpHome, price: americanToDecimal(bookHomeMl) },
      { side: "away", sharpProb: sharpAway, price: americanToDecimal(bookAwayMl) },
    ].map((s) => Object.assign({}, s, {
      bookImplied: 1 / s.price,
      ev: s.sharpProb * (s.price - 1) - (1 - s.sharpProb),
    }));
    const best = sides.reduce((a, b) => (b.ev > a.ev ? b : a));
    return { sides, best, sharpHome, sharpAway };
  }

  // books: [{name, homeMl, awayMl}] from ESPN's multi-provider odds payload.
  // Best available price per side = the one with the highest decimal payout.
  function bestPrices(books) {
    if (!books || !books.length) return null;
    const bySide = (key) => books.reduce((best, b) => {
      const ml = b[key];
      if (ml == null) return best;
      if (!best || americanToDecimal(ml) > americanToDecimal(best.ml)) return { ml, book: b.name };
      return best;
    }, null);
    const home = bySide("homeMl"), away = bySide("awayMl");
    return home || away ? { home, away } : null;
  }

  // Average de-vigged probability across books: a steadier sharp reference
  // than any single book's line.
  function consensusFair(books) {
    const fairs = (books || [])
      .filter((b) => b.homeMl != null && b.awayMl != null)
      .map((b) => devigTwoWay(1 / americanToDecimal(b.homeMl), 1 / americanToDecimal(b.awayMl)));
    if (!fairs.length) return null;
    return {
      home: fairs.reduce((s, f) => s + f[0], 0) / fairs.length,
      away: fairs.reduce((s, f) => s + f[1], 0) / fairs.length,
      books: fairs.length,
    };
  }

  // Teams are matched across odds sources by mascot ("Phoenix Suns" -> "suns").
  function teamKey(name) {
    const words = String(name || "").trim().split(/\s+/);
    return (words[words.length - 1] || "").toLowerCase();
  }

  return {
    MAX_REST, DEFAULT_REST, sigmoid, dayNumber, restDays, h2hDiff,
    featureVector, predictHome, explainHome, americanToDecimal, decimalToAmerican,
    devigTwoWay, evaluate, bookComparison, bestPrices, consensusFair, teamKey,
  };
});
