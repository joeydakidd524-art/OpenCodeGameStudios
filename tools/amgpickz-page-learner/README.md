# AMGPICKZ Breaking Drafts + Page Learner

Restored subset of the page toolkit: the breaking-news card generator and the
engagement learner. Posting is manual - cards are drafts you publish from the
Facebook app.

## Breaking cards (`breaking.py`)

Fresh sports stories from the ESPN wire (plus RSS feeds) rendered as an
AMGPICKZ BREAKING card with a caption and an engagement question.

```bash
python3 breaking.py list  --hours 6            # fresh stories with their photo source
python3 breaking.py make  --hours 2            # newest unseen story -> card + caption
python3 breaking.py auto  --hours 2            # gap-aware: urgent ESPN news jumps the queue
python3 breaking.py watch --hours 1            # every unseen fresh story (bounded)
```

`auto` is what the automation runs: it writes one card at most every `--gap`
minutes (default 10), but a serious ESPN breaking story (injury, firing,
death, no-hitter, blockbuster trade ...) is posted immediately instead,
with a `--cooldown` (default 5 minutes) between urgent cards. Only stories
from the last `--urgent-hours` (default 45 minutes) can count as urgent.

Cards and captions land in `drafts/cards/` and are exported to
`/sdcard/Download/amgpickz-drafts/cards/` (open `index.html` there for the
gallery). Drafts expire after two hours (`ephemeral.py`). Promo, odds and
betting-pick headlines are filtered out.

An automation ("AMGPICKZ breaking draft (every 5 min)") runs
`breaking.py make --hours 2` every 5 minutes; its log is `data/cron.log`.

## Reels (`reel.py`)

Every card can become a 12-second vertical reel (1080x1920, slow push-in,
fade in/out) - what Facebook treats as a Reel:

```bash
python3 reel.py make  --card drafts/cards/<card>.jpg   # one card -> one reel
python3 reel.py make  --card <card>.jpg --seconds 15 --audio track.mp3
python3 reel.py batch --count 2                        # newest cards -> reels
```

Reels land next to the cards (also mirrored to Download) and show up in the
posts app with a video player, a Save video button and the card's caption
for Post to Facebook. A "AMGPICKZ reel render (every 30 min)" automation
keeps rendering the newest cards; already-rendered cards are skipped.
Needs ffmpeg on PATH.

## Learner (`learner.py`)

A hierarchical bandit that learns which post features earn engagement. It
needs no developer account:

```bash
# log a post you published
python3 learner.py log --message "..." --media photo \
  --reach 1200 --reactions 40 --comments 5 --shares 2 --clicks 10

# or import an insights CSV exported from the page dashboard
python3 learner.py import-csv insights.csv

python3 learner.py learn     # rebuild the model
python3 learner.py report    # what is working, with sample sizes
python3 learner.py next      # recommended next post
```

Every card you share from the AMGPICKZ Posts app is appended to
`Download/amgpickz-drafts/posted.log`. Bring those in and fill their numbers
from the Facebook app (View insights):

```bash
python3 learner.py import-posted          # shared cards -> pending posts
python3 learner.py pending               # which ones still need numbers
python3 learner.py log --card <name> --reach 400 --reactions 5 --comments 2 --shares 1
```

Automatic insight pulls (`learner.py pull`) need a Facebook page token saved
at `~/.amgpickz/fb_token` - the old token was deleted and must be re-created
by the page owner if wanted. `config.example.json` documents the optional
`page_id`.

## Requirements

Python 3 with Pillow (`python3 -m pip install pillow`).
