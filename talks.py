"""Talks: lectures, seminars and podcast episodes on your topics, from YouTube channels and podcast feeds, checked once a
week, plus your own collection with status, tags and notes. The /talks page.

Sources, topics and starter picks come from talks.json; your changes to sources live in the database, and topics or
thresholds can be overridden under "talks" in config.json. No AI: an item is kept when its title and description name
your topics (see score)."""
import datetime as dt
import email.utils
import hashlib
import html
import http.client
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

APP_DIR = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) ResearchDesk/Talks"
NS = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/", "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
      "content": "http://purl.org/rss/1.0/modules/content/"}
STATUSES = ("queue", "done", "fav")
STATE = {"running": False, "done": 0, "total": 0}
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS talks(
  id TEXT PRIMARY KEY, kind TEXT, title TEXT, url TEXT, media_url TEXT, thumb TEXT,
  source_id TEXT, source_name TEXT, speaker TEXT, published TEXT, duration TEXT, summary TEXT,
  topics TEXT DEFAULT '', score REAL DEFAULT 0, pick INTEGER DEFAULT 0, found_at TEXT,
  hidden INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, saved_at TEXT, status TEXT DEFAULT 'queue',
  notes TEXT DEFAULT '', tags TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS talks_pub ON talks(published);
CREATE TABLE IF NOT EXISTS talk_sources(
  id TEXT PRIMARY KEY, name TEXT, kind TEXT, url TEXT, feed_url TEXT, channel_id TEXT, about TEXT,
  filter INTEGER DEFAULT 1, enabled INTEGER DEFAULT 1, last_checked TEXT, last_error TEXT, added_by_user INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS talk_folders(id TEXT PRIMARY KEY, name TEXT NOT NULL, ord REAL DEFAULT 0, created TEXT);
CREATE TABLE IF NOT EXISTS talk_checks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, started TEXT, finished TEXT, new_items INTEGER, errors INTEGER, why TEXT);
"""


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def defaults():
    with open(os.path.join(APP_DIR, "talks.json"), encoding="utf-8") as f:
        return json.load(f)


def settings(cfg):
    """talks.json, with anything under "talks" in config.json on top."""
    d = defaults()
    d.update({k: v for k, v in (cfg.get("talks") or {}).items() if k in ("min_score", "max_items_per_source", "topics", "refresh_days")})
    return d


def custom(cfg):
    """Whether the user has their own topics (config.json "talks.topics") rather than the shipped ones."""
    return bool((cfg.get("talks") or {}).get("topics"))


def profile_topics(cfg):
    """Topics made from the feed's search terms (Profile › Feed set-up): one topic per term, as strong as the shipped
    topics, plus the shipped "giving talks" topic, which suits every researcher."""
    out = {}
    for t in cfg.get("search_terms") or []:
        t = " ".join(str(t).split()).strip(" \"'")
        if len(t) >= 3:
            out[t.lower()[:60]] = {"weight": 3, "terms": [t.lower()]}
    keep = defaults()["topics"].get("giving talks")
    if keep:
        out["giving talks"] = keep
    return out


def fields():
    """Field starter packs (fields.json): categories, example search terms, Talks topics and channels for a field."""
    try:
        with open(os.path.join(APP_DIR, "fields.json"), encoding="utf-8") as f:
            return json.load(f)["fields"]
    except (OSError, ValueError, KeyError):
        return []


def field(fid):
    f = next((x for x in fields() if x["id"] == fid), None)
    if not f:
        raise ValueError("No such field.")
    return f


def add_field_sources(con, fid):
    """A field's channels and podcasts join the sources (each checked weekly, keeping only talks on your topics)."""
    n = 0
    for s in field(fid)["sources"]:
        n += con.execute("INSERT OR IGNORE INTO talk_sources(id,name,kind,url,feed_url,channel_id,about,filter) VALUES(?,?,?,?,?,?,?,?)",
                         (s["id"], s["name"], s["kind"], s["url"], s.get("feed_url") or (s["url"] if s["kind"] == "podcast" else None),
                          s.get("channel_id"), s.get("about", ""), s.get("filter", 1))).rowcount
    con.commit()
    return n


def field_topics(fid):
    return {k: dict(v) for k, v in field(fid)["topics"].items()}


def own_topics(con):
    """Switching from the shipped topics to the user's own: the shipped channels set to keep everything (chosen for the
    shipped topics) keep only talks on the user's topics too. Channels the user added keep their setting."""
    shipped = [s["id"] for s in defaults()["sources"]]
    if shipped:
        con.execute("UPDATE talk_sources SET filter=1 WHERE filter=0 AND id IN (%s)" % ",".join("?" * len(shipped)), shipped)


def clean_topics(raw):
    """{name: [terms] or {terms, weight}} from the page -> the stored form; refuses an empty set."""
    out = {}
    for name, t in (raw or {}).items():
        terms = t.get("terms") if isinstance(t, dict) else t
        terms = [" ".join(str(x).split()).lower()[:80] for x in (terms or []) if str(x).strip()][:40]
        name = " ".join(str(name).split())[:60]
        if name and terms:
            w = t.get("weight", 3) if isinstance(t, dict) else 3
            out[name] = {"weight": max(1, min(3, int(w) if str(w).isdigit() else 3)), "terms": terms}
    if not out:
        raise ValueError("Add at least one topic with at least one keyword.")
    return out


def init(con):
    con.executescript(SCHEMA)
    if "folder" not in [r[1] for r in con.execute("PRAGMA table_info(talks)")]:
        con.execute("ALTER TABLE talks ADD COLUMN folder TEXT DEFAULT ''")  # saved talks sorted into folders
    d = defaults()
    for s in d["sources"]:
        con.execute("INSERT OR IGNORE INTO talk_sources(id,name,kind,url,feed_url,channel_id,about,filter) VALUES(?,?,?,?,?,?,?,?)",
                    (s["id"], s["name"], s["kind"], s["url"], s.get("feed_url") or (s["url"] if s["kind"] == "podcast" else None),
                     s.get("channel_id"), s.get("about", ""), s.get("filter", 1)))
    for it in d["picks"]:
        vid = youtube_id(it["url"])
        con.execute("""INSERT OR IGNORE INTO talks(id,kind,title,url,thumb,source_name,speaker,published,summary,topics,score,pick,found_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,1,?)""",
                    (it["id"], it["kind"], it["title"], it["url"], "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid if vid else None,
                     it["source_name"], it.get("speaker", ""), it.get("published", ""), it.get("summary", ""), it.get("topics", ""), 10, now()))
    con.commit()


# ---------------------------------------------------------------- fetching
def fetch(url, timeout=25, accept=None, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en", **({"Accept": accept} if accept else {})})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except (http.client.IncompleteRead, ConnectionResetError):  # large podcast feeds sometimes arrive cut short
            if i < tries - 1:
                time.sleep(1.5 * (i + 1))
    # last try: curl, which copes with those connections (it ships with macOS, Windows 10+ and most Linux systems)
    r = subprocess.run(["curl", "-sSfL", "--max-time", str(timeout * 2), "-A", UA, *(["-H", "Accept: " + accept] if accept else []), url],
                       capture_output=True, check=False)
    if r.returncode:
        raise urllib.error.URLError(r.stderr.decode("utf-8", "replace").strip() or "download failed")
    return r.stdout


def clean(text, limit=None):
    """HTML to plain text, whitespace folded."""
    t = re.sub(r"<(br|/p|/li)[^>]*>", "\n", str(text or ""), flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n\n", t).strip()
    return t[:limit].rstrip() + "…" if limit and len(t) > limit else t


def short_id(*parts):
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


def youtube_id(url):
    m = re.search(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/)|youtu\.be/)([\w-]{11})", url or "")
    return m.group(1) if m else None


# ---------------------------------------------------------------- relevance
_RX = {}


def topic_rx(topics):
    key = json.dumps(topics, sort_keys=True)
    if key not in _RX:
        _RX.clear()
        _RX[key] = [(name, t["weight"], re.compile(r"(?<![a-z])(?:%s)(?:s|es)?(?![a-z])" % "|".join(
            re.escape(x.lower()) for x in t["terms"]))) for name, t in topics.items()]
    return _RX[key]


def score(st, title, text):
    """Each topic counts once, double when it is in the title. Returns (score, topics). At least one main topic
    (weight 3 or more) must match: general words such as "cell" or "biology" never make an item relevant on their own."""
    t, body = (title or "").lower(), (text or "").lower()
    total, found, main = 0, [], False
    for name, w, rx in topic_rx(st["topics"]):
        hit = 2 * w if rx.search(t) else w if rx.search(body) else 0
        if hit:
            total += hit
            found.append(name)
            main = main or w >= 3
    return (total if main else 0), found


# ---------------------------------------------------------------- feeds
def parse_youtube(xml):
    out = []
    for e in ET.fromstring(xml).findall("atom:entry", NS):
        vid = e.findtext("yt:videoId", default="", namespaces=NS)
        if not vid:
            continue
        title = e.findtext("atom:title", default="", namespaces=NS)
        thumb = e.find("media:group/media:thumbnail", NS)
        m = re.match(r"^([A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){1,3}):\s", title) or \
            re.search(r"\bby\s+(?:Prof\.?\s+|Dr\.?\s+)?([A-Z][\w.'-]+(?:\s+[A-Z][\w.'-]+){0,3})\s*(?:\(|$|[-|:,])", title)
        out.append({"id": "yt:" + vid, "kind": "video", "title": title, "url": "https://www.youtube.com/watch?v=" + vid, "media_url": None,
                    "thumb": thumb.get("url") if thumb is not None else "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid,
                    "speaker": m.group(1) if m else "", "published": (e.findtext("atom:published", default="", namespaces=NS) or "")[:19],
                    "duration": "", "summary": clean(e.findtext("media:group/media:description", default="", namespaces=NS), 900)})
    return out


def fmt_duration(d):
    d = (d or "").strip()
    if d.isdigit():
        s = int(d)
        return "%d:%02d:%02d" % (s // 3600, s // 60 % 60, s % 60) if s >= 3600 else "%d:%02d" % (s // 60, s % 60)
    return d


def parse_podcast(xml, src):
    ch = ET.fromstring(xml).find("channel")
    if ch is None:
        return []
    show_img = ch.find("itunes:image", NS)
    show_img = show_img.get("href") if show_img is not None else (ch.findtext("image/url") or None)
    out = []
    for it in ch.findall("item"):
        title = it.findtext("title") or ""
        enc = it.find("enclosure")
        guid = it.findtext("guid") or (enc.get("url") if enc is not None else "") or title
        try:
            pub = email.utils.parsedate_to_datetime(it.findtext("pubDate") or "").astimezone(dt.timezone.utc).isoformat()[:19]
        except (TypeError, ValueError):
            pub = ""
        img = it.find("itunes:image", NS)
        desc = it.findtext("content:encoded", namespaces=NS) or it.findtext("description") or it.findtext("itunes:summary", namespaces=NS) or ""
        out.append({"id": "pod:" + short_id(src["id"], guid), "kind": "podcast", "title": clean(title),
                    "url": it.findtext("link") or (enc.get("url") if enc is not None else src["url"]),
                    "media_url": enc.get("url") if enc is not None else None, "thumb": img.get("href") if img is not None else show_img,
                    "speaker": clean(it.findtext("itunes:author", namespaces=NS) or ""), "published": pub,
                    "duration": fmt_duration(it.findtext("itunes:duration", namespaces=NS)), "summary": clean(desc, 900)})
    return out


def youtube_channel(url):
    """A channel page (@handle, /c/, /user/, /channel/) to (channel id, name)."""
    page = fetch(url).decode("utf-8", "replace")
    m = re.search(r"/channel/(UC[\w-]{22})", url) or re.search(r'"externalId":"(UC[\w-]{22})"', page) or \
        re.search(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', page)
    if not m:
        raise ValueError("Could not find that YouTube channel. Paste the channel's page, like https://www.youtube.com/@ICTStalks")
    name = re.search(r'<meta property="og:title" content="([^"]*)"', page)
    return m.group(1), html.unescape(name.group(1)) if name else url


def resolve_source(ref):
    """Whatever was pasted: a YouTube channel or video, a podcast feed, an Apple Podcasts link, or a podcast's name."""
    ref = ref.strip()
    if not ref:
        raise ValueError("Paste a YouTube channel, a podcast feed or a podcast's name.")
    if re.match(r"https?://(www\.|m\.)?youtube\.com/|https?://youtu\.be/", ref):
        if youtube_id(ref):  # a video: use its channel
            m = re.search(r'"channelId":"(UC[\w-]{22})"', fetch(ref).decode("utf-8", "replace"))
            if not m:
                raise ValueError("That is a video link, and its channel could not be found. Paste the channel's page instead.")
            ref = "https://www.youtube.com/channel/" + m.group(1)
        cid, name = youtube_channel(ref)
        return {"id": "yt-" + cid[-10:].lower(), "name": name, "kind": "youtube", "url": ref, "channel_id": cid, "feed_url": None}
    m = re.search(r"podcasts\.apple\.com/.*/id(\d+)", ref)
    if m or not ref.startswith("http"):
        q = "https://itunes.apple.com/lookup?id=" + m.group(1) if m else \
            "https://itunes.apple.com/search?media=podcast&limit=1&term=" + urllib.parse.quote(ref)
        res = [r for r in json.loads(fetch(q)).get("results") or [] if r.get("feedUrl")]
        if not res:
            raise ValueError("No podcast found for “%s”. Try its RSS feed address." % ref)
        ref = res[0]["feedUrl"]
    ch = ET.fromstring(fetch(ref, accept="application/rss+xml, application/xml, text/xml")).find("channel")
    if ch is None:
        raise ValueError("That address is not a podcast feed or a YouTube channel.")
    return {"id": "pod-" + short_id(ref)[:10], "name": clean(ch.findtext("title") or ref), "kind": "podcast", "url": ref,
            "feed_url": ref, "channel_id": None}


def check_source(src, st):
    """Fetch one source and return the items worth keeping."""
    if src["kind"] == "youtube":
        if not src["channel_id"]:
            src["channel_id"] = youtube_channel(src["url"])[0]
        items = parse_youtube(fetch("https://www.youtube.com/feeds/videos.xml?channel_id=" + src["channel_id"]))
    else:
        items = parse_podcast(fetch(src["feed_url"] or src["url"], accept="application/rss+xml, application/xml, text/xml"), src)
    keep = []
    for it in items[:st["max_items_per_source"]]:
        s, topics = score(st, it["title"], it["summary"])
        if src["filter"] and s < st["min_score"]:
            continue
        it.update(score=s, topics=", ".join(topics), source_id=src["id"], source_name=src["name"])
        keep.append(it)
    return keep


def due(con, cfg):
    """True when the last check is older than refresh_days (a week): the desk's scheduled refresh then runs one."""
    last = con.execute("SELECT started FROM talk_checks ORDER BY id DESC LIMIT 1").fetchone()
    if not last:
        return True
    days = settings(cfg).get("refresh_days", 7)
    return dt.datetime.fromisoformat(last[0]) < dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days) + dt.timedelta(hours=2)


def check(con, cfg, why="manual", log=lambda m: None):
    """Check every enabled source for new items. Returns {"new", "errors"}."""
    if not _lock.acquire(blocking=False):
        return {"error": "A check is already running."}
    try:
        st = settings(cfg)
        srcs = [dict(r) for r in con.execute("SELECT * FROM talk_sources WHERE enabled=1")]
        started = now()
        STATE.update(running=True, done=0, total=len(srcs))
        new = errors = 0

        def one(s):
            try:
                return s, check_source(s, st), None
            except Exception as e:  # one broken feed must not stop the rest
                return s, [], "%s: %s" % (type(e).__name__, e)

        with ThreadPoolExecutor(6) as pool:
            for s, items, err in pool.map(one, srcs):
                STATE["done"] += 1
                if err:
                    errors += 1
                    log("talks: %s failed: %s" % (s["id"], err))
                for it in items:
                    new += con.execute("""INSERT OR IGNORE INTO talks(id,kind,title,url,media_url,thumb,source_id,source_name,speaker,
                                          published,duration,summary,topics,score,found_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                       (it["id"], it["kind"], it["title"], it["url"], it["media_url"], it["thumb"], it["source_id"],
                                        it["source_name"], it["speaker"], it["published"], it["duration"], it["summary"],
                                        it["topics"], it["score"], started)).rowcount
                con.execute("UPDATE talk_sources SET last_checked=?, last_error=?, channel_id=COALESCE(channel_id,?) WHERE id=?",
                            (now(), err, s.get("channel_id"), s["id"]))
                con.commit()
        con.execute("INSERT INTO talk_checks(started,finished,new_items,errors,why) VALUES(?,?,?,?,?)", (started, now(), new, errors, why))
        con.commit()
        log("talks: check (%s): %d new, %d sources failed" % (why, new, errors))
        return {"new": new, "errors": errors}
    finally:
        STATE["running"] = False
        _lock.release()


def rescore(con, cfg):
    """After the topics change: score everything again and drop what no longer fits (never anything you saved, a
    starter pick, or an item from a source set to keep everything)."""
    st, dropped = settings(cfg), 0
    keep_all = {r[0] for r in con.execute("SELECT id FROM talk_sources WHERE filter=0")}
    # starter picks were chosen for the shipped topics: with the user's own topics, those that do not fit are hidden
    for r in con.execute("SELECT id, title, summary FROM talks WHERE saved=0 AND pick=1").fetchall():
        s, topics = score(st, r["title"], r["summary"])
        con.execute("UPDATE talks SET hidden=?, score=?, topics=? WHERE id=?",
                    (1 if custom(cfg) and s < st["min_score"] else 0, s or 10, ", ".join(topics), r["id"]))
    for r in con.execute("SELECT id, title, summary, source_id FROM talks WHERE saved=0 AND pick=0").fetchall():
        s, topics = score(st, r["title"], r["summary"])
        if s < st["min_score"] and r["source_id"] not in keep_all:
            con.execute("DELETE FROM talks WHERE id=?", (r["id"],))
            dropped += 1
        else:
            con.execute("UPDATE talks SET score=?, topics=? WHERE id=?", (s, ", ".join(topics), r["id"]))
    con.commit()
    return {"dropped": dropped}


def page_meta(url):
    """Title, picture and description of a link being saved."""
    vid = youtube_id(url)
    if vid:
        try:
            o = json.loads(fetch("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url)))
            return {"title": o.get("title"), "speaker": o.get("author_name", ""), "kind": "video",
                    "thumb": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid, "source_name": "YouTube · " + o.get("author_name", "")}
        except Exception:
            return {"kind": "video", "thumb": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid, "source_name": "YouTube"}
    try:
        page = fetch(url, timeout=15)[:400000].decode("utf-8", "replace")
    except Exception:
        return {}

    def meta(p):
        m = re.search(r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % p, page, re.I) or \
            re.search(r'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="%s"' % p, page, re.I)
        return html.unescape(m.group(1)).strip() if m else ""
    host = urllib.parse.urlparse(url).hostname or ""
    return {"title": meta("og:title") or clean((re.search(r"<title[^>]*>(.*?)</title>", page, re.S | re.I) or [None, ""])[1]),
            "thumb": meta("og:image") or None, "summary": clean(meta("og:description"), 600),
            "source_name": meta("og:site_name") or host.replace("www.", ""),
            "kind": "podcast" if re.search(r"spotify|podcasts\.apple|podcast|buzzsprout|simplecast|acast|substack", host) else "talk"}


def folders(con):
    return [dict(r) for r in con.execute("SELECT id, name, ord FROM talk_folders ORDER BY ord, name COLLATE NOCASE")]


def save_folder(con, body):
    name = " ".join(str(body.get("name") or "").split())[:80]
    if not name:
        raise ValueError("Give the folder a name.")
    fid = str(body.get("id") or "")
    if con.execute("SELECT 1 FROM talk_folders WHERE lower(name)=lower(?) AND id!=?", (name, fid)).fetchone():
        raise ValueError("There is already a folder called %s." % name)
    if fid:
        if not con.execute("UPDATE talk_folders SET name=? WHERE id=?", (name, fid)).rowcount:
            raise ValueError("No such folder.")
    else:
        fid = "tf" + short_id(name, now())
        top = con.execute("SELECT COALESCE(MAX(ord), 0) + 1 FROM talk_folders").fetchone()[0]
        con.execute("INSERT INTO talk_folders VALUES(?,?,?,?)", (fid, name, top, now()))
    return dict(con.execute("SELECT id, name, ord FROM talk_folders WHERE id=?", (fid,)).fetchone())


def markdown(con, folder=None):
    """Saved talks as Markdown, under a heading per folder; or one folder's talks."""
    names = {f["id"]: f["name"] for f in folders(con)}
    sql, args = "SELECT * FROM talks WHERE saved=1", ()
    if folder is not None:
        sql, args = sql + " AND COALESCE(folder,'')=?", (folder,)
    rows = [dict(r) for r in con.execute(sql + " ORDER BY saved_at DESC", args)]
    label = {"queue": "To watch", "done": "Watched", "fav": "Favourite"}
    title = "Talks" + (": " + names.get(folder, "not in a folder") if folder is not None else "")
    out = ["# " + title, "", "From Research Desk, %s: %d saved." % (dt.date.today().isoformat(), len(rows)), ""]
    groups = [(folder, rows)] if folder is not None else \
        [(f, [r for r in rows if (r.get("folder") or "") == f]) for f in list(names) + [""]]
    for fid, items in groups:
        if not items:
            continue
        if folder is None and names:
            out += ["## " + names.get(fid, "Not in a folder"), ""]
        for r in items:
            out += ["%s [%s](%s)" % ("###" if folder is None and names else "##", r["title"], r["url"]), "",
                    " · ".join(x for x in (r["speaker"], r["source_name"], (r["published"] or "")[:10], label.get(r["status"], "")) if x), ""]
            out += ["Tags: " + r["tags"], ""] if r["tags"] else []
            out += [r["notes"], ""] if r["notes"] else []
    return "\n".join(out)


# ---------------------------------------------------------------- the /api/talks routes (desk.py hands them over)
def get(con, cfg, seg, query):
    """GET /api/talks/<seg...>. Returns (status, body); a str body is Markdown."""
    if seg == ["topics"]:
        st = settings(cfg)
        return 200, {"topics": st["topics"], "custom": custom(cfg), "from_profile": profile_topics(cfg), "min_score": st["min_score"]}
    if seg == ["state"]:
        last = con.execute("SELECT * FROM talk_checks ORDER BY id DESC LIMIT 1").fetchone()
        n = lambda sql: con.execute(sql).fetchone()[0]
        return 200, {"check": dict(STATE), "last": dict(last) if last else None, "refresh_days": settings(cfg).get("refresh_days", 7),
                     "counts": {"discover": n("SELECT COUNT(*) FROM talks WHERE hidden=0"), "library": n("SELECT COUNT(*) FROM talks WHERE saved=1"),
                                "sources": n("SELECT COUNT(*) FROM talk_sources")}}
    if seg == ["items"]:
        sql = "SELECT * FROM talks WHERE saved=1 ORDER BY saved_at DESC" if query.get("view") == "library" else \
            "SELECT * FROM talks WHERE hidden=0 ORDER BY COALESCE(published,'') DESC LIMIT 2000"
        return 200, {"items": [dict(r) for r in con.execute(sql)]}
    if seg == ["sources"]:
        return 200, {"sources": [dict(r) for r in con.execute(
            "SELECT s.*, (SELECT COUNT(*) FROM talks t WHERE t.source_id=s.id AND t.hidden=0) AS n FROM talk_sources s ORDER BY s.kind DESC, s.name")]}
    if seg == ["export"]:
        return 200, markdown(con, query.get("folder") if "folder" in query else None)
    if seg == ["folders"]:
        return 200, {"folders": folders(con)}
    return 404, {"error": "not found"}


def post(con, cfg, seg, body, log=lambda m: None):
    """POST /api/talks/<seg...>. Returns (status, body)."""
    try:
        if seg == ["check"]:
            if STATE["running"]:
                return 200, {"started": False, "running": True}
            # the check opens its own connection: this one closes when the request ends
            threading.Thread(target=_check_bg, args=(cfg, log), daemon=True).start()
            return 200, {"started": True}
        if seg == ["folder"]:
            f = save_folder(con, body)
            con.commit()
            return 200, {"folder": f, "folders": folders(con)}
        if seg == ["folder-delete"]:  # the folder goes; its talks stay saved, outside any folder
            con.execute("UPDATE talks SET folder='' WHERE folder=?", (str(body.get("id") or ""),))
            con.execute("DELETE FROM talk_folders WHERE id=?", (str(body.get("id") or ""),))
            con.commit()
            return 200, {"folders": folders(con)}
        if len(seg) == 2 and seg[0] == "item":
            fields = {k: body[k] for k in ("saved", "status", "notes", "tags", "hidden", "folder") if k in body}
            if "status" in fields and fields["status"] not in STATUSES:
                return 400, {"error": "Unknown status"}
            if "folder" in fields:
                fields["folder"] = str(fields["folder"] or "")
                if fields["folder"] and not con.execute("SELECT 1 FROM talk_folders WHERE id=?", (fields["folder"],)).fetchone():
                    return 400, {"error": "No such folder."}
                if fields["folder"] and "saved" not in fields:
                    fields["saved"] = 1  # filing a talk saves it
            if not fields:
                return 400, {"error": "Nothing to change"}
            if fields.get("saved") == 1:
                fields["saved_at"] = now()
            if fields.get("saved") == 0:
                fields["folder"] = ""  # an unsaved talk leaves its folder
            if not con.execute("UPDATE talks SET %s WHERE id=?" % ", ".join(k + "=?" for k in fields), (*fields.values(), seg[1])).rowcount:
                return 404, {"error": "That talk is gone."}
            con.commit()
            return 200, dict(con.execute("SELECT * FROM talks WHERE id=?", (seg[1],)).fetchone())
        if seg == ["add"]:
            url = (body.get("url") or "").strip()
            if not re.match(r"^https?://", url):
                return 400, {"error": "Paste a full link starting with https://"}
            vid = youtube_id(url)
            iid = "yt:" + vid if vid else "u:" + short_id(url)
            meta = page_meta(url)
            title = (body.get("title") or "").strip() or meta.get("title") or url
            s, topics = score(settings(cfg), title, meta.get("summary", ""))
            fid = str(body.get("folder") or "")
            if fid and not con.execute("SELECT 1 FROM talk_folders WHERE id=?", (fid,)).fetchone():
                fid = ""
            con.execute("""INSERT INTO talks(id,kind,title,url,thumb,source_name,speaker,summary,topics,score,found_at,saved,saved_at,notes,tags,folder)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)
                           ON CONFLICT(id) DO UPDATE SET saved=1, saved_at=excluded.saved_at, hidden=0,
                             folder=CASE WHEN excluded.folder!='' THEN excluded.folder ELSE talks.folder END""",
                        (iid, meta.get("kind") or "talk", title, "https://www.youtube.com/watch?v=" + vid if vid else url, meta.get("thumb"),
                         meta.get("source_name", ""), meta.get("speaker", ""), meta.get("summary", ""), ", ".join(topics), s, now(), now(),
                         body.get("notes", ""), body.get("tags", ""), fid))
            con.commit()
            return 200, dict(con.execute("SELECT * FROM talks WHERE id=?", (iid,)).fetchone())
        if seg == ["sources", "add"]:
            src = resolve_source(body.get("ref") or "")
            if con.execute("SELECT 1 FROM talk_sources WHERE id=? OR (channel_id IS NOT NULL AND channel_id=?) OR feed_url=?",
                           (src["id"], src["channel_id"], src["feed_url"])).fetchone():
                return 400, {"error": "%s is already one of your sources." % src["name"]}
            con.execute("INSERT INTO talk_sources(id,name,kind,url,feed_url,channel_id,about,filter,added_by_user) VALUES(?,?,?,?,?,?,?,?,1)",
                        (src["id"], src["name"], src["kind"], src["url"], src["feed_url"], src["channel_id"], "", 1 if body.get("filter", True) else 0))
            con.commit()
            return 200, src
        if len(seg) in (2, 3) and seg[0] == "source":
            if seg[2:] == ["delete"]:
                con.execute("DELETE FROM talks WHERE source_id=? AND saved=0", (seg[1],))
                con.execute("DELETE FROM talk_sources WHERE id=?", (seg[1],))
            else:
                fields = {k: 1 if body[k] else 0 for k in ("enabled", "filter") if k in body}
                if fields:
                    con.execute("UPDATE talk_sources SET %s WHERE id=?" % ", ".join(k + "=?" for k in fields), (*fields.values(), seg[1]))
            con.commit()
            return 200, {"ok": True}
    except (ValueError, urllib.error.URLError, ET.ParseError, TimeoutError) as e:
        return 400, {"error": str(getattr(e, "reason", e))}
    return 404, {"error": "not found"}


_DB = None  # set by desk.py: a function that opens the desk database


def _check_bg(cfg, log):
    con = _DB()
    try:
        check(con, cfg, "manual", log)
    finally:
        con.close()
