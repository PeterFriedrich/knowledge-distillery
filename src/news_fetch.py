"""Fetch the news sources into SQLite, politely; or add an item by hand.

Sources and tiers: config/news/sources.toml. Stories: config/news/stories/.
Standard library only.

Politeness: robots.txt is read for our user agent and obeyed; requests to one
host are spaced by `delay_s` or the host's Crawl-delay, whichever is longer;
`manual` and `none` sources are never fetched.

Storage: one `items` row per distinct text. A copy of a text already stored
under another URL (syndicated wire copy) is folded into the first row's
`also_at` (a stronger copy takes over the row's url, source and tier); a `page`
source re-read with changed text becomes a new row, so a quiet edit to an
official page is caught. Feed and index links already stored are not re-fetched.

Usage:
    python src/news_fetch.py run [--db PATH]          # fetch every fetchable source
    python src/news_fetch.py add --url URL --text-file F [--source ID] [--at ISO] [--title T]
"""

import argparse
import hashlib
import html
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import news_ledger as nl

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data/raw/private/news/news.db"
DEFAULT_SOURCES = ROOT / "config/news/sources.toml"
DEFAULT_STORIES = ROOT / "config/news/stories"
FETCHED_KINDS = {"feed", "html_index", "page", "ransomware_live"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY,
  url TEXT NOT NULL,
  source_id TEXT NOT NULL,
  tier TEXT NOT NULL,
  title TEXT NOT NULL DEFAULT '',
  text TEXT NOT NULL,
  text_hash TEXT NOT NULL,
  stated_at TEXT,
  stated_at_basis TEXT NOT NULL DEFAULT 'given',
  seen_at TEXT NOT NULL,
  also_at TEXT NOT NULL DEFAULT '[]',
  via TEXT NOT NULL DEFAULT '',
  changed_at TEXT
);
CREATE INDEX IF NOT EXISTS items_hash ON items(text_hash);
CREATE TABLE IF NOT EXISTS fetch_log (
  run_at TEXT NOT NULL, source_id TEXT NOT NULL, url TEXT NOT NULL,
  result TEXT NOT NULL, detail TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS runs (
  run_at TEXT NOT NULL, story TEXT NOT NULL, digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS threads (
  story TEXT PRIMARY KEY, issue INTEGER NOT NULL, state TEXT NOT NULL,
  changed_at TEXT NOT NULL, asked_at TEXT
);
CREATE TABLE IF NOT EXISTS delivered (
  story TEXT NOT NULL, key TEXT NOT NULL, status TEXT NOT NULL, PRIMARY KEY (story, key)
);
"""


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    if "changed_at" not in [r[1] for r in conn.execute("PRAGMA table_info(items)")]:
        conn.execute("ALTER TABLE items ADD COLUMN changed_at TEXT")
    return conn


def open_stories(conn, stories_dir):
    """Every story file except those whose GitHub issue the owner closed (src/news_deliver.py)."""
    closed = {r["story"] for r in conn.execute("SELECT story FROM threads WHERE state = 'CLOSED'")}
    stories = [nl.load_story(p) for p in sorted(Path(stories_dir).glob("*.toml"))]
    return [s for s in stories if s["id"] not in closed]


def text_hash(text):
    norm = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return hashlib.sha256(norm.encode()).hexdigest()


def store_item(conn, sources, item, now=None):
    """Insert an item. Returns ("new", id), ("same", id) or ("duplicate", id)."""
    now = now or utcnow()
    if item.get("source_id"):
        sid = item["source_id"]
        tier = sources["by_id"][sid]["tier"]
    else:
        sid, tier = nl.source_for_url(sources, item["url"], item["text"])
    h = text_hash(item["text"])
    row = conn.execute("SELECT * FROM items WHERE text_hash = ? ORDER BY id LIMIT 1", (h,)).fetchone()
    if row:
        if row["url"] == item["url"]:
            return "same", row["id"]
        also = json.loads(row["also_at"])
        # Keep the strongest tier among the copies; url, source and tier name one copy.
        # changed_at tells the digest the row's evidence moved after it was first seen.
        if nl.TIER_ORDER.index(tier) < nl.TIER_ORDER.index(row["tier"]):
            also = [u for u in also if u != item["url"]] + [row["url"]]
            conn.execute("UPDATE items SET url = ?, also_at = ?, source_id = ?, tier = ?, changed_at = ? WHERE id = ?",
                         (item["url"], json.dumps(also), sid, tier, now, row["id"]))
        else:
            if item["url"] not in also:
                also.append(item["url"])
            conn.execute("UPDATE items SET also_at = ? WHERE id = ?", (json.dumps(also), row["id"]))
        conn.commit()
        return "duplicate", row["id"]
    cur = conn.execute(
        "INSERT INTO items (url, source_id, tier, title, text, text_hash, stated_at, stated_at_basis, seen_at, via)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (item["url"], sid, tier, item.get("title", ""), item["text"], h, item.get("stated_at"),
         item.get("stated_at_basis", "given"), now, item.get("via", "")))
    conn.commit()
    return "new", cur.lastrowid


def load_items(conn, sources=None):
    out = []
    for r in conn.execute("SELECT * FROM items ORDER BY id"):
        d = dict(r)
        d["also_at"] = json.loads(d["also_at"])
        d["source_name"] = (sources or {}).get("by_id", {}).get(d["source_id"], {}).get("name", d["source_id"])
        out.append(d)
    return out


# --- fetching ---

def robots_allows(robots_txt, user_agent, url):
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(robots_txt.splitlines())
    return rp.can_fetch(user_agent.split("/")[0], url)


def fetchable(sources):
    return [s for s in sources["source"] if s.get("fetch") in FETCHED_KINDS]


class Fetcher:
    """HTTP GET with robots.txt, per-host spacing and a log of every attempt."""

    def __init__(self, sources, log):
        self.ua = sources["user_agent"]
        self.delay = float(sources.get("delay_s", 5))
        self.timeout = float(sources.get("timeout_s", 25))
        self.robots = {}  # host -> (RobotFileParser | None, crawl_delay)
        self.last = {}
        self.log = log

    def _raw(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": self.ua})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")

    def _robots_for(self, url):
        p = urlsplit(url)
        host = p.netloc
        if host not in self.robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                rp.parse(self._raw(f"{p.scheme}://{host}/robots.txt").splitlines())
            except urllib.error.HTTPError as e:
                if e.code >= 500:  # RFC 9309: a server error means don't crawl the host
                    self.robots[host] = (None, 0)
                    self.log("robots-unreachable", url, f"HTTP {e.code}")
                    return self.robots[host]
                # Other 4xx: no rules, allow all; 401/403 are kept as deny all, the politer reading.
                rp.parse(["User-agent: *", "Disallow: /"] if e.code in (401, 403) else [])
            except Exception as e:  # unreachable robots.txt: don't fetch the host
                self.robots[host] = (None, 0)
                self.log("robots-unreachable", url, f"{type(e).__name__}: {e}")
                return self.robots[host]
            agent = self.ua.split("/")[0]
            self.robots[host] = (rp, float(rp.crawl_delay(agent) or 0))
        return self.robots[host]

    def get(self, url, source_id):
        rp, crawl = self._robots_for(url)
        if rp is None:
            return None
        if not rp.can_fetch(self.ua.split("/")[0], url):
            self.log("robots-disallowed", url, "")
            return None
        host = urlsplit(url).netloc
        wait = max(self.delay, crawl) - (time.monotonic() - self.last.get(host, -1e9))
        if wait > 0:
            time.sleep(wait)
        self.last[host] = time.monotonic()
        try:
            body = self._raw(url)
        except urllib.error.HTTPError as e:
            self.log("http-error", url, f"HTTP {e.code}")
            return None
        except Exception as e:
            self.log("error", url, f"{type(e).__name__}: {e}")
            return None
        if not body.strip():
            self.log("empty", url, "")
            return None
        self.log("ok", url, f"{len(body)} chars")
        return body


DROP_TAGS = re.compile(r"(?is)<(script|style|nav|header|footer|aside|noscript|svg|form)\b.*?</\1>")
DATE_LONG = re.compile(r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
                       r"|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+(\d{1,2}),\s+(\d{4})\b")


def _long_date(groups):
    """ISO midnight for a DATE_LONG match, or None for an impossible day."""
    month, day, year = groups
    try:
        return datetime.strptime(f"{month[:3]} {day} {year}", "%b %d %Y").strftime("%Y-%m-%dT00:00:00Z")
    except ValueError:
        return None


def html_to_text(page):
    body = DROP_TAGS.sub(" ", page)
    body = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr|section|article)>", "\n", body)
    body = html.unescape(re.sub(r"<[^>]+>", " ", body))
    lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in body.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def article_text(src, page):
    """The page's text; for a source with `article` (its article's opening tag), only that element's.
    None if the page has no such element: what else is on it (reader comments, other stories'
    headlines) is not the source's reporting on this link."""
    if "article" not in src:
        return html_to_text(page)
    m = re.search(rf"(?is){re.escape(src['article'])}\b[^>]*>.*?</article>", page)
    return html_to_text(m.group(0)) if m else None


def page_title(page):
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", page)
    return html.unescape(" ".join(m.group(1).split())) if m else ""


def page_date(page):
    """(iso, basis) from page metadata, else the first long-form date, else (None, 'seen')."""
    for pat in (r'property="article:published_time"\s+content="([^"]+)"',
                r'"datePublished"\s*:\s*"([^"]+)"', r'<time[^>]+datetime="([^"]+)"'):
        m = re.search(pat, page)
        if m:
            try:
                d = datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
                d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
                return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "meta"
            except ValueError:
                pass
    m = DATE_LONG.search(html_to_text(page))
    if m and _long_date(m.groups()):
        return _long_date(m.groups()), "page-date"
    return None, "seen"


def _iso(value):
    if not value:
        return None
    try:
        d = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_feed(xml_text):
    """[{title, link, summary, published}] from RSS 2.0 or Atom."""
    root = ET.fromstring(xml_text)
    out = []
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag not in ("item", "entry"):
            continue
        f = {c.tag.rsplit("}", 1)[-1]: c for c in el}
        # Atom entries can carry several links (self, edit, replies); the article is rel=alternate or no rel.
        links = [c for c in el if c.tag.rsplit("}", 1)[-1] == "link"]
        link = next((c for c in links if c.get("rel", "alternate") == "alternate"), links[0] if links else None)
        href = (link.get("href") or (link.text or "")).strip() if link is not None else ""
        summary = f.get("description") if f.get("description") is not None else f.get("summary", f.get("content"))
        date = next((f[k].text for k in ("pubDate", "published", "updated", "date") if f.get(k) is not None), None)
        out.append({"title": (f["title"].text or "").strip() if f.get("title") is not None else "",
                    "link": href,
                    "summary": html_to_text(summary.text or "") if summary is not None else "",
                    "published": _iso(date)})
    return out


def _wanted(stories, text, tier):
    """Pre-filter on a headline. An official (Tier A) headline passes on any of a story's
    `follow` words ("Update on government cybersecurity incident" names no province); the
    full `relevant` test still runs on the fetched page in replay."""
    return any(nl.relevant(s, text) or (tier == "A" and any(re.search(p, text, re.I) for p in s.get("follow", [])))
               for s in stories)


def fetch_source(src, fetcher, stories, known=frozenset()):
    """Yield items for one source. Feed and index links in `known` (already stored)
    are not fetched again; only `page` sources are re-read to catch edits."""
    kind = src["fetch"]
    if kind == "page":
        page = fetcher.get(src["url"], src["id"])
        if page:
            yield {"url": src["url"], "title": page_title(page), "text": html_to_text(page),
                   "stated_at": None, "stated_at_basis": "seen", "via": "page"}
    elif kind == "ransomware_live":
        body = fetcher.get(src["url"], src["id"])
        if body:
            for v in json.loads(body):
                yield {"url": v.get("url") or src["url"],
                       "title": f"{src.get('group', v.get('group'))} claims {v.get('victim')}",
                       "text": f"{src.get('group', v.get('group'))} claims {v.get('victim')}.\n{v.get('description') or ''}",
                       "stated_at": _iso(v.get("discovered")), "stated_at_basis": "tracker", "via": "api"}
    elif kind in ("feed", "html_index"):
        body = fetcher.get(src["url"], src["id"])
        if not body:
            return
        if kind == "feed":
            try:
                entries = parse_feed(body)
            except ET.ParseError as e:
                fetcher.log("parse-error", src["url"], str(e))
                return
        else:
            pat = re.compile(src["link_pattern"])
            entries = []
            for m in re.finditer(r'(?is)<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', body):
                if pat.search(m.group(1)):
                    # Release pages may carry no date; the index prints it just before the link.
                    near = DATE_LONG.findall(html_to_text(body[max(0, m.start() - 300):m.start()]))
                    when = _long_date(near[-1]) if near else None
                    entries.append({"title": " ".join(html_to_text(m.group(2)).split()),
                                    "link": urljoin(src["url"], html.unescape(m.group(1))),
                                    "summary": "", "published": when, "basis": "index"})
        kept = [e for e in entries if _wanted(stories, f"{e['title']}\n{e['summary']}", src.get("tier"))]
        fetcher.log("entries" if entries else "no-entries", src["url"],
                    f"{len(entries)} entries, {len(kept)} match a story")
        seen = set()
        for e in kept:
            if not e["link"] or e["link"] in seen or e["link"] in known:
                continue
            seen.add(e["link"])
            page = fetcher.get(e["link"], src["id"])
            text = article_text(src, page) if page else None
            if page and text is None:
                fetcher.log("no-article", e["link"], "kept the feed's title and summary only")
            if text is not None:
                when, basis = (e["published"], e.get("basis", "feed")) if e["published"] else page_date(page)
                yield {"url": e["link"], "title": e["title"] or page_title(page), "text": text,
                       "stated_at": when, "stated_at_basis": basis, "via": kind}
            else:
                yield {"url": e["link"], "title": e["title"], "text": e["summary"] or e["title"],
                       "stated_at": e["published"], "stated_at_basis": e.get("basis", "feed") if e["published"] else "seen",
                       "via": f"{kind}-summary"}


def run(conn, sources, stories, only=None, fetcher=None):
    run_at = utcnow()
    counts = {}
    # One fetcher for the whole run, so host spacing and the robots cache span sources.
    fetcher = fetcher or Fetcher(sources, None)
    for src in fetchable(sources):
        if only and src["id"] not in only:
            continue

        def log(result, url, detail, sid=src["id"]):
            conn.execute("INSERT INTO fetch_log VALUES (?, ?, ?, ?, ?)", (run_at, sid, url, result, detail))

        fetcher.log = log
        known = {r["url"] for r in conn.execute("SELECT url FROM items")}
        known |= {u for r in conn.execute("SELECT also_at FROM items") for u in json.loads(r["also_at"])}
        c = counts.setdefault(src["id"], {"new": 0, "same": 0, "duplicate": 0})
        try:
            for item in fetch_source(src, fetcher, stories, known):
                item["source_id"] = src["id"]
                if not item["text"].strip():
                    log("empty-text", item["url"], "")
                    continue
                c[store_item(conn, sources, item, now=run_at)[0]] += 1
        except Exception as e:  # one bad response or config entry must not stop the other sources
            log("parse-error", src.get("url", ""), f"{type(e).__name__}: {e}")
        conn.commit()
    return run_at, counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--sources", default=DEFAULT_SOURCES)
    ap.add_argument("--stories", default=DEFAULT_STORIES)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--only", nargs="*", help="source ids to fetch (default all)")
    a = sub.add_parser("add")
    a.add_argument("--url", required=True, help="the item's URL, or manual:<label> when it has none")
    a.add_argument("--source", help="source id; default is found from the URL's domain")
    a.add_argument("--text-file", required=True, help="file holding the item's text ('-' for stdin)")
    a.add_argument("--title", default="")
    a.add_argument("--at", help="when the source stated it, ISO 8601 UTC")
    args = ap.parse_args(argv)

    sources = nl.load_sources(args.sources)
    conn = connect(args.db)
    if args.cmd == "add":
        if args.source and args.source not in sources["by_id"]:
            ap.error(f"unknown source {args.source}")
        text = sys.stdin.read() if args.text_file == "-" else Path(args.text_file).read_text()
        result, rid = store_item(conn, sources, {
            "url": args.url, "source_id": args.source, "title": args.title, "text": text,
            "stated_at": _iso(args.at), "stated_at_basis": "given" if args.at else "seen", "via": "manual"})
        print(json.dumps({"result": result, "id": rid}))
        return 0
    stories = open_stories(conn, args.stories)
    run_at, counts = run(conn, sources, stories, args.only)
    rows = conn.execute("SELECT source_id, result, url, detail FROM fetch_log WHERE run_at = ?", (run_at,)).fetchall()
    print(json.dumps({"run_at": run_at, "stored": counts,
                      "log": [dict(r) for r in rows]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
