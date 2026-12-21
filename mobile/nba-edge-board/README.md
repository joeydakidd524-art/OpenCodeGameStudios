# NBA Edge board (Android / web)

Mobile board for the `apps/nba-edge` moneyline model. The heavy lifting lives in
`www/`: it loads a model snapshot exported by the Python engine, pulls today's
NBA games and moneylines live from free ESPN endpoints, and computes model
probability, de-vigged market probability and edge per side in the WebView.

## Structure

- `www/index.html` - the whole app (board, model tab, manual line entry)
- `www/core.js` - inference core; must mirror the Python model exactly
  (`tests/parity.test.js` checks JS vs Python to 1e-9 over 300 games)
- `www/data/model.json` - exported snapshot (weights, scaler, team state,
  backtest metrics); regenerate with:
  `cd apps/nba-edge && python3 -m nba_edge export --out ../../mobile/nba-edge-board/www/data/model.json`
- `android-src/` - minimal WebView `MainActivity`
- `res/` - manifest resources (theme, launcher icon)
- `build-device-apk.sh` - builds a sideloadable debug APK on this device
- `capacitor.config.json`, `package.json` - Play-ready Capacitor wrapper

## Using the board

- Each game card shows the moneyline, fair market probability, model
  probability and edge per team; the better side is highlighted.
- The **Line** column is the best available price across every book ESPN
  returns; **Sharp** is the consensus fair probability (average de-vig).
- The sportsbook pill in the controls opens a picker sheet: books with
  automatic lines from the ESPN feed (DraftKings, ESPN BET today - the list is
  built from the data) re-price the whole board when chosen, and sixteen more
  books (FanDuel, Caesars, BetMGM, Bally Bet, Underdog, NoVig, ...) can be
  selected to tag the lines you type on each card. The choice is remembered.
  Pasting a free **The Odds API** key (the-odds-api.com) in the picker adds its
  books (FanDuel, Caesars, BetMGM, ...) to the automatic list - the key is
  stored on-device and the board reloads as soon as it is saved.
- Injury reports for both teams are listed on each card (OUT / Q), and the
  sharp line's move since it first opened is shown when it changed today.
- **Expected starters** for each team are projected from recent minutes shares
  (exported by the engine from player boxscores) with OUT players excluded and
  Q players flagged - the earliest reliable read on tonight's lineups, since
  official starting fives only drop shortly before tipoff.
- The **Bets** tab logs real bets (prefilled from a card via **Log a bet**),
  settles them W/L/P and tracks record, profit and ROI. Settled bets also show
  **CLV** (your price vs the last sharp line seen) and the summary averages it -
  beating the closing line is the leading indicator of long-term profit.
- The last loaded board is cached on-device and shown when offline.
- Tap the **EDGE** badge (or the highlighted team row) to expand the edge
  breakdown: the model vs no-vig market probability, and each model factor
  (Elo, net rating, win rate, rest, back-to-back, head-to-head) with the team
  numbers behind it and how much it moves that side's win probability.
- Tap **Enter your book's lines** to type in your own prices (e.g. BallyBet).
  The sharp line stays visible: the EV column then compares your book's price
  against the sharp fair probability, the book note shows both prices side by
  side, and the board ranks games by that value.
- Saved lines are tracked in the **My Lines** tab together with the sharp
  reference captured at save time (entries survive clearing a line).
- **Market win odds are the headline number** (the fair probability from the
  sharp consensus); the model probability is deliberately secondary.
- An **edge badge** appears only when the model disagrees with the market by
  2-8% - larger disagreements are labeled **model outliers** instead, because
  that is where the model has proven least calibrated. Tapping either opens the
  factor breakdown.
- **Edges only** filters to games with a 2%+ signal on either side (and caps
  model-mode at 8%).
- The **◐** button in the header opens the theme picker: seven palettes
  (Midnight, OLED Black, Sky Blue, Daylight, Emerald, Court, Grape), saved
  on-device and applied before first paint.
- The **Model** tab shows the walk-forward backtest against closing lines.

## Build the APK on this device

```bash
cd mobile/nba-edge-board
./build-device-apk.sh          # -> build-local/NBAEdge-debug.apk
```

Needs `ANDROID_JAR` (defaults to `$HOME/android-sdk/platforms/android-36/android.jar`)
and Termux `aapt2 d8 zipalign apksigner javac keytool`.

## Automatic updates

Two paths:

### Push-driven (preferred)

`.github/workflows/build-nba-edge-apk.yml` runs on every push to `main` that
touches `mobile/nba-edge-board/**`, `apps/nba-edge/**` or the workflow itself.
It builds the sideload APK from the pushed sources and publishes it as a
GitHub Release (`nba-edge-apk-<run number>`). Obtainium on the phone watches
the repo and installs/updates the app from the releases.

### Local (adb)

`update-device-apk.sh` keeps the sideloaded app in sync with the local sources:

- rebuilds only when `www/`, `android-src/`, `res/` or `build-device-apk.sh`
  changed (fingerprints kept in `build-local/`),
- skips files touched in the last 20 seconds (still being written), checks that
  the inline app script parses, and runs the parity test before building,
- installs the APK over adb when a device is connected (`adb install -r`) and
  logs everything to `build-local/update.log`.

The `NBA Edge app auto-update` automation runs it every 5 minutes. Installs need
wireless debugging to be connected; without it the APK is still rebuilt and the
install is retried on a later run.

## Tests

```bash
node tests/parity.test.js       # JS inference vs Python, 300 games
node tests/core.test.js         # de-vig, EV, book-vs-sharp comparison
```

## Honest limitations

- The backtest shows the model currently loses to the closing market on log
  loss; edges are leads to research, not guaranteed profit.
- Model state is as fresh as the last export; regenerate after games finish.
- Sideload APK only - Play submission needs a desktop Gradle/Capacitor build.
- Betting involves risk of loss.
