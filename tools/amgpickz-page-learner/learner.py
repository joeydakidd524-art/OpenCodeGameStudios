#!/usr/bin/env python3
"""AMGPICKZ Page Learner.

A small, dependency-free learning loop for the AMGPICKZ Facebook page:

  pull    -> fetch posts + insights from the Facebook Graph API
  learn   -> rebuild the model from everything stored
  next    -> recommend the feature mix for the next post (Thompson sampling)
  report  -> what is working, with sample sizes and confidence
  import-csv -> ingest a Page Insights export instead of the API
  selftest -> prove the learner finds planted winners on synthetic data

The model is a hierarchical Beta/Normal bandit over post features (media,
weekday, hour bucket, length, hashtags, CTA, question, emoji, topic tags).
It is NOT an LLM: language models do not learn from clicks - this does.

Token: set AMGPICKZ_FB_TOKEN or save it to ~/.amgpickz/fb_token (chmod 600).
Never commit the token.
"""
import argparse
import csv
import json
import math
import os
import random
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
POSTS = DATA / "posts.jsonl"
MODEL = DATA / "model.json"
CONFIG = ROOT / "config.json"
# The posts app appends shared cards to posted.log here:
DRAFTS = Path("/sdcard/Download/amgpickz-drafts")
CARD_DIRS = [DRAFTS / "cards", ROOT / "drafts" / "cards"]
TOKEN_ENV = "AMGPICKZ_FB_TOKEN"
TOKEN_FILE = Path.home() / ".amgpickz" / "fb_token"

DEFAULT_METRICS = [
    "post_impressions_unique",
    "post_engaged_users",
    "post_clicks",
    "post_reactions_by_type_total",
]
DEFAULT_CONFIG = {
    "graph_version": "v23.0",
    "page_id": "",
    "metrics": DEFAULT_METRICS,
    "pull_limit": 100,
    "reward": {"reaction": 1, "comment": 2, "share": 3, "click": 1, "video_view": 0.2},
    "model": {"shrinkage": 3.0, "min_samples_for_confidence": 5},
}

STOP = set("""a an the and or but if then than that this these those is are was were be been being
to of in on at for from with by about into over under again very just so you your yours we our
it its he she they them his her their i me my mine not no yes do does did done can could should
would will may might must have has had get got go going new now today tomorrow yesterday more
most much many some any all out up down off one two three here there what when where who how why
which while as like via per vs v s t rt""".split())


# ------------------------------------------------------------------ basics
def die(msg, code=1):
    print("error: " + msg, file=sys.stderr)
    sys.exit(code)


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG.exists():
        try:
            cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
        except Exception as e:
            die(f"config.json is not valid JSON: {e}")
    return cfg


def load_token():
    tok = (os.environ.get(TOKEN_ENV) or "").strip()
    if not tok and TOKEN_FILE.exists():
        try:
            tok = TOKEN_FILE.read_text(encoding="utf-8").strip()
        except Exception:
            tok = ""
    return tok


def require_token():
    tok = load_token()
    if not tok:
        die(f"no Facebook token. Save one to {TOKEN_FILE} (chmod 600) or set {TOKEN_ENV}. See README.md.")
    return tok


# ------------------------------------------------------------------ graph api
class GraphError(RuntimeError):
    def __init__(self, message, code=None, status=None):
        super().__init__(message)
        self.code = code
        self.status = status


def graph_get(path, params, token, version, retries=3):
    """GET a Graph API path with the token, retrying rate limits."""
    url = "https://graph.facebook.com/" + version + "/" + path.lstrip("/")
    q = dict(params or {})
    q["access_token"] = token
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(q), timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8")
            except Exception:
                pass
            err = {}
            try:
                err = json.loads(body).get("error") or {}
            except Exception:
                pass
            code = err.get("code")
            msg = err.get("message") or (body[:300] or str(e))
            last = GraphError(msg, code, e.code)
            if code in (4, 17, 32, 613):  # rate limit
                time.sleep(20 * (attempt + 1))
                continue
            if e.code >= 500:
                time.sleep(3 * (attempt + 1))
                continue
            raise last
        except urllib.error.URLError as e:
            last = GraphError(str(e.reason))
            time.sleep(2 * (attempt + 1))
    raise last or GraphError("request failed")


def page_path(cfg):
    return cfg.get("page_id") or "me"


# ------------------------------------------------------------------ storage
def read_posts():
    out = {}
    if not POSTS.exists():
        return out
    with POSTS.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                p = json.loads(line)
            except Exception:
                continue
            if p.get("id"):
                out[str(p["id"])] = p
    return out


def write_posts(posts):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = POSTS.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for pid, p in posts.items():
            f.write(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n")
    tmp.replace(POSTS)


# ------------------------------------------------------------------ features
def parse_time(s):
    """Facebook returns '2026-12-20T09:03:00+0000' - keep the offset."""
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")
    except Exception:
        try:
            return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        except Exception:
            return None


def hour_bucket(dt):
    h = dt.hour
    if h < 6:
        return "night 0-5"
    if h < 11:
        return "morning 6-10"
    if h < 15:
        return "midday 11-14"
    if h < 19:
        return "afternoon 15-18"
    if h < 23:
        return "evening 19-22"
    return "late 23+"


def media_kind(post):
    att = (post.get("attachments") or {}).get("data") or []
    if att:
        a = att[0] or {}
        mt = str(a.get("media_type") or "").lower()
        ty = str(a.get("type") or "").lower()
        if mt == "video" or "video" in ty:
            return "video"
        if mt == "photo" or "photo" in ty or "image" in ty:
            return "photo"
        if mt == "album" or "album" in ty:
            return "album"
        if mt == "share" or "link" in ty or a.get("url"):
            return "link"
    if post.get("full_picture"):
        return "photo"
    return "text"


def message_of(post):
    return str(post.get("message") or "")


def hashtags_of(msg):
    return re.findall(r"#([A-Za-z0-9_]+)", msg or "")


def length_bucket(msg):
    n = len(msg)
    if n < 80:
        return "short <80"
    if n < 200:
        return "medium 80-199"
    if n < 400:
        return "long 200-399"
    return "very long 400+"


def has_cta(msg):
    return bool(re.search(r"\b(tap|click|watch|comment|share|follow|link|join|subscribe|drop|reply|dm|tag)\b", (msg or "").lower()))


def emoji_count(msg):
    return sum(1 for ch in (msg or "") if ord(ch) >= 0x1F000 or 0x2600 <= ord(ch) <= 0x27BF)


def emoji_bucket(n):
    return "0" if n == 0 else "1-3" if n <= 3 else "4+"


def topics_of(msg, limit=5):
    words = re.findall(r"[A-Za-z][A-Za-z0-9']+", (msg or "").lower())
    counts = {}
    for w in words:
        if len(w) < 3 or w in STOP:
            continue
        counts[w] = counts.get(w, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [w for w, _ in ranked[:limit]]


def features_of(post, cfg):
    dt = parse_time(post.get("created_time") or "")
    msg = message_of(post)
    feats = {
        "media": media_kind(post),
        "length": length_bucket(msg),
        "hashtags": str(min(3, len(hashtags_of(msg)))) if hashtags_of(msg) else "0",
        "cta": "yes" if has_cta(msg) else "no",
        "question": "yes" if "?" in msg else "no",
        "emoji": emoji_bucket(emoji_count(msg)),
        "hour": hour_bucket(dt) if dt else "unknown",
        "weekday": dt.strftime("%a") if dt else "unknown",
    }
    for t in topics_of(msg):
        feats["topic:" + t] = "yes"
    return feats


def counts_of(post):
    def num(v):
        try:
            return float(v or 0)
        except Exception:
            return 0.0
    reactions = num(post.get("reactions"))
    comments = num(post.get("comments"))
    shares = num(post.get("shares"))
    clicks = num((post.get("metrics") or {}).get("post_clicks"))
    if not reactions:
        m = (post.get("metrics") or {}).get("post_reactions_by_type_total") or {}
        if isinstance(m, dict):
            reactions = sum(num(v) for v in m.values())
    return {"reactions": reactions, "comments": comments, "shares": shares, "clicks": clicks}


def reward_of(post, cfg):
    """Composite engagement per 1k reached-people (or 1k impressions)."""
    c = counts_of(post)
    m = post.get("metrics") or {}
    reach = 0.0
    for k in ("post_impressions_unique", "post_impressions"):
        try:
            reach = float(m.get(k) or 0)
            if reach:
                break
        except Exception:
            pass
    if reach <= 0:
        reach = float(post.get("engaged_users") or 0) or 1000.0  # neutral fallback
    w = cfg.get("reward") or {}
    score = (c["reactions"] * w.get("reaction", 1)
             + c["comments"] * w.get("comment", 2)
             + c["shares"] * w.get("share", 3)
             + c["clicks"] * w.get("click", 1))
    try:
        score += float(m.get("post_video_views") or 0) * w.get("video_view", 0.2)
    except Exception:
        pass
    return 1000.0 * score / max(1.0, reach)


# ------------------------------------------------------------------ learning
class Stat:
    """Welford running stats with JSON round-trip."""
    __slots__ = ("n", "mean", "m2")

    def __init__(self, n=0, mean=0.0, m2=0.0):
        self.n, self.mean, self.m2 = n, mean, m2

    def add(self, x):
        self.n += 1
        d = x - self.mean
        self.mean += d / self.n
        self.m2 += d * (x - self.mean)

    @property
    def var(self):
        return self.m2 / (self.n - 1) if self.n > 1 else 0.0

    def to_json(self):
        return {"n": self.n, "mean": self.mean, "m2": self.m2}

    @staticmethod
    def from_json(d):
        return Stat(int(d.get("n", 0)), float(d.get("mean", 0)), float(d.get("m2", 0)))


def shrink(stat, prior_mean, prior_var, k):
    """Posterior mean/variance with a prior of weight k observations."""
    n = stat.n
    mean = (n * stat.mean + k * prior_mean) / (n + k)
    var = (stat.m2 + k * prior_var + n * k / (n + k) * (stat.mean - prior_mean) ** 2) / max(1.0, n + k - 1)
    return mean, max(var, 1e-9)


def learn_model(posts, cfg):
    rewards = [(log_reward(reward_of(p, cfg)), p) for p in posts.values()
               if p.get("id") and not p.get("pending")]
    if len(rewards) < 2:
        return None
    vals = [r for r, _ in rewards]
    prior_mean = statistics.fmean(vals)
    prior_var = statistics.variance(vals) if len(vals) > 1 else 1.0
    prior_var = max(prior_var, 1e-6)
    groups = {}
    for rv, p in rewards:
        for f, v in features_of(p, cfg).items():
            groups.setdefault(f, {}).setdefault(v, Stat()).add(rv)
    model = {"ts": time.time(), "n_posts": len(rewards), "prior": {"mean": prior_mean, "var": prior_var}, "features": {}}
    for f, values in groups.items():
        model["features"][f] = {v: st.to_json() for v, st in values.items()}
    return model


def log_reward(r):
    return math.log1p(max(0.0, r))


def load_model():
    if not MODEL.exists():
        return None
    try:
        return json.loads(MODEL.read_text(encoding="utf-8"))
    except Exception:
        return None


def save_model(model):
    DATA.mkdir(parents=True, exist_ok=True)
    MODEL.write_text(json.dumps(model, indent=2, sort_keys=True), encoding="utf-8")


def value_score(model, feature, value, cfg, rng, explore=True):
    """Thompson sample of a feature value's expected log reward."""
    if not model:
        return 0.0
    st = Stat.from_json(model["features"].get(feature, {}).get(value, {}))
    k = float((cfg.get("model") or {}).get("shrinkage", 3.0))
    mean, var = shrink(st, model["prior"]["mean"], model["prior"]["var"], k)
    if not explore:
        return mean
    return rng.gauss(mean, math.sqrt(var / max(1.0, st.n + 1)))


# ------------------------------------------------------------------ commands
def cmd_pull(args):
    cfg = load_config()
    token = require_token()
    version = cfg.get("graph_version") or "v23.0"
    page = page_path(cfg)
    metrics = cfg.get("metrics") or DEFAULT_METRICS
    fields = ("id,created_time,message,permalink_url,full_picture,"
              "attachments{media_type,type,url},"
              "reactions.summary(total_count),comments.summary(total_count),shares,"
              "insights.metric(" + ",".join(metrics) + ")")
    limit = int(args.limit or cfg.get("pull_limit") or 100)
    posts = read_posts()
    got = 0
    path = f"{page}/posts"
    params = {"fields": fields, "limit": min(limit, 100)}
    seen = 0
    while path and seen < limit:
        try:
            page_data = graph_get(path, params, token, version)
        except GraphError as e:
            if "insights" in fields:
                # some post types reject one metric - fall back to basic fields, then per-post insights
                print("insights field rejected (" + str(e) + "), falling back to per-post insights", file=sys.stderr)
                fields = "id,created_time,message,permalink_url,full_picture,attachments{media_type,type,url},reactions.summary(total_count),comments.summary(total_count),shares"
                params = {"fields": fields, "limit": min(limit, 100)}
                continue
            raise
        for raw in page_data.get("data") or []:
            if seen >= limit:
                break
            seen += 1
            pid = str(raw.get("id") or "")
            if not pid:
                continue
            rec = posts.get(pid) or {"id": pid, "first_seen": time.time()}
            rec.update({
                "created_time": raw.get("created_time") or rec.get("created_time"),
                "message": raw.get("message") or "",
                "permalink_url": raw.get("permalink_url") or "",
                "full_picture": raw.get("full_picture") or "",
                "attachments": raw.get("attachments") or {},
                "reactions": ((raw.get("reactions") or {}).get("summary") or {}).get("total_count", rec.get("reactions", 0)),
                "comments": ((raw.get("comments") or {}).get("summary") or {}).get("total_count", rec.get("comments", 0)),
                "shares": ((raw.get("shares") or {}).get("count", rec.get("shares", 0))),
                "engaged_users": raw.get("engaged_users"),
                "fetched_at": time.time(),
            })
            ins = ((raw.get("insights") or {}).get("data")) or []
            if ins:
                rec["metrics"] = {d.get("name"): (d.get("values") or [{}])[0].get("value") for d in ins if d.get("name")}
            posts[pid] = rec
            got += 1
        nxt = (((page_data.get("paging") or {}).get("next")) or "")
        if not nxt:
            break
        q = urllib.parse.parse_qs(urllib.parse.urlparse(nxt).query)
        path = urllib.parse.urlparse(nxt).path.replace("/" + version + "/", "", 1).lstrip("/")
        params = {k: v[0] for k, v in q.items() if k != "access_token"}
    # per-post insights for anything that came without metrics
    missing = [p for p in posts.values() if not p.get("metrics")]
    if missing and args.fill:
        for p in missing[:limit]:
            for metric in metrics:
                try:
                    d = graph_get(f"{p['id']}/insights", {"metric": metric}, token, version)
                    for item in d.get("data") or []:
                        p.setdefault("metrics", {})[item.get("name")] = (item.get("values") or [{}])[0].get("value")
                except GraphError:
                    continue
    write_posts(posts)
    print(f"pulled {got} posts, stored {len(posts)} total -> {POSTS}")
    if got:
        print("next: python3 learner.py learn")


def cmd_learn(args):
    cfg = load_config()
    posts = read_posts()
    model = learn_model(posts, cfg)
    if not model:
        die("need at least 2 stored posts with metrics - run pull first")
    save_model(model)
    print(f"learned from {model['n_posts']} posts across {len(model['features'])} feature groups -> {MODEL}")


def cmd_report(args):
    cfg = load_config()
    model = load_model()
    if not model:
        die("no model yet - run learn")
    min_n = int((cfg.get("model") or {}).get("min_samples_for_confidence", 5))
    pm = model["prior"]["mean"]
    print(f"AMGPICKZ Page Learner - {model['n_posts']} posts, base log-reward {pm:.3f}")
    print("lift = posterior mean vs base (shrunk); low n = wide uncertainty\n")
    for feature in sorted(model["features"]):
        values = model["features"][feature]
        rows = []
        for v, d in values.items():
            st = Stat.from_json(d)
            mean, _ = shrink(st, pm, model["prior"]["var"], float((cfg.get("model") or {}).get("shrinkage", 3.0)))
            rows.append((mean, v, st.n))
        rows.sort(reverse=True)
        top = rows[:4]
        print(feature)
        for mean, v, n in top:
            lift = (math.exp(mean - pm) - 1) * 100
            conf = "" if n >= min_n else "  (low sample)"
            print(f"   {v:<22} n={n:<3} lift {lift:+6.1f}%{conf}")
        print()


def cmd_next(args):
    cfg = load_config()
    model = load_model()
    if not model:
        die("no model yet - run learn")
    rng = random.Random(args.seed if args.seed is not None else time.time_ns())
    pick = {}
    for feature in model["features"]:
        if feature.startswith("topic:"):
            continue
        best, best_s = None, -1e9
        for value in model["features"][feature]:
            s = value_score(model, feature, value, cfg, rng)
            if s > best_s:
                best, best_s = value, s
        if best:
            pick[feature] = best
    topics = []
    for feature in model["features"]:
        if feature.startswith("topic:"):
            topics.append((value_score(model, feature, "yes", cfg, rng), feature.split(":", 1)[1]))
    topics.sort(reverse=True)
    print("Recommended next post (Thompson sample):")
    for f in ("media", "weekday", "hour", "length", "hashtags", "cta", "question", "emoji"):
        if f in pick:
            print(f"  {f:<10} {pick[f]}")
    if topics:
        print("  topics     " + ", ".join(t for _, t in topics[:5]))
    if args.json:
        print(json.dumps({"pick": pick, "topics": [t for _, t in topics[:5]]}, indent=2))


def card_caption(name):
    """The caption of a draft card: the pending post record first, then the .txt next to it."""
    base = re.sub(r"\.jpe?g$", "", name or "")
    rec = read_posts().get(name)
    if rec and rec.get("message"):
        return rec["message"]
    for d in CARD_DIRS:
        cap = d / (base + ".txt")
        if cap.is_file():
            try:
                return cap.read_text(encoding="utf-8").strip()
            except Exception:
                continue
    return ""


def cmd_log(args):
    """Record one post by hand - no developer account, no token."""
    cfg = load_config()
    posts = read_posts()
    ts = time.time()
    ptime = args.time or datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")
    pid = args.id or args.card or ("manual-%d" % time.time_ns())
    rec = posts.get(pid) or {"id": pid, "first_seen": ts}
    rec.pop("pending", None)
    rec.update({
        "created_time": ptime,
        "message": (card_caption(args.card) if args.card else "") or args.message or "",
        "attachments": {"data": [{"media_type": args.media}]} if args.media else {},
        "reactions": args.reactions,
        "comments": args.comments,
        "shares": args.shares,
        "metrics": {
            "post_impressions_unique": args.reach,
            "post_clicks": args.clicks,
            "post_video_views": args.video_views,
        },
        "fetched_at": ts,
    })
    posts[pid] = rec
    write_posts(posts)
    print(f"logged {pid} - {len(posts)} posts stored -> {POSTS}")


def cmd_import_csv(args):
    cfg = load_config()
    posts = read_posts()
    n = 0
    with open(args.path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            low = {str(k).strip().lower(): v for k, v in row.items()}
            pid = low.get("post id") or low.get("post_id") or low.get("id") or ""
            if not pid:
                continue
            rec = posts.get(pid) or {"id": pid, "first_seen": time.time()}
            rec["message"] = low.get("message") or low.get("post") or rec.get("message", "")
            created = low.get("created") or low.get("time") or low.get("date") or ""
            if created:
                rec["created_time"] = created
            metrics = dict(rec.get("metrics") or {})

            def first(*names):
                for nm in names:
                    if low.get(nm) not in (None, ""):
                        try:
                            return float(str(low[nm]).replace(",", ""))
                        except Exception:
                            pass
                return None
            reach = first("reach", "impressions", "post impressions", "post_impressions_unique")
            if reach is not None:
                metrics["post_impressions_unique"] = reach
            reactions = first("reactions", "likes", "reactions, comments and shares")
            comments = first("comments")
            shares = first("shares")
            clicks = first("clicks", "link clicks", "post clicks")
            if reactions is not None:
                rec["reactions"] = reactions
            if comments is not None:
                rec["comments"] = comments
            if shares is not None:
                rec["shares"] = shares
            if clicks is not None:
                metrics["post_clicks"] = clicks
            rec["metrics"] = metrics
            rec["fetched_at"] = time.time()
            posts[pid] = rec
            n += 1
    write_posts(posts)
    print(f"imported {n} rows, stored {len(posts)} posts -> {POSTS}")


def cmd_import_posted(args):
    """Pull cards shared from the posts app (posted.log) in as pending posts."""
    log = DRAFTS / "posted.log"
    if not log.is_file():
        print(f"no posted log at {log} - share a card from the AMGPICKZ Posts app first")
        return
    posts = read_posts()
    added = 0
    for line in log.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except Exception:
            continue
        pid = str(e.get("name") or "")
        if not pid or pid in posts:
            continue
        ts = float(e.get("ts") or time.time())
        posts[pid] = {
            "id": pid,
            "first_seen": time.time(),
            "created_time": datetime.fromtimestamp(ts).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z"),
            "message": e.get("caption") or card_caption(pid),
            "attachments": {"data": [{"media_type": "photo"}]},
            "pending": True,
        }
        added += 1
    write_posts(posts)
    print(f"imported {added} shared card(s) as pending")
    print("fill in the numbers with: learner.py log --card <name> --reach ... --reactions ... --comments ... --shares ...")


def cmd_pending(args):
    pend = [p for p in read_posts().values() if p.get("pending")]
    if not pend:
        print("nothing pending")
        return
    for p in pend:
        first = (p.get("message") or "").splitlines()
        print(f"{p['id']}  {p.get('created_time', '')}  {(first[0] if first else '')[:70]}")


def cmd_selftest(args):
    rng = random.Random(7)
    cfg = load_config()
    fake = {}
    for i in range(400):
        media = "video" if rng.random() < .5 else "photo"
        weekday = "Tue" if rng.random() < .5 else "Sat"
        base = 20.0
        if media == "video":
            base *= 2.2
        if weekday == "Tue":
            base *= 1.6
        score = max(0.5, rng.gauss(base, 3.0))
        fake[str(i)] = {
            "id": f"p{i}",
            "created_time": f"2026-01-06T19:00:00+0000" if weekday == "Tue" else f"2026-01-10T12:00:00+0000",
            "message": "AMGPICKZ picks tonight " + ("#nba" if rng.random() < .5 else ""),
            "attachments": {"data": [{"media_type": media}]},
            "reactions": int(score),
            "comments": 1,
            "shares": 1,
            "metrics": {"post_impressions_unique": 1000, "post_clicks": int(score / 2)},
        }
    # Tue is 2026-01-06, Sat is 2026-01-10
    model = learn_model(fake, cfg)
    assert model, "model built"
    pm = model["prior"]["mean"]
    shrink_k = float(cfg["model"]["shrinkage"])
    media_mean, _ = shrink(Stat.from_json(model["features"]["media"]["video"]), pm, model["prior"]["var"], shrink_k)
    photo_mean, _ = shrink(Stat.from_json(model["features"]["media"]["photo"]), pm, model["prior"]["var"], shrink_k)
    day_mean, _ = shrink(Stat.from_json(model["features"]["weekday"]["Tue"]), pm, model["prior"]["var"], shrink_k)
    sat_mean, _ = shrink(Stat.from_json(model["features"]["weekday"]["Sat"]), pm, model["prior"]["var"], shrink_k)
    checks = [
        ("video beats photo", media_mean > photo_mean),
        ("Tuesday beats Saturday", day_mean > sat_mean),
    ]
    ok = True
    for name, cond in checks:
        print(("PASS " if cond else "FAIL ") + name)
        ok = ok and cond
    if not ok:
        sys.exit(1)
    print("selftest passed")


# ------------------------------------------------------------------ cli
def main():
    ap = argparse.ArgumentParser(description="AMGPICKZ Page Learner")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("pull", help="fetch posts + insights from the Graph API")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--fill", action="store_true", help="fetch per-post insights when the batch field fails")
    p.set_defaults(fn=cmd_pull)

    p = sub.add_parser("learn", help="rebuild the model from stored posts")
    p.set_defaults(fn=cmd_learn)

    p = sub.add_parser("report", help="show what is working")
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("next", help="recommend the next post's feature mix")
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_next)

    p = sub.add_parser("log", help="record one post by hand (no developer account needed)")
    p.add_argument("--message", default="")
    p.add_argument("--card", default="", help="draft card file name - the caption is read from it")
    p.add_argument("--media", choices=["photo", "video", "album", "link", "text"], default="photo")
    p.add_argument("--reach", type=float, default=0)
    p.add_argument("--reactions", type=int, default=0)
    p.add_argument("--comments", type=int, default=0)
    p.add_argument("--shares", type=int, default=0)
    p.add_argument("--clicks", type=int, default=0)
    p.add_argument("--video-views", type=int, default=0, dest="video_views")
    p.add_argument("--time", default="", help="ISO time, default now")
    p.add_argument("--id", default="", help="post id, default manual-<timestamp>")
    p.set_defaults(fn=cmd_log)

    p = sub.add_parser("import-csv", help="ingest a Page Insights CSV export")
    p.add_argument("path")
    p.set_defaults(fn=cmd_import_csv)

    p = sub.add_parser("import-posted", help="cards shared from the posts app -> pending posts")
    p.set_defaults(fn=cmd_import_posted)

    p = sub.add_parser("pending", help="posts still waiting for their numbers")
    p.set_defaults(fn=cmd_pending)

    p = sub.add_parser("selftest", help="prove the learner on synthetic data")
    p.set_defaults(fn=cmd_selftest)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
