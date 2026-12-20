# AMGPICKZ Page Learner

A small learning loop for the AMGPICKZ Facebook page. It pulls post
performance from the Facebook Graph API, learns which post features earn
engagement, and recommends the next post's best mix.

It is **not** an LLM. Language models do not learn from clicks - this uses a
hierarchical bandit (per-feature running statistics with shrinkage and
Thompson sampling), which does.

## What it learns from

Every post is described by features:

| feature | values |
|---|---|
| media | photo / video / album / link / text |
| weekday | Mon … Sun |
| hour | night 0-5, morning 6-10, midday 11-14, afternoon 15-18, evening 19-22, late 23+ |
| length | short <80, medium 80-199, long 200-399, very long 400+ |
| hashtags | 0, 1, 2, 3+ |
| cta | yes / no (tap, watch, comment, share …) |
| question | yes / no |
| emoji | 0, 1-3, 4+ |
| topic:* | keywords found in the message |

The reward is a weighted engagement score per 1,000 people reached
(reactions 1, comments 2, shares 3, clicks 1, video views 0.2 - configurable
in `config.json`).

## No developer account needed

You can feed the learner without any Meta app or token:

```bash
# log a post you published from the Facebook app
python3 learner.py log --message "AMGPICKZ picks tonight" --media photo \
  --reach 1200 --reactions 40 --comments 5 --shares 2 --clicks 10

# or export insights from the page (Professional dashboard -> Insights -> Export)
python3 learner.py import-csv insights.csv
```

Numbers are visible on each post in the Facebook app ("View insights").
Even a handful of logged posts is enough for `learn` to start ranking features.

## Setup with the Graph API (optional, automatic)

1. Create a Meta app at <https://developers.facebook.com> (type: Business).
2. In Graph API Explorer get a **user token** with:
   `pages_show_list`, `pages_read_engagement`, `read_insights`.
3. Exchange it for a long-lived **page token**:
   `GET /{page-id}?fields=access_token` (use the user token).
4. Save the page token on the phone - never in this repo:
   ```bash
   mkdir -p ~/.amgpickz && printf '%s' 'YOUR_PAGE_TOKEN' > ~/.amgpickz/fb_token
   chmod 600 ~/.amgpickz/fb_token
   ```
5. Optional: copy `config.example.json` to `config.json` and set `page_id`.

## Use

```bash
python3 learner.py pull --fill   # fetch posts + insights
python3 learner.py learn        # rebuild the model
python3 learner.py report      # what is working (with sample sizes)
python3 learner.py next        # recommended next post
python3 learner.py selftest    # prove it learns planted winners
```

No token yet? Export insights from Facebook and import them:

```bash
python3 learner.py import-csv insights.csv
```

## Content drafts (content.py)

ESPN-powered post drafts so the page gives value even when nobody opens the app:

```bash
python3 content.py slate  --sport nba    # today's games + tip times
python3 content.py recap  --sport nba    # finals from today
python3 content.py wire   --sport nba    # ESPN headlines with links
python3 content.py digest --sport nba    # wire + slate in one draft
python3 content.py all                  # slate across every sport
```

Scores and facts are free to post; headlines are quoted briefly with a link
back to ESPN - no article text or highlight video is copied.

## Post bot (postbot.py)

```bash
python3 postbot.py today        # every draft for today -> drafts/digest-<date>.md
python3 postbot.py tick         # one new emoji-led post with its link/stat
python3 postbot.py tick --dry-run
```

`tick` never repeats an item: a per-day state file (`data/bot_state.json`)
remembers what was already drafted, and items rotate across sports
(wire headline + ESPN link, finals with margin/total, tonight's slate).
An automation runs `tick` every 7 minutes and appends to the day's file.

## App update posts (updatebot.py)

Everything shipped in this repo can also reach the page. `updatebot.py`
walks the git history of the app (`mobile/player-props-board`), keeps the
user-facing commits (feat / fix / perf), and writes a short Facebook post:

```bash
python3 updatebot.py draft            # new app commits -> drafts/<date>.md + queue
python3 updatebot.py draft --dry-run  # preview only
python3 updatebot.py pending          # what is waiting to go out
python3 updatebot.py publish          # post the queue to the page (needs token)
python3 updatebot.py posted           # you posted them by hand - clear the queue
```

The first `draft` covers the five most recent app commits; after that it
only picks up what is new since the last run. Posting uses the same page
token setup as the learner (`~/.amgpickz/fb_token` + `page_id` in
`config.json`); without a token it stays drafts you paste into the Facebook
app.

## Post cards (postcard.py)

Turns one ESPN story into a branded 1080x1350 image plus a paragraph caption:

```bash
python3 postcard.py make --sport nba
python3 postcard.py make --sport nfl --index 2 --art drafts/cards/art-nfl.jpg
```

The card carries the kicker, the headline, a sourced ESPN meta line, an
optional read card (our own take on the story, never the wire's text), sport
line-art, a big final score when the headline is a result, and the brand
block. `--art` uses any
image as the background (e.g. one made with `tools/gen_image.py` when the
harness image tool has no credential). Output lands in `drafts/cards/` and
mirrors to `/sdcard/Download/amgpickz-drafts/cards/`.

## Posters (poster.py)

Broadcast-style graphics from real data - the "Bleacher Report / ESPN" look:

```bash
python3 poster.py score --sport nba            # hero final + rest of the slate
python3 poster.py breaking --sport nba         # giant stacked headline
python3 poster.py quote --sport nba --quote "..." --who "Ja Morant on Nikola Jokic"
```

`quote` never invents words: pass a real quote, or it searches the ESPN wire
text for a quoted line and attributes it to ESPN. The closing words take the
wave gradient (`--accent N` controls how many).

- `score`: hero image panel, team badges in each club's own colors with their
  logo, huge scores, FINAL chip with the margin, a gradient ribbon with the
  winner, and the rest of the day's finals.
- `breaking`: BREAKING ribbon, auto-fitted stacked headline (last lines in the
  wave gradient), engagement strip.

Art comes from `assets/art/<sport>.jpg` automatically (generated with
`tools/gen_image.py`; the sport line-art is used when a file is missing), or
pass `--art` for a specific image. All numbers come from the ESPN scoreboard
and all headlines from the ESPN wire. Output mirrors to
`/sdcard/Download/amgpickz-drafts/cards/`.

## Breaking news (breaking.py)

Fresh sports news -> a post with a real photo:

```bash
python3 breaking.py list  --hours 3                  # fresh stories + photo source
python3 breaking.py make  --hours 3                  # one story -> poster + caption
python3 breaking.py make  --source feeds --index 4   # CBS/Yahoo/MLB.com/ESPN feeds
python3 breaking.py make  --index 2 --hook "our own headline"
python3 breaking.py make  --text-only                # caption only, no card image
python3 breaking.py watch --hours 1                  # every fresh story (max 3)
```

Sources: the ESPN API per sport plus the public RSS feeds of ESPN, CBS
Sports, Yahoo Sports and MLB.com (`FEEDS` in content.py; NFL.com and
Bleacher Report no longer publish one). It keeps stories from the last N
hours, skipping video clips, and picks a real image: the story's own photo,
otherwise the ESPN headshot of the player named in the headline, otherwise
the sport art. The poster shows the headline (or your `--hook`), a ribbon
that says BREAKING only for the last 90 minutes (THE WIRE after that), and an
opinion-driving question; the caption carries the trimmed headline, our own
read and the question, plus the source and link - the wire's article text is
never copied. `--text-only` writes just the caption (headline + our read +
question), no card image, for a plain text post. Google
Images is deliberately not used: it blocks automation and its results are
not free to reuse.

Every card also lands in `/sdcard/Download/amgpickz-drafts/cards/` next to
its `.txt` caption, and `index.html` there is a gallery of the newest posts:
each one shows the image when there is one, its headline and description, and
has **Save image** (cards only), **Post to Facebook**, **Share text** and
**Copy caption** buttons - so a post can go out from the phone in one pass
without
hunting for the file. Facebook drops the text from an image share, so Post to
Facebook puts the caption on the clipboard first and opens the share sheet
with the image: pick Facebook, attach the image, long-press the text box and
paste. When the browser cannot share files, it saves the image and opens
Facebook instead. Share text sends only the caption, and tapping the post
text selects it for the system Copy menu.
Pin the gallery to the home screen and refresh it by running any `make` /
`watch` command again.

## Our own spin (spin.py)

Captions are written, not copied. `spin.py` reads a story only to classify it
(trade, injury, signing, coaching, draft, playoffs, record, legal, offseason,
result) and then picks a take from its own phrase banks, plus an optional
watch line. The wire headline stays as the factual hook with its packaging
("Sources:", "Report:") trimmed - nothing the wire wrote ends up in the post.
`breaking.py` and `postcard.py` both use it for the caption and the read card
on the image.

## Auto poster (autopost.py)

Posts to the page on a timer, one item per tick - app updates first, then
mostly ESPN sports, with world news capped at one post in four (and only
sports-related world news at that) - and never repeats an item:

```bash
python3 autopost.py once --dry-run  # show what would go out
python3 autopost.py once            # post one item now
python3 autopost.py run             # keep posting every 4 minutes
python3 autopost.py run --every 15 --max-per-day 40
python3 autopost.py status          # what was posted today
```

Run it in the background on the phone:

```bash
nohup python3 autopost.py run >/dev/null 2>&1 &
```

No token? Plan instead and schedule the posts in Meta Business Suite (free, no
developer account):

```bash
python3 autopost.py plan --count 12 --every 4 --start 08:00
```

That writes `drafts/business-suite-<date>.md` with timed blocks you paste into
Business Suite's scheduler; items are never planned twice.

It needs the same page token setup as `publish` above (`~/.amgpickz/fb_token`
+ `page_id` in `config.json`) to post by itself; without it, it refuses to
post and says what is missing. Note that every 4 minutes is ~360 posts a day -
`--max-per-day` and a slower `--every` keep followers (and Facebook's rate
limits) happy.

## Ephemeral drafts (ephemeral.py)

Every file the bots write - the day's draft file, card images and captions,
their `/sdcard` mirrors - expires 1 hour after the bot's last write if you
never used it. The check runs at the start of each bot run (the autopost
tick, `postbot.py tick`, `breaking.py make`, ...), so no extra
daemon is needed:

- you edited the file (or its mirror) since the bot wrote it -> kept for good
- the bot wrote again before the deadline -> the window restarts, there is
  fresh content you have not seen
- nothing touched it for 60 minutes -> the file and its mirror are deleted

Reading or copying a file does not change it on Android (access times are
usually disabled), so a read-only glance cannot be detected - edit or move
the file if you want to keep it.

```bash
python3 ephemeral.py list     # what is tracked, with the time left
python3 ephemeral.py check    # run the expiry check now
```

## World news (worldnews.py)

Headlines from every region, not just sports - Africa, Europe, the Americas,
Asia, the Middle East, California, plus tech, business, entertainment and
sport - from public RSS/Atom feeds (BBC, Al Jazeera, DW, France 24, Euronews,
Guardian, NYT, Washington Post, LA Times, IOL, AllAfrica, The Africa Report,
Premium Times, Japan Times, SCMP, Times of India, ABC Australia, ESPN, Sky
Sports, The Verge, Ars Technica, CNBC, Variety):

```bash
python3 worldnews.py sources               # every feed it reads
python3 worldnews.py fetch --hours 12      # fresh stories, newest first
python3 worldnews.py fetch --region Africa
python3 worldnews.py tick                 # one story -> caption + card + draft
python3 worldnews.py tick --dry-run       # caption only, nothing written
python3 worldnews.py batch --count 6      # six stories at once
python3 worldnews.py batch --count 3 --reel   # cards plus 12s vertical reels
python3 worldnews.py status              # seen count, feed health, today's file
```

It never repeats a story (per-day state in `data/worldnews_state.json`),
collapses the same story coming from several outlets, and round-robins regions
so one chatty feed cannot crowd out the rest of the world. Feed results are
cached for 10 minutes so the autoposter can tick cheaply.

Captions quote the headline as the factual hook, then add our own read and a
question - the outlet's article text is never copied, only linked. Cards are
1080x1350 (or 1080x1920 with `--format reel`) and each one ships with its
`.txt` caption next to it, so it also shows up in the cards gallery with its
share buttons. `autopost.py` pulls the news queue after app updates and before
ESPN, so a tick posts worldwide news too.

Strategy notes for the page (what actually pays in 2026, what formats get
demonetized, why originality matters for a faceless page) are in
[FACEBOOK-MONETIZATION-2026.md](FACEBOOK-MONETIZATION-2026.md).

## Reels (reel.py)

Turns any card into a vertical video - 12 seconds of slow push-in, padded to
1080x1920, faded in and out, H.264. Facebook shares every video as a Reel and a
monetizable Reel is at least 10 seconds, so the default clears the bar:

```bash
python3 reel.py make --card drafts/cards/news-abc123-feed.jpg
python3 reel.py make --card card.jpg --seconds 15 --audio track.mp3
python3 reel.py batch --count 3          # newest cards -> reels
python3 reel.py batch --format reel      # only the 1080x1920 reel cards
```

Output goes to `drafts/reels/` and mirrors to
`/sdcard/Download/amgpickz-drafts/reels/`. Needs `ffmpeg`.

## Keeping it updated

Run `pull && learn` on a schedule (daily is plenty). Insights are aggregated
by Facebook - per-visitor clicks or time-on-page are not available to apps -
but reach, clicks, reactions, comments, shares and video watch time are
enough to learn what works.

`data/` (your metrics) and the token are gitignored.
