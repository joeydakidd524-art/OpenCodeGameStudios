#!/usr/bin/env node
'use strict';
/**
 * Headless CONGO web-app check - runs without opening the app.
 *
 *   node mobile/player-props-board/tests/web-core.test.js
 *
 * It reads www/index.html, extracts the real functions (brace matching, no
 * copies), evaluates them in a sandbox with small stubs and asserts the core
 * rules: ranked outcomes/streaks/slate, streak shields, transport backoff and
 * dedupe, ad placement config, Pick'em Coach ranking and the Oracle agents.
 * Exits non-zero on any failure, so CI can gate on it.
 */

const fs = require('fs');
const path = require('path');
const vm = require('vm');

const HTML = path.join(__dirname, '..', 'www', 'index.html');
const src = fs.readFileSync(HTML, 'utf8');
const HISTORY_JSON = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'www', 'data', 'nba-history.json'), 'utf8'));

/** Returns the source from `marker` through the end of function `lastFn`. */
function grabBlock(marker, lastFn) {
  const i = src.indexOf(marker);
  if (i < 0) throw new Error('marker not found: ' + marker);
  if (!lastFn) return src.slice(i, src.indexOf('\n', i));
  const f = src.indexOf(lastFn, i);
  if (f < 0) throw new Error('function not found: ' + lastFn);
  let j = src.indexOf('{', f), depth = 0, started = false;
  for (; j < src.length; j++) {
    if (src[j] === '{') { depth++; started = true; }
    else if (src[j] === '}') { depth--; if (started && depth === 0) break; }
  }
  return src.slice(i, j + 1);
}

const store = {};
const sandbox = {
  console,
  process,
  Date,
  Math,
  JSON,
  isFinite,
  parseFloat,
  parseInt,
  Set,
  Map,
  Array,
  String,
  Number,
  Object,
  Promise,
  setTimeout: () => 0,
  clearTimeout: () => {},
  localStorage: {
    getItem: k => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
    removeItem: k => { delete store[k]; }
  },
  document: { hidden: false, addEventListener() {}, getElementById() { return null; } },
  window: { addEventListener() {} },
  navigator: {},
  WebSocket: class { addEventListener() {} close() {} },
  cur: 'nba',
  _lang: 'zh',
  LANGS: { en: { strings: {} }, es: { strings: {} }, zh: { strings: {} }, fr: { strings: {} }, pt: { strings: {} }, de: { strings: {} }, it: { strings: {} }, ja: { strings: {} }, ko: { strings: {} }, ar: { strings: {} }, hi: { strings: {} } },
  rowsCache: [],
  gamesCache: [],
  SPORTS: { nba: { label: 'NBA', path: 'basketball/nba', markets: [
    { key: 'PTS', label: 'Points', get: s => (s || {}).PTS },
    { key: 'REB', label: 'Rebounds', get: s => (s || {}).REB },
    { key: 'AST', label: 'Assists', get: s => (s || {}).AST } ] } },
  NTFY_WS: 'wss://ntfy.example',
  esc: s => String(s == null ? '' : s),
  NBA_HISTORY_FILE: HISTORY_JSON,
  normName: s => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim(),
  fmtMed: v => String(v),
  deviceId: () => 'dev-me',
  myDisplayName: () => 'Joel',
  congoHaptic: () => {},
  publishToTopic: () => {},
  relayWsUrl: () => '',
  relayConfig: () => ({ base: '', token: '' }),
  renderOracleAsk: () => {},
  showToast: () => {},
  adsBridge: () => null
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);

const BLOCKS = [
  ['agents', () => grabBlock('const ORACLE_AGENTS = [', 'function oracleSystemPrompt')],
  ['ads', () => grabBlock('const AD_UNITS = {', 'function adIsTest')],
  ['transport', () => grabBlock('const _seenEnv = new Map();', 'function queuePublish')],
  ['ranked', () => grabBlock('const RANKED_KEY = "pb_ranked_v1";', 'function renderOracleAsk')],
  ['shields', () => grabBlock('const STREAK_SHIELD_KEY', 'function oracleTrust')],
  ['pickem', () => grabBlock('function pickemCandidates(', 'function pickemReason')],
  ['almanac', () => grabBlock('function oracleReadStreak(', 'function stampOracleDay')],
  ['bubbles', () => grabBlock('function bubbleProgress(', 'function bubbleProgress')],
  ['books', () => { const i = src.indexOf('const ORACLE_BOOKS'); const j = src.indexOf('];', i) + 2; return src.slice(i, j); }],
  ['audio', () => grabBlock('function audioErrorLabel(', 'function audioErrorLabel')],
  ['marketI18n', () => grabBlock('function t(key){', 'function tMarket')],
  ['marketKeys', () => grabBlock('function _marketStatKeys(', 'function _marketStatKeys')],
  ['vsHistory', () => grabBlock('function medianOf(', 'function vsMeetingsFor')],
  ['oracleLearning', () => grabBlock('const ORACLE_CALL_KEY', 'function oracleBestRead')],
  ['primaryMarket', () => grabBlock('function primaryMarket(', 'function primaryMarket')],
  ['radar', () => grabBlock('function radarProjectionEntries(', 'function radarProjectionEntries')],
  ['rosterBoard', () => grabBlock('const BOARD_ALL_MARKETS =', 'function filterBoardRows')],
  ['nbaScenario', () => grabBlock('const NBA_HISTORY = {', 'function scenarioDetailHTML')],
  ['buildRows', () => grabBlock('function buildRows(){', 'function buildRows')]
];

for (const [name, fn] of BLOCKS) {
  try { vm.runInContext(fn(), sandbox); }
  catch (e) { console.error('FAIL could not load block', name, '-', e.message); process.exit(1); }
}

vm.runInContext(`
let fails = 0;
const check = (name, cond) => { console.log((cond ? 'PASS' : 'FAIL'), name); if (!cond) fails++; };

/* --- ranked rules --- */
check('win: hit vs miss', rankedOutcome('hit', 'miss') === 'win');
check('loss: miss vs hit', rankedOutcome('miss', 'hit') === 'loss');
check('draws: both, draws: void', rankedOutcome('hit', 'hit') === 'draw' && rankedOutcome('miss', 'miss') === 'draw' && rankedOutcome('void', 'hit') === 'draw');
const st = { streak: 0, best: 0 };
rankedApply(st, 'win'); rankedApply(st, 'win'); rankedApply(st, 'draw');
check('streak builds, draw keeps', st.streak === 2 && st.best === 2);
rankedApply(st, 'loss');
check('loss is sudden death', st.streak === 0 && st.best === 2);

/* --- board ordering --- */
const board = {};
mergeRankedEntry(board, { device: 'a', name: 'A', streak: 5, best: 5, ts: 200 });
mergeRankedEntry(board, { device: 'b', name: 'B', streak: 5, best: 7, ts: 300 });
mergeRankedEntry(board, { device: 'c', name: 'C', streak: 5, best: 5, ts: 100 });
check('board tie-breakers', rankedBoardTop(board).map(x => x.device).join(',') === 'b,c,a');
check('stale board entry ignored', mergeRankedEntry(board, { device: 'a', streak: 0, ts: 50 }) === false);

/* --- slate: upcoming games only, one prop per player --- */
const soon = new Date(Date.now() + 86400000).toISOString();
const past = new Date(Date.now() - 86400000).toISOString();
const rows = [
  { name: 'A', market: 'PTS', marketLabel: 'Points', vsOppAvg: 20, vsOppN: 2, nextGame: { opp: 'X', date: soon } },
  { name: 'A', market: 'REB', marketLabel: 'Rebounds', vsOppAvg: 9, vsOppN: 9, nextGame: { opp: 'X', date: soon } },
  { name: 'B', market: 'PTS', marketLabel: 'Points', vsOppAvg: 15, vsOppN: 5, nextGame: { opp: 'Y', date: soon } },
  { name: 'C', market: 'PTS', marketLabel: 'Points', vsOppAvg: 30, vsOppN: 12 },
  { name: 'D', market: 'PTS', marketLabel: 'Points', vsOppAvg: 30, vsOppN: 12, nextGame: { opp: 'Z', date: past } }
];
const slate = buildRankedSlate(rows, 4);
check('slate: no player twice', new Set(slate.map(p => p.name)).size === slate.length);
check('slate: only upcoming games', !slate.some(p => p.name === 'C' || p.name === 'D'));
check('slate: one prop per player, best sample', slate[0].name === 'A' && slate[0].market === 'REB');
check('slate: carries the stat mapping', slate.every(p => p.stat || p.parts));
check('slate: stale when duplicated', rankedSlateStale([{ name: 'A', gameDate: soon }, { name: 'A', gameDate: soon }]) === true);
check('slate: stale when past', rankedSlateStale([{ name: 'A', gameDate: past }]) === true);
check('slate: fresh when unique + upcoming', rankedSlateStale([{ name: 'A', gameDate: soon }, { name: 'B', gameDate: soon }]) === false);

/* --- vs-opponent history: career-long, merged, oldest first --- */
const ngX = { opp: 'Lakers', oppId: '13' };
const vsRec = { vs: {
  'id:13': [
    { date: '2025-01-10', opp: 'Lakers', vals: { PTS: 30 } },
    { date: '2026-01-10', opp: 'Lakers', vals: { PTS: 10 } }
  ],
  'lakers': [
    { date: '2024-01-10', opp: 'Lakers', vals: { PTS: 20 } },
    { date: '2026-01-10', opp: 'Lakers', vals: { PTS: 10 } }
  ]
} };
const vsM = vsMeetingsFor(vsRec, ngX);
check('vs history: merges both keys and dedupes by date', vsM.length === 3);
check('vs history: oldest first', vsM[0].date === '2024-01-10' && vsM[2].date === '2026-01-10');
check('vs history: no opponent -> empty', vsMeetingsFor(vsRec, null).length === 0);
const longRec = { vs: { 'id:9': Array.from({ length: 18 }, (_, i) => ({ date: (2010 + i) + '-01-01', opp: 'X' })) } };
check('vs history: career-long, never capped at 10', vsMeetingsFor(longRec, { opp: 'X', oppId: '9' }).length === 18);
check('vs history: median over all career meetings', medianOf([1, 2, 3, 100, 100]) === 3);

/* --- radar: strictly opponent-based, best market per player --- */
rowsCache = [
  { id: '1', name: 'A', market: 'PTS', vsOppAvg: 10, vsOppN: 0, l5avg: 20 },
  { id: '2', name: 'B', market: 'PTS', vsOppAvg: 20, vsOppN: 5, l5avg: 30 },
  { id: '2', name: 'B', market: 'REB', vsOppAvg: 5, vsOppN: 8, l5avg: 10 },
  { id: '3', name: 'C', market: 'PTS', vsOppAvg: 10, vsOppN: 3, l5avg: 5 },
  { id: '4', name: 'D', market: 'PTS', vsOppAvg: 10, vsOppN: 4, l5avg: 99, injury: { cls: 'out' } }
];
const rp = radarProjectionEntries();
check('radar: skips players with no meetings vs opponent', !rp.some(x => x.name === 'A'));
check('radar: skips injured-out players', !rp.some(x => x.name === 'D'));
check('radar: only the primary market is used', rp.length === 1 && rp[0].name === 'B' && Math.abs(rp[0].ratio - 1.5) < 1e-9);
check('radar: line is the opponent median', rp[0].med === 20);
rowsCache = [];

/* --- Oracle learning: calibration from graded calls --- */
localStorage.setItem('pb_oracle_calls_v1', JSON.stringify([
  { conf: 82, status: 'hit', market: 'PTS', features: { kind: 'due' } },
  { conf: 81, status: 'hit', market: 'PTS', features: { kind: 'due' } },
  { conf: 85, status: 'miss', market: 'REB', features: { kind: 'streak' } },
  { conf: 22, status: 'miss', market: 'REB', features: { kind: 'streak' } },
  { conf: 79, status: 'void', market: 'PTS', features: { kind: 'due' } }
]));
const cal = oracleCalibration();
check('calibration: only graded calls count', cal.n === 4 && cal.hits === 2);
check('calibration: confidence bucket tallies hits', cal.buckets[8].h === 2 && cal.buckets[8].n === 3);
check('calibration: high confidence is pulled toward reality', oracleCalibratedConf(80) < 80);
check('calibration: low confidence is pulled up', oracleCalibratedConf(20) > 20);
localStorage.removeItem('pb_oracle_calls_v1');
check('calibration: cold start keeps the heuristic', oracleCalibratedConf(80) === 80);
check('calibration: best read needs at least 3 calls', oracleBestRead() === null);

/* --- shields --- */
saveStreakShields([{ ts: Date.now() - 1000 }]);
check('shield stored', loadStreakShields().length === 1);
saveStreakShields([]);

/* --- transport --- */
const d0 = backoffDelay(0), d5 = backoffDelay(5), d20 = backoffDelay(20);
check('backoff grows', d5 > d0);
check('backoff capped', d20 <= 60000);
check('envelope dedupe', envSeen({ id: 'e1' }) === false && envSeen({ id: 'e1' }) === true);
check('priority: trades high, chat normal', priorityFor({ kind: 'trade' }) === 'high' && priorityFor({ kind: 'msg' }) === '');
queuePublish('topic', { kind: 'msg', id: 'm1' });
check('offline queue stores', loadPublishQueue().length === 1);
savePublishQueue([]);

/* --- ad placements --- */
check('placements: ads disabled by default', adConfig().enabled === false && adConfig().banner === '' && adConfig().interstitial === '' && adConfig().minGapMs === 180000);
localStorage.setItem('pb_ad_config', JSON.stringify({ enabled: true, minGapMs: 300000 }));
check('placements: field override when enabled', adConfig().enabled === true && adConfig().banner.includes('ca-app-pub-') && adConfig().minGapMs === 300000);
localStorage.removeItem('pb_ad_config');

/* --- pickem coach --- */
const picks = pickemCandidates([
  { name: 'A', market: 'PTS', vsOppAvg: 20, l5avg: 26 },
  { name: 'B', market: 'PTS', vsOppAvg: 10, l5avg: 8 },
  { name: 'C', market: 'AST', vsOppAvg: 5, l5avg: 7 }
], 3);
check('pickem: positive edges, best first', picks.map(p => p.name).join(',') === 'C,A');

/* --- almanac read streak --- */
check('read streak: consecutive days ending today', oracleReadStreak(['2026-12-17', '2026-12-18', '2026-12-19'], '2026-12-19') === 3);
check('read streak: counts up to yesterday when today is unread', oracleReadStreak(['2026-12-17', '2026-12-18'], '2026-12-19') === 2);
check('read streak: a gap breaks it', oracleReadStreak(['2026-12-10', '2026-12-18', '2026-12-19'], '2026-12-19') === 2);
check('read streak: empty is zero', oracleReadStreak([], '2026-12-19') === 0);

/* --- live bubble field --- */
check('bubble progress clamps', bubbleProgress(10, 20) === 0.5 && bubbleProgress(30, 20) === 1 && bubbleProgress(null, 20) === 0 && bubbleProgress(5, 0) === 0);

/* --- sportsbook hub --- */
check('books: all entries are complete', ORACLE_BOOKS.length >= 20 && ORACLE_BOOKS.every(([k, l, u]) => k && l && /^https:/.test(u)));
check('books: no duplicate keys', new Set(ORACLE_BOOKS.map(b => b[0])).size === ORACLE_BOOKS.length);

/* --- display-only market i18n --- */
check('market display: zh translation', tMarket('Points') === '\u5f97\u5206' && tMarket(' Rebounds ') === '\u7bee\u677f');
check('market display: unknown passes through', tMarket('Triple Crown') === 'Triple Crown');
check('market display: priority languages', (() => {
  const zh = tMarket('Points');
  _lang = 'es'; const es = tMarket('Points');
  _lang = 'zh'; const yes = tMarket('Points') === zh;
  return zh === '\u5f97\u5206' && es === 'Puntos' && yes;
})());
check('market display: every language table resolves', (() => {
  const langs = ['en', 'es', 'zh', 'fr', 'pt', 'de', 'it', 'ja', 'ko', 'ar', 'hi'];
  const saved = _lang;
  const ok = langs.every(code => { _lang = code; return tMarket('Points') && tMarket('Pass Yards') && tMarket('Points') !== 'mPoints'; });
  _lang = saved;
  return ok;
})());
check('market display: never used for matching', (() => {
  /* the matching helper still resolves English labels */
  const k1 = _marketStatKeys('Points');
  const k2 = _marketStatKeys('Rebounds+Assists');
  return Array.isArray(k1) && k1.length > 0 && Array.isArray(k2) && k2.length > 0;
})());

/* --- voice note failure labels --- */
check('audio errors: expired file is named', audioErrorLabel(404, false) === 'file expired');
check('audio errors: other http codes shown', audioErrorLabel(500, false) === "couldn't load (500)");
check('audio errors: playable http but bad codec', audioErrorLabel(200, true) === "can't play this format");
check('audio errors: offline is distinguished', audioErrorLabel(0, false) === "offline - couldn't load");

/* --- oracle agents --- */
check('agents: no lens by default', oracleAgentId() === '');
saveOracleAgent('statcheck');
check('agents: lens changes the prompt', oracleSystemPrompt().includes('Stat-Check mode'));
saveOracleAgent('nonsense');
check('agents: unknown lens cleared', oracleAgentId() === '');

/* --- roster-complete board --- */
SPORTS.nfl = { label: 'NFL', roster: true, markets: [
  { key: 'passYds', label: 'Pass Yards', get: s => s && s.passing ? s.passing.YDS : undefined },
  { key: 'rushYds', label: 'Rush Yards', get: s => s && s.rushing ? s.rushing.YDS : undefined },
  { key: 'recYds', label: 'Receiving Yards', get: s => s && s.receiving ? s.receiving.YDS : undefined }
] };
cur = 'nfl';
rosterBySport = { nfl: {
  '1': { name: 'Jordan Love', team: 'Green Bay Packers', abbr: 'GB', id: '1', pos: 'QB' },
  '2': { name: 'Josh Jacobs', team: 'Green Bay Packers', abbr: 'GB', id: '2', pos: 'RB' },
  '3': { name: 'Jayden Reed', team: 'Green Bay Packers', abbr: 'GB', id: '3', pos: 'WR' },
  '4': { name: 'Rookie Corner', team: 'Green Bay Packers', abbr: 'GB', id: '4', pos: 'CB' }
} };
rosterTeamsBySport = { nfl: { 'green bay packers': { displayName: 'Green Bay Packers', abbreviation: 'GB', id: '1' } } };
gamesCache = [
  { date: '2026-12-01', players: [{ id: '1', name: 'Jordan Love', team: 'Green Bay Packers', teamAbbr: 'GB', teamId: '1', opp: 'Chicago Bears', stats: { passing: { YDS: 280 } } }] },
  { date: '2026-12-08', players: [{ id: '2', name: 'Josh Jacobs', team: 'Green Bay Packers', teamAbbr: 'GB', teamId: '1', opp: 'Minnesota Vikings', stats: { rushing: { YDS: 95 } } }] }
];
vsHistBySport = { nfl: {} };
nextBySport = { nfl: { byName: {}, byTeam: {} } };
oddsBySport = {};
resolveTeam = player => rosterBySport.nfl[String(player.id)] || { team: player.team, abbr: player.teamAbbr || '', id: player.teamId || '' };
txFlagFor = () => null;
injuryFor = () => null;
loadFavs = () => ({});
favPlayersOf = () => [];
favTeamsOf = () => [];
vsMeetingsFor = () => [];
isIndividualCfg = () => false;
getOddsByBook = () => ({});
selectedBookKey = () => 'all';
bookLineNumber = () => null;
bookShortLabel = x => String(x);
teamLogoURL = () => '';
buildPairFlagIndex = () => null;
maybeEnrichTradedPlayers = () => {};
$ = () => null;

buildRows();
const loveRows = rowsCache.filter(r => r.name === 'Jordan Love');
check('buildRows: limited-sample roster player gets model row', loveRows.length === 1 && loveRows[0].market === 'passYds' && loveRows[0].limitedData === true && loveRows[0].windowN === 1);
const jacobsRows = rowsCache.filter(r => r.name === 'Josh Jacobs');
check('buildRows: one-sample roster player gets model row', jacobsRows.length === 1 && jacobsRows[0].market === 'rushYds' && jacobsRows[0].limitedData === true);
const reedRows = rowsCache.filter(r => r.name === 'Jayden Reed');
check('buildRows: zero-sample WR gets position market with no-data marker', reedRows.length === 1 && reedRows[0].market === 'recYds' && reedRows[0].noData === true && reedRows[0].pos === 'WR');
const cbRows = rowsCache.filter(r => r.name === 'Rookie Corner');
check('buildRows: zero-sample defender gets fallback roster row', cbRows.length === 1 && cbRows[0].market === 'roster' && cbRows[0].syntheticMarket === true && cbRows[0].noData === true);
check('buildRows: every rostered player is represented', new Set(rowsCache.map(r => r.name)).size === 4 && rowsCache.length === 4);

/* --- board filtering: full roster stays visible for generic or team queries --- */
check('board filter: all-markets mode keeps every row', filterBoardRows(rowsCache, { market: '__all' }).length === rowsCache.length);
check('board filter: sport market narrows rows', filterBoardRows(rowsCache, { market: 'passYds' }).length === 1);
check('board filter: "nfl picks" generic query keeps full roster', filterBoardRows(rowsCache, { market: '__all', q: 'nfl picks' }).length === rowsCache.length);
check('board filter: team/player query narrows rows', filterBoardRows(rowsCache, { market: '__all', q: 'green bay' }).length === 4 && filterBoardRows(rowsCache, { market: '__all', q: 'jordan love' }).length === 1);
check('board filter: team dropdown narrows rows', filterBoardRows(rowsCache, { market: '__all', team: 'Green Bay Packers' }).length === 4);
check('board filter: unmatched query returns empty', filterBoardRows(rowsCache, { market: '__all', q: 'zzzz' }).length === 0);


/* --- NBA scenario layer: embedded history, Critical Game Meter, friction --- */
check('history: inline dataset matches www/data/nba-history.json', JSON.stringify(NBA_HISTORY) === JSON.stringify(NBA_HISTORY_FILE));
check('history: dataset carries teams, rivalries, holidays, friction',
  NBA_HISTORY.teams.length >= 30 && NBA_HISTORY.rivalries.length >= 15 && NBA_HISTORY.holidays.length >= 8 && NBA_HISTORY.friction.length >= 15);

const cgmFinals = criticalGameFor('San Antonio Spurs', 'New York Knicks', '2026-12-25');
check('cgm: Finals rematch on Christmas stacks rivalry + holiday', cgmFinals.score === 70 && cgmFinals.pct === 11 && cgmFinals.finalsRematch === true && cgmFinals.tags.length >= 2);
const cgmAlias = criticalGameFor('SAS', 'NYK', '2026-12-25');
check('cgm: abbreviations canonicalize to same score', cgmAlias.score === cgmFinals.score && cgmAlias.pct === cgmFinals.pct);
const cgmXmas = criticalGameFor('Utah Jazz', 'Washington Wizards', '2026-12-26T01:30:00Z');
check('cgm: UTC timestamp shifts to ET game date for Christmas', cgmXmas.score === 25 && cgmXmas.pct === 4 && cgmXmas.holiday && cgmXmas.holiday.id === 'christmas');
const cgmPlain = criticalGameFor('Utah Jazz', 'Washington Wizards', '2026-12-24');
check('cgm: ordinary game scores zero', cgmPlain.score === 0 && cgmPlain.pct === 0 && cgmPlain.tags.length === 0);
const cgmCup = criticalGameFor('Utah Jazz', 'Washington Wizards', '2026-12-11');
check('cgm: NBA Cup Final date scores', cgmCup.score === 18 && cgmCup.pct === 3);
check('cgm: self matchup returns empty', criticalGameFor('SAS', 'San Antonio Spurs', '2026-12-25').score === 0);

const fricKAT = playerFriction('p1', 'Karl-Anthony Towns', 'San Antonio Spurs', 'New York Knicks');
check('friction: player entry matched by opponent alias', !!fricKAT && fricKAT.weight === 6 && fricKAT.entries.length === 1 && fricKAT.entries[0].type === 'flagrant' && fricKAT.pct === 1.8);
const fricTeam = playerFriction('p2', 'Paolo Banchero', 'Atlanta Hawks', 'Orlando Magic');
check('friction: team bad-blood entry matched by team pair', !!fricTeam && fricTeam.weight === 8 && fricTeam.entries.length === 1 && fricTeam.entries[0].type === 'brawl');
const fricCoach = playerFriction('p3', 'Alperen Sengun', 'Los Angeles Lakers', 'Houston Rockets');
check('friction: coach note surfaces without player incident', !!fricCoach && fricCoach.coachNote && fricCoach.coachNote.coach === 'Ime Udoka' && fricCoach.weight === 0);
check('friction: unrelated matchup returns null', playerFriction('p4', 'Aaron Nesmith', 'Utah Jazz', 'Indiana Pacers') === null);
const fricPunct = playerFriction('p5', 'PJ Washington', 'Milwaukee Bucks', 'Dallas Mavericks');
check('friction: punctuation and spacing differences still match', !!fricPunct && fricPunct.weight === 8 && fricPunct.entries[0].id === 'pj-washington-bucks');
const fricAliasName = playerFriction('p1', 'Karl Anthony Towns', 'SAS', 'NYK');
check('friction: hyphenless player name resolves same entry', !!fricAliasName && fricAliasName.weight === 6);

const saFinals = scenarioAdjust(20, { critical: { score: 70, pct: 11 }, friction: null });
check('scenario: stakes raise median and round up to next half point', saFinals.applied === true && saFinals.adjMedian === 22.5 && saFinals.delta === 2.5 && saFinals.pct === 11 && saFinals.base === 20);
const saBoth = scenarioAdjust(24, { critical: { score: 70, pct: 11 }, friction: { weight: 6, pct: 1.8 } });
check('scenario: friction adds to critical stakes', saBoth.pct === 12.8 && saBoth.adjMedian === 27.5 && saBoth.delta === 3.5 && saBoth.friction === true && saBoth.critical === true);
const saClamp = scenarioAdjust(10, { critical: { score: 100, pct: 30 }, friction: { weight: 8, pct: 10 } });
check('scenario: total boost clamped at 18%', saClamp.pct === 18 && saClamp.adjMedian === 12);
const saNeutral = scenarioAdjust(20, {});
check('scenario: no stakes stays neutral', saNeutral.applied === false && saNeutral.adjMedian === 20 && saNeutral.delta === 0);
const saBinary = scenarioAdjust(0.5, { binary: true, critical: { score: 70, pct: 11 } });
check('scenario: binary market stays neutral', saBinary.applied === false && saBinary.adjMedian === 0.5);
check('scenario: missing or zero median stays neutral', scenarioAdjust(null, { critical: { score: 70, pct: 11 } }).applied === false && scenarioAdjust(0, { critical: { score: 70, pct: 11 } }).applied === false);

check('scenario row html shows meter, friction and adjusted median', (() => {
  const html = scenarioRowHTML({
    critical: { score: 70, tags: ['🏆 Finals Rematch'], reasons: ['2026 Finals rematch'] },
    friction: { weight: 6, tags: ['😤 Flagrant vs opp'], entries: [{ note: 'Flagrant 1', date: '2026-12-25', source: 'ESPN' }] },
    scenAdjust: { applied: true, base: 24, adjMedian: 27.5, delta: 3.5, pct: 12.8, reasons: ['stakes'] }
  });
  return html.includes('Critical Game Meter') && html.includes('70/100') && html.includes('Flagrant vs opp') && html.includes('median 24 → 27.5');
})());
check('scenario detail html shows meter score and friction history', (() => {
  const html = scenarioDetailHTML('New York Knicks', { opp: 'San Antonio Spurs' }, cgmFinals, fricKAT);
  return html.includes('Critical Game Meter') && html.includes('70') && html.includes('Finals Rematch') && html.includes('FLAGRANT') && html.includes('AP');
})());

/* --- buildRows NBA enrichment (stakes + friction on projected bar) --- */
cur = 'nba';
gamesCache = [
  { date: '2026-11-01', players: [
    { id: '42', name: 'Victor Wembanyama', team: 'San Antonio Spurs', teamAbbr: 'SAS', teamId: 'spurs', opp: 'New York Knicks', stats: { PTS: 18, REB: 11, AST: 2 } },
    { id: '43', name: 'Karl-Anthony Towns', team: 'New York Knicks', teamAbbr: 'NYK', teamId: 'knicks', opp: 'San Antonio Spurs', stats: { PTS: 22, REB: 12, AST: 3 } }
  ] },
  { date: '2026-12-01', players: [
    { id: '42', name: 'Victor Wembanyama', team: 'San Antonio Spurs', teamAbbr: 'SAS', teamId: 'spurs', opp: 'New York Knicks', stats: { PTS: 20, REB: 13, AST: 3 } },
    { id: '43', name: 'Karl-Anthony Towns', team: 'New York Knicks', teamAbbr: 'NYK', teamId: 'knicks', opp: 'San Antonio Spurs', stats: { PTS: 24, REB: 10, AST: 2 } }
  ] },
  { date: '2026-12-15', players: [
    { id: '42', name: 'Victor Wembanyama', team: 'San Antonio Spurs', teamAbbr: 'SAS', teamId: 'spurs', opp: 'New York Knicks', stats: { PTS: 22, REB: 12, AST: 4 } },
    { id: '43', name: 'Karl-Anthony Towns', team: 'New York Knicks', teamAbbr: 'NYK', teamId: 'knicks', opp: 'San Antonio Spurs', stats: { PTS: 26, REB: 11, AST: 4 } }
  ] }
];
rosterBySport = { nba: {} };
vsHistBySport = { nba: {
  '42': { recent: [
    { date: '2025-01-01', opp: 'New York Knicks', vals: { PTS: 18, REB: 11, AST: 2 }, stats: { PTS: 18, REB: 11, AST: 2 } },
    { date: '2025-06-13', opp: 'New York Knicks', vals: { PTS: 20, REB: 13, AST: 3 }, stats: { PTS: 20, REB: 13, AST: 3 } },
    { date: '2026-11-01', opp: 'New York Knicks', vals: { PTS: 22, REB: 12, AST: 4 }, stats: { PTS: 22, REB: 12, AST: 4 } }
  ] },
  '43': { recent: [
    { date: '2025-01-15', opp: 'San Antonio Spurs', vals: { PTS: 22, REB: 12, AST: 3 }, stats: { PTS: 22, REB: 12, AST: 3 } },
    { date: '2025-06-13', opp: 'San Antonio Spurs', vals: { PTS: 24, REB: 10, AST: 2 }, stats: { PTS: 24, REB: 10, AST: 2 } },
    { date: '2026-12-25', opp: 'San Antonio Spurs', vals: { PTS: 26, REB: 11, AST: 4 }, stats: { PTS: 26, REB: 11, AST: 4 } }
  ] }
} };
vsMeetingsFor = (rec, ng) => rec && Array.isArray(rec.recent) ? rec.recent : [];
nextBySport = { nba: { byName: {}, byTeam: {
  'san antonio spurs': { opp: 'New York Knicks', date: '2027-12-25', oppId: 'knicks' },
  'new york knicks': { opp: 'San Antonio Spurs', date: '2027-12-25', oppId: 'spurs' }
} } };
oddsBySport = {};
resolveTeam = player => ({ team: player.team, abbr: player.teamAbbr || '', id: player.teamId || '' });
buildRows();
const wembyPts = rowsCache.find(r => r.name === 'Victor Wembanyama' && r.market === 'PTS');
check('buildRows NBA: Wembanyama row holds raw and stakes-adjusted medians', !!wembyPts && wembyPts.vsOppAvg === 20 && wembyPts.vsOppLine === 20 && wembyPts.medianLine === 20 && wembyPts.critical && wembyPts.critical.score === 70 && wembyPts.adjMedian === 22.5 && wembyPts.adjLine === 22.5 && wembyPts.scenAdjust && wembyPts.scenAdjust.applied === true && wembyPts.scenDelta === 2.5 && wembyPts.meter === 70);
const katPts = rowsCache.find(r => r.name === 'Karl-Anthony Towns' && r.market === 'PTS');
check('buildRows NBA: KAT row stacks friction onto critical stakes', !!katPts && katPts.vsOppAvg === 24 && katPts.friction && katPts.friction.weight === 6 && katPts.meter === 70 && katPts.adjMedian === 27.5 && katPts.scenDelta === 3.5 && katPts.scenAdjust.pct === 12.8 && (katPts.scenReasons || []).some(x => /Flagrant/i.test(x)));
check('buildRows NBA: tags carry stakes and friction', !!katPts && (katPts.scenTags || []).some(x => /Finals Rematch/.test(x)) && (katPts.scenTags || []).some(x => /Flagrant/.test(x)));

console.log(fails ? 'FAILED ' + fails : 'ALL WEB CORE CHECKS PASSED');
process.exit(fails ? 1 : 0);
`, sandbox, { filename: 'web-core-assertions.js' });
