"""One full news run: fetch, digest, post, back up, commit to the private data repo.

Each step runs even if an earlier one failed, so a posting error doesn't cost
the backup. The exception is a database that lacks what the backup holds: the
run stops there, since it would open every story's issue again. Any error goes
to one open "News run failed" issue (a comment when it is already open) and the
exit code is 1.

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
DATA_BRANCH = "main"
FAIL_TITLE = "News run failed"


def git(*args):
    p = subprocess.run(["git", *args], cwd=DATA_REPO, capture_output=True, text=True, timeout=300)
    if p.returncode:
        raise RuntimeError(f"git {args[0]}: {(p.stderr or p.stdout).strip()[:300]}")
    return p.stdout.strip()


def check_fetch(conn, run_at):
    """An empty read is a failure, not a quiet day: also fail below half the last run's working sources.

    A source works if some URL of it answered and nothing was wrong with what that URL returned.
    """
    def working(at):
        return conn.execute(
            "SELECT COUNT(DISTINCT source_id) FROM fetch_log a WHERE run_at = ? AND result = 'ok' AND NOT EXISTS ("
            "SELECT 1 FROM fetch_log b WHERE b.run_at = a.run_at AND b.source_id = a.source_id AND b.url = a.url"
            " AND b.result IN ('parse-error', 'empty-text', 'no-entries'))", (at,)).fetchone()[0]
    ok = working(run_at)
    prev = conn.execute("SELECT MAX(run_at) FROM fetch_log WHERE run_at < ?", (run_at,)).fetchone()[0]
    floor = working(prev) / 2 if prev else 0
    if ok == 0 or ok < floor:
        raise RuntimeError(f"only {ok} sources answered (last run: {working(prev) if prev else 'none'})")
    return ok


def commit_and_push():
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if branch != DATA_BRANCH:  # the clone is shared; another session's branch isn't ours to commit to
        raise RuntimeError(f"{DATA_REPO} is on {branch}, not {DATA_BRANCH}; nothing committed")
    paths = [p for p in ("news/digests", "news/export") if (DATA_REPO / p).exists()]
    git("add", "--", *paths)
    if git("status", "--porcelain", "--", *paths):
        git("commit", "-m", f"news: digest and backup {nf.utcnow()[:10]}", "--", *paths)
    try:
        git("push")
    except RuntimeError:  # another session pushed first
        try:
            git("pull", "--rebase")
        except RuntimeError as e:
            # Left half done, a conflict would break the backup files for every later run.
            try:
                git("rebase", "--abort")
            except RuntimeError:  # the pull refused before it started a rebase
                pass
            raise e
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

    def open_db():
        conn = nf.connect(db)
        try:
            nx.check_nothing_lost(conn, backup)
        except nx.RowsLost:
            raise
        except Exception:  # unreadable backup: the "back up" step reports it, and only an empty database must stop
            if not conn.execute("SELECT 1 FROM items").fetchone():
                raise
        return conn

    def fetch():
        run_at, _ = nf.run(conn, sources, stories, fetcher=fetcher)
        return check_fetch(conn, run_at)

    def post():
        nv.require_private(repo, gh)
        return nv.deliver(conn, stories, sources, repo, gh)

    step("open database", open_db)
    conn, stories = done.get("open database"), []
    if conn:
        step("load sources", lambda: nl.load_sources(nf.DEFAULT_SOURCES))
        step("read issues", lambda: nv.sync_threads(conn, repo, gh))
        step("load stories", lambda: nf.open_stories(conn, stories_dir))
        sources, stories = done.get("load sources"), done.get("load stories", [])
        if sources and stories:
            step("fetch", fetch)
            step("digest", lambda: nd.main(["--db", str(db), "--out", str(digests), "--stories", str(stories_dir)]))
            step("post", post)
        step("back up", lambda: nx.export(conn, backup))
        step("commit", push)
    print(json.dumps({"stories": [s["id"] for s in stories], "sources_ok": done.get("fetch"),
                      "posted": done.get("post"), "backup": done.get("back up"), "errors": errors}))
    if errors:  # after the print, so the errors are on record even if GitHub is what's down
        report_failure(repo, errors, gh)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(run())
