"""Find a "LessWrong (Curated & Popular)" podcast episode and save the post it reads out.

  .venv/bin/python src/lesswrong_episode.py fear hate truth-seeking   # words from the title or author
  .venv/bin/python src/lesswrong_episode.py --latest 20               # newest episodes, to pick from

One match: the post is saved (Markdown in a .txt), without its comments, and the path is printed.
Several: they are listed; run again with more words. A post ID or a lesswrong.com link
works too, for posts the podcast doesn't have. No episode: LessWrong's own search results
are listed. The podcast has no transcripts, but its episodes link to their posts.

The posts are copyrighted: data/raw/ is git-ignored, so nothing saved here is committed.
"""
import argparse
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote_plus

from news_fetch import Fetcher

FEED = "https://rss.buzzsprout.com/2037297.rss"
POST = "https://www.lesswrong.com/api/post/{}"  # Markdown route, documented at /api/SKILL.md
OUT = Path(__file__).resolve().parents[1] / "data" / "raw" / "lesswrong"
SEARCH = "https://www.lesswrong.com/api/search?search={}"
LINK = r"https?://(?:www\.)?lesswrong\.com/(?:posts|s/\w+/p)/(\w{17})"
# Tied to the label: notes also link to posts the text cites, and image captions say "Source:" too.
SOURCE = re.compile(r"Source:\s*(?:</?\w+/?>\s*)*(?:<a\s[^>]*?href=['\"])?" + LINK)
SHOWN = 40


def words(text):
    text = unicodedata.normalize("NFKD", text.replace("’", "").replace("'", ""))
    return re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c)).lower())


def episodes(feed_xml):
    """Newest first. `id` is None when the episode's notes give no post link (mostly 2022-23)."""
    out = []
    for item in ET.fromstring(feed_xml).iter("item"):
        m = SOURCE.search(item.findtext("description") or "")
        out.append({"title": " ".join((item.findtext("title") or "").split()),
                    "date": parsedate_to_datetime(item.findtext("pubDate")).date().isoformat(),
                    "id": m.group(1) if m else None})
    return sorted(out, key=lambda e: e["date"], reverse=True)


def find(eps, query):
    link = re.search(LINK, query)
    # An upper-case letter or digit tells an ID from a 17-letter word.
    if link or re.fullmatch(r"(?=.*[A-Z0-9])\w{17}", query):
        pid = link.group(1) if link else query
        return [e for e in eps if e["id"] == pid] or [{"title": "(not on the podcast)", "date": "", "id": pid}]
    want = words(query)
    return [e for e in eps if want and all(any(t.startswith(w) for t in words(e["title"])) for w in want)]


def same_title(episode, post):
    a, b = set(words(episode)), set(words(post))
    return bool(b) and len(a & b) >= len(b) / 2


def search(fetcher, text):
    """LessWrong's own search, for when the feed can't settle which post it is."""
    # An episode is titled “Post title” by Author; with the quotes or the author, search finds nothing.
    quoted = re.search(r'["“](.+)["”] by ', text)
    text = quoted.group(1) if quoted else text
    page = fetcher.get(SEARCH.format(quote_plus(text)), "lesswrong") or ""
    return "\n".join(re.findall(r"^- \[.*\]\(/api/post/\w{17}\).*$", page, re.M)) or "(LessWrong search gave nothing)"


def post_only(md):
    """Cut the comments and navigation that follow the post."""
    for tail in (r"\nTop Comments Index\n-+\n", r"\n### Navigation\n"):
        cuts = list(re.finditer(tail, md))
        if cuts:
            return md[:cuts[-1].start()].rstrip() + "\n"
    raise ValueError("no comments or navigation section found: LessWrong's Markdown layout has changed")


def main(argv=None, fetcher=None, out=OUT):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query", nargs="*", help="words from the title or author, or a post ID")
    ap.add_argument("--latest", type=int, metavar="N", help="list the newest N episodes")
    a = ap.parse_args(argv)
    if bool(a.query) == bool(a.latest):
        ap.error("give words to search for, or --latest N")

    log = []
    fetcher = fetcher or Fetcher({"user_agent": "knowledge-distillery/0.1 (personal, non-commercial)", "delay_s": 3,
                                  "timeout_s": 60}, lambda *row: log.append(row))
    feed = fetcher.get(FEED, "lesswrong-podcast")
    if not feed:
        sys.exit(f"could not read the podcast feed: {log[-1:]}")
    eps = episodes(feed)
    hits = eps[:a.latest] if a.latest else find(eps, " ".join(a.query))
    if not hits:
        query = " ".join(a.query)
        sys.exit(f"no episode matches, out of {len(eps)}. LessWrong search:\n{search(fetcher, query)}")
    if a.latest or len(hits) > 1:
        for e in hits[:a.latest or SHOWN]:
            print(e["date"], e["id"] or "(no post link)   ", e["title"])
        if not a.latest and len(hits) > SHOWN:
            print(f"... and {len(hits) - SHOWN} more; add words")
        return
    e = hits[0]
    if not e["id"]:
        sys.exit(f"{e['date']} {e['title']}: its notes give no post link. LessWrong search; rerun with the right ID:\n"
                 + search(fetcher, e["title"]))
    md = fetcher.get(POST.format(e["id"]), "lesswrong")
    if not md:
        sys.exit(f"found {e['title']} but could not read the post: {log[-1:]}")
    text = post_only(md)
    title = text.partition("\n")[0].lstrip("# ")
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{e['id']}.txt"  # not .md: check_doc_citations.py would scan it
    path.write_text(text, encoding="utf-8")
    if e["date"] and not same_title(e["title"], title):
        print("WARNING: the titles differ. Either the post was renamed, or the episode links to the wrong post; "
              "LessWrong search for the episode's title:\n" + search(fetcher, e["title"]))
    print(f"episode: {e['date']} {e['title']}\npost: {title}\nhttps://www.lesswrong.com/posts/{e['id']}\n"
          f"{len(text.split())} words, {text.count('![')} images (not in the text)\n{path}")


if __name__ == "__main__":
    main()
