"""Guards for posting news changes to GitHub, the text backup and the full run
(src/news_deliver.py, src/news_export.py, src/news_run.py). Offline: gh is a fake."""

import json
import subprocess

import pytest
from test_news import SOURCES, STORY, _items

import news_deliver as nv
import news_export as nx
import news_fetch as nf
import news_run as nr

NOW = "2026-12-22T12:00:00Z"
SID = STORY["id"]


class FakeGh:
    def __init__(self, private=True, state="OPEN", fail=()):
        self.private, self.state, self.fail, self.calls = private, state, fail, []

    def __call__(self, *args, stdin=None):
        cmd = " ".join(args[:2])
        if cmd in self.fail:
            raise RuntimeError(f"gh {cmd}: boom")
        self.calls.append((cmd, args, stdin))
        return {"repo view": json.dumps({"isPrivate": self.private}),
                "issue view": json.dumps({"state": self.state}),
                "issue list": json.dumps([{"number": 9, "title": t} for t in self.open_titles()]),
                "issue create": "https://github.com/o/r/issues/7", "issue comment": ""}[cmd]

    def open_titles(self):
        return [a[a.index("-t") + 1] for c, a, _ in self.calls if c == "issue create"]

    def posts(self):
        return [(c, body) for c, _, body in self.calls if c in ("issue create", "issue comment")]


def _db(tmp_path, items):
    conn = nf.connect(tmp_path / "news.db")
    _add(conn, items)
    return conn


def _add(conn, items):
    for it in items:
        nf.store_item(conn, SOURCES, {k: it[k] for k in ("url", "text", "stated_at", "source_id")}, now=it["stated_at"])


def _deliver(conn, gh, now=NOW):
    return nv.deliver(conn, [STORY], SOURCES, "o/r", gh, now=now)


def test_the_first_post_opens_an_issue_and_a_quiet_run_posts_nothing(tmp_path):
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    assert _deliver(conn, gh) == [(SID, "changes", 7)]
    assert _deliver(conn, gh) == []
    assert [c for c, _ in gh.posts()] == ["issue create"]


def test_a_later_change_is_a_comment_naming_only_what_moved(tmp_path):
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    _deliver(conn, gh)
    _add(conn, _items("gov-dec16"))
    assert _deliver(conn, gh) == [(SID, "changes", 7)]
    cmd, body = gh.posts()[-1]
    changed = body.split("### What changed")[1].split("\n### ")[0]
    assert cmd == "issue comment"
    assert "→ CONTRADICTED by" in changed
    assert "Azur says it took data" not in changed  # posted the first time
    assert "### Status" in body and "### Open questions" in body


def test_an_answered_question_is_named(tmp_path):
    q = next(q for q in STORY["question"] if q.get("answered_by"))
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    _deliver(conn, gh)
    conn.execute("INSERT INTO delivered VALUES ('x', 'y', 'z')")  # another story's rows stay out of it
    led = nv.nl.replay(STORY, nf.load_items(conn, SOURCES))
    old = nv.current_state(STORY, led)
    for f in q["answered_by"]:
        led["facts"][f]["status"] = "CONFIRMED"
    lines = nv.change_lines(STORY, led, old, nv.current_state(STORY, led))
    assert any("Question answered" in ln and q["text"] in ln for ln in lines)


def test_a_failed_post_is_retried_by_the_next_run(tmp_path):
    conn = _db(tmp_path, _items("gov-dec14"))
    with pytest.raises(RuntimeError):
        _deliver(conn, FakeGh(fail=("issue create",)))
    assert _deliver(conn, FakeGh()) == [(SID, "changes", 7)]


def test_an_unmatched_item_alone_posts_nothing(tmp_path):
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    _deliver(conn, gh)
    nf.store_item(conn, SOURCES, {"url": "https://www.cbc.ca/news/y", "source_id": "cbc", "stated_at": NOW,
                                  "text": "Alberta opposition calls for a debate on the cyber incident."}, now=NOW)
    assert nv.nl.replay(STORY, nf.load_items(conn, SOURCES))["unmatched"]
    assert _deliver(conn, gh) == []


def test_after_30_quiet_days_it_asks_once_and_closes_nothing(tmp_path):
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    _deliver(conn, gh)
    assert _deliver(conn, gh, now="2027-01-20T12:00:00Z") == []
    assert _deliver(conn, gh, now="2027-01-21T12:00:00Z") == [(SID, "ask", 7)]
    assert "Stop tracking it?" in gh.posts()[-1][1]
    assert _deliver(conn, gh, now="2027-01-22T12:00:00Z") == []
    assert _deliver(conn, gh, now="2027-02-20T12:00:00Z") == [(SID, "ask", 7)]
    assert {c for c, _ in gh.posts()} == {"issue create", "issue comment"}


def test_closing_the_issue_stops_the_story_and_reopening_resumes_it(tmp_path):
    conn = _db(tmp_path, _items("gov-dec14"))
    _deliver(conn, FakeGh())
    nv.sync_threads(conn, "o/r", FakeGh(state="CLOSED"))
    assert SID not in [s["id"] for s in nf.open_stories(conn, nf.DEFAULT_STORIES)]
    nv.sync_threads(conn, "o/r", FakeGh(state="OPEN"))
    assert SID in [s["id"] for s in nf.open_stories(conn, nf.DEFAULT_STORIES)]


def test_nothing_is_posted_to_a_public_repo():
    with pytest.raises(RuntimeError, match="not private"):
        nv.require_private("o/r", FakeGh(private=False))


def test_a_long_body_is_cut_below_githubs_limit():
    gh = FakeGh()
    nv._post("o/r", None, "t", "x" * 70000, gh)
    assert len(gh.posts()[0][1]) < 65536 and "Cut short" in gh.posts()[0][1]


def test_the_backup_restores_every_table(tmp_path):
    conn = _db(tmp_path, _items())
    nf.store_item(conn, SOURCES, {"url": "https://www.cbc.ca/z", "source_id": "cbc", "text": "line\u2028sep\r\né"}, now=NOW)
    _deliver(conn, FakeGh())
    nx.export(conn, tmp_path / "out")
    back = nf.connect(tmp_path / "back.db")
    nx.restore(back, tmp_path / "out")
    for t in nx.TABLES:
        rows = [tuple(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY rowid")]
        assert [tuple(r) for r in back.execute(f"SELECT * FROM {t} ORDER BY rowid")] == rows
        assert rows or t == "runs"
    assert _deliver(back, FakeGh()) == []  # the restored database posts nothing twice
    with pytest.raises(RuntimeError, match="not empty"):
        nx.restore(back, tmp_path / "out")


def test_an_emptied_database_does_not_overwrite_the_backup(tmp_path):
    nx.export(_db(tmp_path, _items()), tmp_path / "out")
    before = (tmp_path / "out/items.jsonl").read_text()
    with pytest.raises(RuntimeError, match="restore it first"):
        nx.export(nf.connect(tmp_path / "fresh.db"), tmp_path / "out")
    assert (tmp_path / "out/items.jsonl").read_text() == before


class NoNet:
    """A Fetcher whose every request fails or, with ok=True, answers with an empty page."""

    def __init__(self, ok):
        self.ok, self.log = ok, None

    def get(self, url, sid):
        self.log("ok" if self.ok else "error", url, "")
        return "" if self.ok else None


def _run(tmp_path, gh, ok=True, push=lambda: None):
    _db(tmp_path, _items("gov-dec14")).close()
    return nr.run("o/r", tmp_path / "news.db", gh, push, NoNet(ok), tmp_path / "digests", tmp_path / "export")


def test_a_full_run_posts_backs_up_and_reports_no_failure(tmp_path):
    gh = FakeGh()
    assert _run(tmp_path, gh) == 0
    assert nr.FAIL_TITLE not in gh.open_titles()
    assert (tmp_path / "export/items.jsonl").exists() and list((tmp_path / "digests").glob("*.md"))
    assert len(gh.posts()) == 1


def test_a_run_no_source_answered_files_one_failure_issue_then_comments(tmp_path):
    gh = FakeGh()
    assert _run(tmp_path, gh, ok=False) == 1
    assert _run(tmp_path, gh, ok=False) == 1
    assert gh.open_titles().count(nr.FAIL_TITLE) == 1
    assert "0 sources answered" in gh.posts()[-1][1] and gh.posts()[-1][0] == "issue comment"


def test_a_run_with_far_fewer_working_sources_than_the_last_fails(tmp_path):
    conn = nf.connect(tmp_path / "news.db")
    for at, n in (("2026-12-21T00:00:00Z", 8), ("2026-12-22T00:00:00Z", 3)):
        conn.executemany("INSERT INTO fetch_log VALUES (?, ?, 'u', 'ok', '')", [(at, f"s{i}") for i in range(n)])
    assert nr.check_fetch(conn, "2026-12-21T00:00:00Z") == 8
    with pytest.raises(RuntimeError, match="only 3"):
        nr.check_fetch(conn, "2026-12-22T00:00:00Z")


def test_a_posting_error_still_backs_up_and_commits(tmp_path):
    pushed = []
    gh = FakeGh(fail=("repo view",))
    assert _run(tmp_path, gh, push=lambda: pushed.append(1)) == 1
    assert pushed and (tmp_path / "export/items.jsonl").exists()
    assert "post: RuntimeError" in gh.posts()[-1][1]


def test_the_commit_takes_only_digests_and_backup_and_survives_a_newer_remote(tmp_path, monkeypatch):
    def sh(cwd, *a):
        return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "t")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "t@example.com")
    sh(tmp_path, "init", "-q", "--bare", "-b", "main", "origin.git")
    for d in ("box", "other"):
        sh(tmp_path, "clone", "-q", "origin.git", d)
    box, other = tmp_path / "box", tmp_path / "other"
    for d, name in ((box, "a"), (other, "b")):
        sh(d, "symbolic-ref", "HEAD", "refs/heads/main")
        (d / name).write_text("x")
        if d == other:
            sh(d, "pull", "-q", "origin", "main")
        sh(d, "add", name)
        sh(d, "commit", "-qm", name)
        sh(d, "push", "-q", "-u", "origin", "main")
    for p in ("news/digests/2026-12-22.md", "news/export/items.jsonl", "news/news.db"):
        (box / p).parent.mkdir(parents=True, exist_ok=True)
        (box / p).write_text("y")
    monkeypatch.setattr(nr, "DATA_REPO", box)
    nr.commit_and_push()
    nr.commit_and_push()  # nothing new: no commit, no error
    files = sh(tmp_path / "origin.git", "ls-tree", "-r", "--name-only", "main").split()
    assert files == ["a", "b", "news/digests/2026-12-22.md", "news/export/items.jsonl"]
