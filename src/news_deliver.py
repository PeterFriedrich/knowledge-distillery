"""Post a story's changes to its GitHub issue in the private data repo.

One issue per story; later changes are comments on it. A change is a fact
whose status differs from the one last posted (table `delivered`), or a
question that became answered, so a post that fails is retried by the next run.
Each post ends in a hidden marker holding the statuses it reported; a retry
that finds it on GitHub (the post went out but the reply was lost) records those
and posts only what changed since.
Unmatched items and leads never cause a post. One story's error doesn't stop
the others.

The owner stops a story by closing its issue and resumes it by reopening.
After STALE_DAYS without a change the issue asks whether to close it; it is
never closed from here.

Usage:
    python src/news_deliver.py [--db PATH] [--repo OWNER/NAME] [--dry-run]
"""

import argparse
import json
import re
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


def _each(rows, name, fn):
    """fn(row) for every row, then raise if any failed. Returns the results."""
    out, errors = [], []
    for r in rows:
        try:
            out.append(fn(r))
        except Exception as e:
            errors.append(f"{r[name]}: {type(e).__name__}: {e}")
    if errors:
        raise RuntimeError("; ".join(errors))
    return out


def sync_threads(conn, repo, gh=gh, now=None):
    """Read back whether the owner closed or reopened each story's issue."""
    def sync(r):
        state = json.loads(gh("issue", "view", str(r["issue"]), "-R", repo, "--json", "state"))["state"]
        with conn:
            if (r["state"], state) == ("CLOSED", "OPEN"):  # time spent closed isn't quiet time: restart the 30 days
                conn.execute("UPDATE threads SET asked_at = ? WHERE story = ?", (now or nf.utcnow(), r["story"]))
            conn.execute("UPDATE threads SET state = ? WHERE story = ?", (state, r["story"]))

    _each(conn.execute("SELECT story, issue, state FROM threads").fetchall(), "story", sync)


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


def _marker(sid, kind, thread):
    """Start of a post's marker. The thread's times move with each recorded post, so only a retry repeats it."""
    return f"<!-- news {sid} {kind} {thread['changed_at'] if thread else '-'} {thread['asked_at'] if thread else '-'} "


def _unrecorded(repo, sid, kind, thread, gh):
    """(issue, statuses) of a post that reached GitHub but was never recorded; statuses is None if there is none."""
    if thread:
        issue = thread["issue"]
        view = json.loads(gh("issue", "view", str(issue), "-R", repo, "--json", "body,comments"))
        bodies = [view["body"], *(c["body"] for c in view["comments"])]
    else:  # matched on the marker, not the title: another story's issue may have the same one
        found = [i for i in json.loads(gh("issue", "list", "-R", repo, "--state", "all", "--limit", "1000",
                                          "--json", "number,body")) if _marker(sid, kind, None) in i["body"]]
        issue, bodies = (found[0]["number"], [found[0]["body"]]) if found else (None, [])
    for b in reversed(bodies):
        m = re.search(re.escape(_marker(sid, kind, thread)) + r"(\{.*\}) -->", b)
        if m:
            return issue, json.loads(m.group(1))
    return issue, None


def _post(repo, issue, title, body, marker, gh):
    """Comment on the story's issue, or open it. Returns the issue number."""
    if len(body) > BODY_MAX:
        body = body[:BODY_MAX] + "\n\n_Cut short: GitHub's size limit. The full digest is in `news/digests/`._"
    body += f"\n\n{marker}"
    if issue:
        gh("issue", "comment", str(issue), "-R", repo, "--body-file", "-", stdin=body)
        return issue
    url = gh("issue", "create", "-R", repo, "-t", title, "--body-file", "-", stdin=body)
    return int(url.rstrip("/").rsplit("/", 1)[-1])


def deliver(conn, stories, sources, repo, gh=gh, now=None, dry_run=False):
    """Post each story's changes. Returns [(story id, "changes" | "ask", issue number)]."""
    now = now or nf.utcnow()
    items = nf.load_items(conn, sources)

    def one(story):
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
                return None
            kind, asked_at = "ask", now
            body = (f"No change in this story since {changed_at[:10]}. Stop tracking it?\n\n"
                    f"Close this issue to stop. Leave it open to keep going; I'll ask again in {STALE_DAYS} days.")
        if dry_run:
            print(f"--- {sid}: {kind}\n{body}\n")
            return sid, kind, thread["issue"] if thread else None

        def record(issue, state):
            with conn:
                conn.execute("DELETE FROM delivered WHERE story = ?", (sid,))
                conn.executemany("INSERT INTO delivered VALUES (?, ?, ?)", [(sid, k, v) for k, v in state.items()])
                conn.execute("INSERT OR REPLACE INTO threads VALUES (?, ?, 'OPEN', ?, ?)",
                             (sid, issue, changed_at, asked_at))

        issue, went_out = _unrecorded(repo, sid, kind, thread, gh)
        if went_out is not None:
            record(issue, went_out)
            return one(story) or (sid, kind, issue)  # whatever moved after that post
        marker = f"{_marker(sid, kind, thread)}{json.dumps(new)} -->"
        issue = _post(repo, issue, f"News: {story['title']}", body, marker, gh)
        record(issue, new)  # only once the post went out, so a failed one is retried
        return sid, kind, issue

    return [p for p in _each(stories, "id", one) if p]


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
