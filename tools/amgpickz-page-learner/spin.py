#!/usr/bin/env python3
"""AMGPICKZ Spin - our own take on a wire story.

The wire supplies the facts; the post is written in our voice. `story(s)`
returns

  title - the headline with wire filler trimmed (the facts stay, the
          "Sources:" / "Report:" packaging goes)
  blurb - one or two sentences of our read, picked from the phrase banks
          below from the story's subject so the same angle does not repeat

`summary(s)` quotes the short description the wire publishes with the
headline (two or three sentences) so a post can lead with the actual story.
The article body is never fetched or copied.
"""
import hashlib
import html
import re

# Most specific first: the first matching category drives the take.
CATEGORIES = [
    ("legal", r"guilty|suspend|fined|fine\b|investigat|cap circumvention|"
              r"violation|lawsuit|arrest|banned|penalt|tamper"),
    ("injury", r"injur|surgery|torn|fractur|sidelin|out for|questionable|"
               r"concussion|hamstring|\bacl\b|achilles|sprain|illness"),
    ("trade", r"\btrade|traded|trading|acquire|acquired|swap|deal for"),
    ("signing", r"\bsign|signed|signing|contract|extension|waive|released?\b|"
                r"free agent|restructur|overpay"),
    ("coaching", r"coach|fired|fire\b|hire|hired|interim|hot seat|resign"),
    ("draft", r"\bdraft|pick\b|prospect|lottery|combine|mock"),
    ("playoffs", r"playoff|postseason|clinch|eliminat|seed\b|wild card|"
                 r"championship|\bcfp\b|march madness|bowl game|\bfinals\b"),
    ("record", r"\brecord|history|youngest|oldest|career[- ]high|all[- ]time|"
               r"milestone|first to"),
    ("offseason", r"offseason|what.s next|questions|needs\b|upgrade|rumor"),
    ("result", r"\bwins?\b|\bwinning\b|\bbeats?\b|upset|comeback|rally|"
               r"buzzer|rout|sweep|edges?d?\b|outlast|tops?\b|\bdefeats?\b|"
               r"loss\b|loses?\b|drops?\b|holds? off|falls? to|knocks? off|"
               r"survives?\b|downs\b"),
]

TAKES = {
    "legal": [
        "Cap math is unforgiving. Intent rarely matters once the number is on the books.",
        "The finding is the headline. The punishment is the part that moves the standings.",
        "Every investigation leaks slowly, and the roster has to live in the fog while it does.",
        "There's the ruling, the appeal, and the version everyone remembers in five years. We're on step one.",
        "Rules stories always end the same way: someone pays, and the roster changes shape.",
        "The league has the ledger. The team has the argument. History says the ledger wins.",
    ],
    "injury": [
        "Injuries are where depth charts stop being theory and start being the whole season.",
        "The medical report is the headline. The next five games are the real story.",
        "One body changes everything: rotations, matchups, and how brave the coach can be.",
        "Every injury story is secretly a roster story - who gets the minutes now?",
        "You don't replace a player like this. You rewire what you ask everyone else to do.",
        "Health is the quietest variable in every prediction, and the loudest one after the fact.",
    ],
    "trade": [
        "Trades get graded on paper, but they're really about fit - minutes, roles and egos all move at once.",
        "The team that wins a trade is usually the one that knew what it needed, not the one that got the best name.",
        "A deal resets expectations for everyone involved. That's the part the highlight package never covers.",
        "You can win a trade in December and lose it by March. Fit changes the math that fast.",
        "Both sides can feel good today. The standings will pick a winner soon enough.",
        "The press release says one thing. The rotation says everything.",
    ],
    "signing": [
        "Money is easy to spend. The harder question is the role they're walking into.",
        "Signings are never about the press release - they're about whether the minutes exist.",
        "A contract is a promise about the future. The fit is the fine print.",
        "The number gets the headlines. The scheme gets the credit.",
        "Every signing bets on a version of a player. The trick is knowing which version shows up.",
        "Roster spots are zero-sum: every hello is a goodbye somewhere else.",
    ],
    "coaching": [
        "Job talk is noise until the locker room agrees with it. Watch the players, not the press conference.",
        "Coaching questions are never just about the coach - they're about who gets blamed when the roster underperforms.",
        "Ownership runs two clocks at once: the season and the search. They rarely tick together.",
        "The best job-security argument in sports is a winning streak. The worst time to decide is the middle of one.",
        "A coach's seat is the most reported non-story in sports - until it isn't.",
        "The decision always gets made twice: once in the building, once in the press.",
    ],
    "draft": [
        "Draft grades in December are theater. Fit in three years is the real grade.",
        "Every pick is two bets: the player, and the plan around him.",
        "The best pick isn't always the best prospect - it's the one who makes everyone else easier to play.",
        "Boards lie every year. Roles tell the truth faster.",
        "You can't lose the draft on one pick, but you can lose a locker room on one fit.",
        "The tape is public. The interviews are where the draft actually moves.",
    ],
    "playoffs": [
        "Playoff math is simple. Playoff pressure is not.",
        "Seeds are a schedule, not a prophecy - but they decide who has to be brave first.",
        "Everything tightens now: rotations, margins, and the patience of everyone watching.",
        "The bracket doesn't care who was better in November.",
        "This is the part of the year where one bad quarter becomes a whole offseason.",
        "A playoff spot is a floor, not a ceiling. The question is who treats it like one.",
    ],
    "record": [
        "Records are strange: they feel historic in the moment and obvious in hindsight.",
        "The number is the souvenir. The consistency behind it is the story.",
        "Milestones are how we pretend we noticed all along.",
        "Worth remembering the context - records are a product of a team, a system and a window.",
        "History is a lagging indicator. This one was earned long before today.",
        "Every record is somebody's ceiling becoming somebody else's floor.",
    ],
    "offseason": [
        "Every offseason list looks smart until the first domino falls.",
        "The needs are obvious. The order is where teams get rich or stay stuck.",
        "Offseasons are won by teams that solve problems nobody has put on a list yet.",
        "Everyone can see the hole. The hard part is agreeing on what fills it.",
        "Plans are cheap in December. Moves decide everything.",
        "The best offseason move is often the one that never makes the highlight shows.",
    ],
    "result": [
        "One game is a data point, not a verdict - but this one is loud.",
        "The scoreboard settled it. The tape might argue.",
        "Wins like this buy belief, and belief is the currency of the next month.",
        "You can't bank a win, but you can build on one.",
        "The margin says a lot. The way they got it says more.",
        "Momentum is real until it isn't. That's the whole sport in one sentence.",
    ],
    "general": [
        "The headline is the easy part. What happens next is the story.",
        "Every wire story is a decision hiding in plain sight. We're watching the follow-through.",
        "Context ages faster than facts. Here's what we're watching.",
        "There's always a second story under the first one.",
        "Today it's news. Tomorrow it's a trend, or a footnote.",
        "The league moves fast. The reasons usually move slow.",
    ],
}

# Optional second sentence: short, category-independent, never adds facts.
WATCH = [
    "The next move is the tell.",
    "Watch the follow-up, not the headline.",
    "We'll know more in a week - the roster always answers.",
    "That's the part the standings will settle.",
    "Everything else is commentary.",
    "The tape will tell us what the quote won't.",
]

LEADINS = ["", "", "", "Our read: ", "The way we see it: ", "Worth saying: "]

# Wire packaging that is not part of the story.
FILLER = [
    r"^sources?\s*[:,-]\s*",
    r"^reports?\s*[:,-]\s*",
    r"^sources say\s*[:,]?\s*",
    r"^breaking\s*[:,-]\s*",
    r"^update\s*[:,-]\s*",
    r"^ap\s*[:,-]\s*",
]
SUFFIX = r"\s*[-|]\s*(espn|cbs sports|yahoo sports|mlb\.com|reuters|ap)$"

# The wire's own summary, quoted short under the headline (never the article).
SUMMARY_SENTENCES = 3
SUMMARY_CHARS = 320
_ABBR = re.compile(r"\b(?:mr|mrs|ms|dr|jr|sr|st|vs|no|inc|co|u\.s|e\.g|i\.e|a\.m|p\.m)\.$", re.I)
_BOILER = re.compile(r"\s*(?:read more.*|click here.*|watch:.*)$", re.I)
_CREDIT = re.compile(r"\s*[-|·]\s*(?:espn|ap|reuters|cbs sports|yahoo sports|mlb\.com)\s*$", re.I)


def _seed(text):
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16)


def _pick(options, seed):
    return options[seed % len(options)]


def categories(s):
    """Every category the story matches, most specific first."""
    hay = ((s.get("headline") or "") + " " + (s.get("description") or "")).lower()
    return [name for name, pat in CATEGORIES if re.search(pat, hay)]


def title(s):
    """The wire headline with its packaging trimmed - facts intact."""
    t = (s.get("hook") or s.get("headline") or "").strip()
    for pat in FILLER:
        t = re.sub(pat, "", t, flags=re.I)
    t = re.sub(SUFFIX, "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t or "Fresh off the wire"


def blurb(s):
    """Our own read, in one or two sentences, from the phrase banks."""
    cats = categories(s) or ["general"]
    seed = _seed(s.get("url") or s.get("headline") or "")
    lines = [_pick(TAKES[cats[0]], seed)]
    if (seed >> 5) % 3 == 0:
        lines.append(_pick(WATCH, seed >> 9))
    else:
        lead = _pick(LEADINS, seed >> 9)
        if lead:
            lines[0] = lead + lines[0][0].lower() + lines[0][1:]
    return " ".join(lines)


def _sentences(text):
    """Split into sentences, gluing back ones that end on an abbreviation."""
    out = []
    for part in re.split(r"(?<=[.!?])\s+", text):
        part = part.strip()
        if not part:
            continue
        if out and _ABBR.search(out[-1]):
            out[-1] += " " + part
        else:
            out.append(part)
    return out


def summary(s, max_sentences=SUMMARY_SENTENCES, max_chars=SUMMARY_CHARS):
    """Two or three sentences of the wire's summary, clean and quoted short.

    Only the description the feed publishes next to the headline is used -
    the article itself is never fetched. HTML, source credits and "read more"
    packaging are stripped, and the text stops on a sentence boundary.
    """
    text = html.unescape(re.sub(r"<[^>]+>", " ", s.get("description") or ""))
    text = _CREDIT.sub("", re.sub(r"\s+", " ", text).strip())
    text = _BOILER.sub("", text).strip()
    for pat in FILLER:
        text = re.sub(pat, "", text, flags=re.I)
    picked = []
    for sent in _sentences(text):
        if picked and (len(picked) >= max_sentences or
                       len(" ".join(picked + [sent])) > max_chars):
            break
        picked.append(sent)
    out = " ".join(picked).strip()
    if out and out[-1] not in ".!?\"'”’":
        out += "."
    return out


def story(s):
    return {"title": title(s), "blurb": blurb(s)}
