"""One full news run: fetch, digest, post, back up, commit to the private data repo.

Each step runs even if an earlier one failed, so a posting error doesn't cost
the backup. Any error goes to one open "News run failed" issue (a comment when
it is already open) and the exit code is 1.

Usage:
    python src/news_run.py
"""

import json
import subprocess
import sys

import news_deliver as nv
import news_digest as nd
import news_export as nx
import news_fetch as nf
import news_ledger as nl

DATA_REPO = nf.ROOT / "data/raw/private"
FAIL_TITLE = "News run failed"


def git(*args):
    p = subprocess.run(["git", *args], cwd=DATA_REPO, capture_output=True, text=True, timeout=300)
    if p.returncode:
        raise RuntimeError(f"git {args[0]}: {(p.stderr or p.stdout).strip()[:300]}")
    return p.stdout.strip()


def check_fetch(conn, run_at):
    """An empty read is a failure, not a quiet day: also fail below half the last run's working sources."""
    def working(at):
        return conn.execute("SELECT COUNT(DISTINCT source_id) FROM fetch_log WHERE run_at = ? AND result = 'ok'",
                            (at,)).fetchone()[0]
    ok = working(run_at)
    prev = conn.execute("SELECT MAX(run_at) FROM fetch_log WHERE run_at < ?", (run_at,)).fetchone()[0]
    floor = working(prev) / 2 if prev else 0
    if ok == 0 or ok < floor:
        raise RuntimeError(f"only {ok} sources answered (last run: {working(prev) if prev else 'none'})")
    return ok


def commit_and_push():
    paths = [p for p in ("news/digests", "news/export") if (DATA_REPO / p).exists()]
    git("add", "--", *paths)
    if git("status", "--porcelain", "--", *paths):
        git("commit", "-m", f"news: digest and backup {nf.utcnow()[:10]}", "--", *paths)
    try:
        git("push")
    except RuntimeError:  # another session pushed first
        git("pull", "--rebase")
        git("push")


def report_failure(repo, errors, gh=nv.gh):
    body = "\n".join([f"{nf.utcnow()}, `src/news_run.py` on the Oracle box:", ""] + [f"- {e}" for e in errors])
    found = [i for i in json.loads(gh("issue", "list", "-R", repo, "--state", "open", "--limit", "200",
                                      "--json", "number,title")) if i["title"] == FAIL_TITLE]
    if found:
        gh("issue", "comment", str(found[0]["number"]), "-R", repo, "--body-file", "-", stdin=body)
    else:
        gh("issue", "create", "-R", repo, "-t", FAIL_TITLE, "--body-file", "-", stdin=body)


def run(repo=nv.DEFAULT_REPO, db=nf.DEFAULT_DB, gh=nv.gh, push=commit_and_push, fetcher=None,
        digests=nd.DEFAULT_OUT, backup=nx.DEFAULT_DIR, stories_dir=nf.DEFAULT_STORIES):
    errors, done = [], {}

    def step(name, fn):
        try:
            done[name] = fn()
        except (Exception, SystemExit) as e:
            errors.append(f"{name}: {type(e).__name__}: {e}")

    conn = nf.connect(db)
    sources = nl.load_sources(nf.DEFAULT_SOURCES)
    step("read issues", lambda: nv.sync_threads(conn, repo, gh))
    stories = nf.open_stories(conn, stories_dir)

    def fetch():
        run_at, _ = nf.run(conn, sources, stories, fetcher=fetcher)
        return check_fetch(conn, run_at)

    def post():
        nv.require_private(repo, gh)
        return nv.deliver(conn, stories, sources, repo, gh)

    if stories:
        step("fetch", fetch)
        step("digest", lambda: nd.main(["--db", str(db), "--out", str(digests), "--stories", str(stories_dir)]))
        step("post", post)
    step("back up", lambda: nx.export(conn, backup))
    step("commit", push)
    if errors:
        report_failure(repo, errors, gh)
    print(json.dumps({"stories": [s["id"] for s in stories], "sources_ok": done.get("fetch"),
                      "posted": done.get("post"), "backup": done.get("back up"), "errors": errors}))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(run())
