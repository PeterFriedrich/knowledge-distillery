"""Post a story's changes to its GitHub issue in the private data repo.

One issue per story; later changes are comments on it. A change is a fact
whose status differs from the one last posted (table `delivered`), or a
question that became answered, so a post that fails is retried by the next run
and nothing is posted twice. Unmatched items and leads never cause a post.

The owner stops a story by closing its issue and resumes it by reopening.
After STALE_DAYS without a change the issue asks whether to close it; it is
never closed from here.

Usage:
    python src/news_deliver.py [--db PATH] [--repo OWNER/NAME] [--dry-run]
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta

import news_digest as nd
import news_fetch as nf
import news_ledger as nl

DEFAULT_REPO = "PeterFriedrich/knowledge-distillery-data"
STALE_DAYS = 30
BODY_MAX = 60000  # GitHub refuses a body over 65,536 characters
FOOTER = "_Close this issue to stop tracking the story; reopen it to resume._"


def gh(*args, stdin=None):
    p = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    if p.returncode:
        raise RuntimeError(f"gh {' '.join(args[:2])}: {p.stderr.strip()[:300]}")
    return p.stdout.strip()


def require_private(repo, gh=gh):
    """The digest quotes collected source text, which never goes in a public repo."""
    if json.loads(gh("repo", "view", repo, "--json", "isPrivate"))["isPrivate"] is not True:
        raise RuntimeError(f"{repo} is not private; nothing posted")


def sync_threads(conn, repo, gh=gh):
    """Read back whether the owner closed or reopened each story's issue."""
    for r in conn.execute("SELECT story, issue FROM threads").fetchall():
        state = json.loads(gh("issue", "view", str(r["issue"]), "-R", repo, "--json", "state"))["state"]
        conn.execute("UPDATE threads SET state = ? WHERE story = ?", (state, r["story"]))
    conn.commit()


def current_state(story, ledger):
    state = {fid: nd._status(f) for fid, f in ledger["facts"].items()}
    state |= {f"q:{q['id']}": "answered" if nd.answers(q, ledger["facts"]) else "open"
              for q in story.get("question", [])}
    return state


def change_lines(story, ledger, old, new):
    facts, lines = ledger["facts"], []
    by = {c["fact"]: c for c in ledger["contradictions"]}
    for fid, f in facts.items():
        was = old.get(fid, "UNKNOWN")
        if new[fid] == was:
            continue
        line = f"- **{f['text']}** {was} → {new[fid]}"
        if f["status"] == "CONTRADICTED" and fid in by:
            c = by[fid]
            line += f" by \"{facts[c['by_fact']]['text']}\" — {nd._cite(c['source_name'], c['url'], c['at'])}"
        elif f["evidence"]:
            line += f" — {nd._sources(f)}"
        lines.append(line)
    for q in story.get("question", []):
        key = f"q:{q['id']}"
        if new[key] != old.get(key, "open"):
            said = "; ".join(a["text"] for a in nd.answers(q, facts))
            lines.append(f"- Question answered: **{q['text']}** {said}" if said
                         else f"- Question open again: **{q['text']}**")
    return lines


def _post(repo, thread, title, body, gh):
    if len(body) > BODY_MAX:
        body = body[:BODY_MAX] + "\n\n_Cut short: GitHub's size limit. The full digest is in `news/digests/`._"
    if thread:
        gh("issue", "comment", str(thread["issue"]), "-R", repo, "--body-file", "-", stdin=body)
        return thread["issue"]
    url = gh("issue", "create", "-R", repo, "-t", title, "--body-file", "-", stdin=body)
    return int(url.rstrip("/").rsplit("/", 1)[-1])


def deliver(conn, stories, sources, repo, gh=gh, now=None, dry_run=False):
    """Post each story's changes. Returns [(story id, "changes" | "ask", issue number)]."""
    now = now or nf.utcnow()
    items = nf.load_items(conn, sources)
    posted = []
    for story in stories:
        sid = story["id"]
        thread = conn.execute("SELECT * FROM threads WHERE story = ?", (sid,)).fetchone()
        old = {r["key"]: r["status"] for r in conn.execute("SELECT * FROM delivered WHERE story = ?", (sid,))}
        ledger = nl.replay(story, items)
        new = current_state(story, ledger)
        lines = change_lines(story, ledger, old, new)
        if lines:
            kind, changed_at, asked_at = "changes", now, None
            since = thread["changed_at"] if thread else None
            body = nd.render(story, ledger, since=since, now=now, changes=lines) + "\n" + FOOTER
        else:
            changed_at = thread["changed_at"] if thread else f"{story.get('since', now[:10])}T00:00:00Z"
            last = (thread["asked_at"] if thread else None) or changed_at
            if datetime.fromisoformat(now) - datetime.fromisoformat(last) < timedelta(days=STALE_DAYS):
                continue
            kind, asked_at = "ask", now
            body = (f"No change in this story since {changed_at[:10]}. Stop tracking it?\n\n"
                    f"Close this issue to stop. Leave it open to keep going; I'll ask again in {STALE_DAYS} days.")
        if dry_run:
            print(f"--- {sid}: {kind}\n{body}\n")
            posted.append((sid, kind, thread["issue"] if thread else None))
            continue
        issue = _post(repo, thread, f"News: {story['title']}", body, gh)
        # Recorded only once the post went out, so a failed one is retried.
        conn.execute("DELETE FROM delivered WHERE story = ?", (sid,))
        conn.executemany("INSERT INTO delivered VALUES (?, ?, ?)", [(sid, k, v) for k, v in new.items()])
        conn.execute("INSERT OR REPLACE INTO threads VALUES (?, ?, 'OPEN', ?, ?)", (sid, issue, changed_at, asked_at))
        conn.commit()
        posted.append((sid, kind, issue))
    return posted


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=nf.DEFAULT_DB)
    ap.add_argument("--sources", default=nf.DEFAULT_SOURCES)
    ap.add_argument("--stories", default=nf.DEFAULT_STORIES)
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--dry-run", action="store_true", help="print what would be posted; touch nothing")
    args = ap.parse_args(argv)
    conn = nf.connect(args.db)
    if not args.dry_run:
        require_private(args.repo)
        sync_threads(conn, args.repo)
    posted = deliver(conn, nf.open_stories(conn, args.stories), nl.load_sources(args.sources),
                     args.repo, dry_run=args.dry_run)
    print(json.dumps([dict(zip(("story", "kind", "issue"), p)) for p in posted]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
