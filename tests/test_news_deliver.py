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
    """`lose` names commands that reach GitHub but whose reply is lost; `gone` is a deleted issue."""

    def __init__(self, private=True, state="OPEN", fail=(), lose=(), gone=None):
        self.private, self.state, self.fail, self.calls = private, state, fail, []
        self.lose, self.gone = lose, gone

    def __call__(self, *args, stdin=None):
        cmd = " ".join(args[:2])
        if cmd in self.fail:
            raise RuntimeError(f"gh {cmd}: boom")
        if self.gone and str(self.gone) in args:
            raise RuntimeError(f"gh {cmd}: not found")
        self.calls.append((cmd, args, stdin))
        if cmd in self.lose:
            raise RuntimeError(f"gh {cmd}: timed out")
        bodies = [b for c, a, b in self.calls if c == "issue comment" or c == "issue create"]
        return {"repo view": json.dumps({"isPrivate": self.private}),
                "issue view": json.dumps({"state": self.state, "body": (bodies or [""])[0],
                                          "comments": [{"body": b} for b in bodies[1:]]}),
                "issue list": json.dumps([{"number": 7, "title": a[a.index("-t") + 1], "body": b}
                                          for c, a, b in self.calls if c == "issue create"]),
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
    nv._post("o/r", None, "t", "x" * 70000, "<!-- m -->", gh)
    body = gh.posts()[0][1]
    assert len(body) < 65536 and "Cut short" in body and body.endswith("<!-- m -->")


@pytest.mark.parametrize("cmd", ["issue create", "issue comment"])
def test_a_post_whose_reply_was_lost_is_not_posted_again(tmp_path, cmd):
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    if cmd == "issue comment":
        _deliver(conn, gh)
        _add(conn, _items("gov-dec16"))
    gh.lose = (cmd,)
    with pytest.raises(RuntimeError, match="timed out"):
        _deliver(conn, gh)
    gh.lose, n = (), len(gh.posts())
    assert _deliver(conn, gh) == [(SID, "changes", 7)]
    assert len(gh.posts()) == n
    assert _deliver(conn, gh) == []


def test_after_a_lost_reply_only_what_moved_since_is_posted(tmp_path):
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh(lose=("issue create",))
    with pytest.raises(RuntimeError, match="timed out"):
        _deliver(conn, gh)
    gh.lose = ()
    _add(conn, _items("gov-dec16"))
    assert _deliver(conn, gh) == [(SID, "changes", 7)]
    assert [c for c, _ in gh.posts()] == ["issue create", "issue comment"]
    changed = gh.posts()[-1][1].split("### What changed")[1].split("\n### ")[0]
    assert "→ CONTRADICTED by" in changed and "Azur says it took data" not in changed


def test_a_change_that_comes_back_is_posted_again(tmp_path):
    """A marker stops a retry only: the same statuses reached again later are a new post."""
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    _deliver(conn, gh)
    for day in (23, 24):
        conn.execute("UPDATE delivered SET status = 'UNKNOWN' WHERE key = 'claim-azur-alberta'")
        assert _deliver(conn, gh, now=f"2026-12-{day}T12:00:00Z") == [(SID, "changes", 7)]
    assert len(gh.posts()) == 3


def test_a_new_story_does_not_take_over_an_issue_with_the_same_title(tmp_path):
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    _deliver(conn, gh)
    nv.deliver(conn, [{**STORY, "id": "same-title"}], SOURCES, "o/r", gh, now=NOW)
    assert [c for c, _ in gh.posts()] == ["issue create", "issue create"]


def test_a_failed_database_write_leaves_the_storys_record_whole(tmp_path):
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    _deliver(conn, gh)
    rows = conn.execute("SELECT COUNT(*) FROM delivered").fetchone()[0]
    _add(conn, _items("gov-dec16"))
    conn.execute(f"CREATE TRIGGER t BEFORE INSERT ON delivered WHEN NEW.story = '{SID}' "
                 "BEGIN SELECT RAISE(ABORT, 'disk full'); END")
    with pytest.raises(RuntimeError, match="disk full"):
        nv.deliver(conn, [STORY, {**STORY, "id": "z-next"}], SOURCES, "o/r", gh, now=NOW)
    assert conn.execute("SELECT COUNT(*) FROM delivered WHERE story = ?", (SID,)).fetchone()[0] == rows


def test_one_storys_missing_issue_does_not_stop_the_others(tmp_path):
    conn = _db(tmp_path, _items("gov-dec14"))
    conn.execute("INSERT INTO threads VALUES ('a-first', 5, 'OPEN', ?, NULL)", (NOW,))
    conn.execute("INSERT INTO threads VALUES (?, 7, 'OPEN', ?, NULL)", (SID, NOW))
    gh = FakeGh(state="CLOSED", gone=5)
    with pytest.raises(RuntimeError, match="a-first.*not found"):
        nv.sync_threads(conn, "o/r", gh)
    assert conn.execute("SELECT state FROM threads WHERE story = ?", (SID,)).fetchone()[0] == "CLOSED"
    with pytest.raises(RuntimeError, match="a-first.*not found"):
        nv.deliver(conn, [{**STORY, "id": "a-first"}, STORY], SOURCES, "o/r", gh, now=NOW)
    assert conn.execute("SELECT COUNT(*) FROM delivered WHERE story = ?", (SID,)).fetchone()[0]


def test_reopening_restarts_the_30_quiet_days(tmp_path):
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    _deliver(conn, gh)
    nv.sync_threads(conn, "o/r", FakeGh(state="CLOSED"), now="2026-12-23T12:00:00Z")
    nv.sync_threads(conn, "o/r", FakeGh(), now="2027-02-06T12:00:00Z")
    nv.sync_threads(conn, "o/r", FakeGh(), now="2027-02-07T12:00:00Z")  # still open: the clock doesn't move
    assert _deliver(conn, gh, now="2027-02-07T12:00:00Z") == []
    assert _deliver(conn, gh, now="2027-03-08T12:00:00Z") == [(SID, "ask", 7)]


def test_a_firm_statement_is_cited_over_the_same_sources_hedged_one(tmp_path):
    def item(day, verb):
        return {"url": f"https://www.alberta.ca/r{day}", "source_id": "alberta-news",
                "stated_at": f"2026-12-{day}T00:00:00Z",
                "text": f"Alberta government cyber breach update.\nThe data {verb} include social insurance numbers."}
    conn, gh = _db(tmp_path, [item(17, "may")]), FakeGh()
    _deliver(conn, gh)
    _add(conn, [item(20, "does")])
    _deliver(conn, gh)
    line = next(ln for ln in gh.posts()[-1][1].splitlines() if "CONFIRMED (may include) → CONFIRMED" in ln)
    assert "/r20)" in line and "/r17)" not in line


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
    """A Fetcher whose every request fails or, with ok=True, answers with a plain page."""

    def __init__(self, ok):
        self.ok, self.log = ok, None

    def get(self, url, sid):
        self.log("ok" if self.ok else "error", url, "")
        return "<p>Hello.</p>" if self.ok else None


def _run(tmp_path, gh, ok=True, push=lambda: None, stories=nf.DEFAULT_STORIES):
    _db(tmp_path, _items("gov-dec14")).close()
    return nr.run("o/r", tmp_path / "news.db", gh, push, NoNet(ok), tmp_path / "digests", tmp_path / "export", stories)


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


def test_every_post_carries_the_text_the_email_workflow_looks_for(tmp_path):
    """The strings are copied from .github/workflows/news-notify.yml in the data repo; a post without them emails nobody."""
    conn, gh = _db(tmp_path, _items("gov-dec14")), FakeGh()
    _deliver(conn, gh)
    _add(conn, _items("gov-dec16"))
    _deliver(conn, gh)
    _deliver(conn, gh, now="2027-06-01T00:00:00Z")  # the "stop tracking it?" question
    bodies = [b for _, b in gh.posts()]
    assert len(bodies) == 3 and all("<!-- news " in b for b in bodies)
    assert all("\n### What changed" in b for b in bodies[:2])
    failed = FakeGh()
    nr.report_failure("o/r", ["fetch: boom"], failed)
    assert "`src/news_run.py` on the Oracle box" in failed.posts()[0][1]


def test_a_run_with_far_fewer_working_sources_than_the_last_fails(tmp_path):
    conn = nf.connect(tmp_path / "news.db")
    for at, n in (("2026-12-21T00:00:00Z", 8), ("2026-12-22T00:00:00Z", 3)):
        conn.executemany("INSERT INTO fetch_log VALUES (?, ?, 'u', 'ok', '')", [(at, f"s{i}") for i in range(n)])
    assert nr.check_fetch(conn, "2026-12-21T00:00:00Z") == 8
    with pytest.raises(RuntimeError, match="only 3"):
        nr.check_fetch(conn, "2026-12-22T00:00:00Z")


def test_a_source_whose_page_held_nothing_usable_is_not_counted_as_working(tmp_path):
    conn = nf.connect(tmp_path / "news.db")
    rows = [("good", "u", "ok"), ("good", "u", "entries"), ("good", "u/article", "ok"), ("good", "u/article", "empty-text"),
            ("blank", "u", "empty"), ("moved", "u", "ok"), ("moved", "u", "no-entries"),
            ("broken", "u", "ok"), ("broken", "u", "parse-error"), ("shell", "u", "ok"), ("shell", "u", "empty-text")]
    conn.executemany("INSERT INTO fetch_log VALUES (?, ?, ?, ?, '')", [(NOW, *r) for r in rows])
    assert nr.check_fetch(conn, NOW) == 1


def test_an_empty_body_and_an_index_with_no_links_are_logged_as_such(monkeypatch):
    log = []
    f = nf.Fetcher({"user_agent": "t/1", "delay_s": 0}, lambda result, url, detail: log.append(result))
    body = {"https://x.org/robots.txt": "", "https://x.org/blank": " \n", "https://x.org/index": "<p>Are you a robot?</p>"}
    monkeypatch.setattr(f, "_raw", body.get)
    assert f.get("https://x.org/blank", "s") is None
    src = {"id": "s", "fetch": "html_index", "url": "https://x.org/index", "link_pattern": "/news/"}
    assert list(nf.fetch_source(src, f, [STORY])) == []
    assert log == ["empty", "ok", "no-entries"]


def test_a_broken_story_file_is_reported_and_still_backs_up(tmp_path):
    (tmp_path / "stories").mkdir()
    (tmp_path / "stories/x.toml").write_text("id = ")
    gh, pushed = FakeGh(), []
    assert _run(tmp_path, gh, push=lambda: pushed.append(1), stories=tmp_path / "stories") == 1
    assert "load stories: TOMLDecodeError" in gh.posts()[-1][1]
    assert pushed and (tmp_path / "export/items.jsonl").exists()


def test_a_lost_database_stops_the_run_before_it_posts(tmp_path):
    """Empty, or holding the items but not the story issues: either would open every issue again."""
    full = _db(tmp_path, _items("gov-dec14"))
    _deliver(full, FakeGh())
    nx.export(full, tmp_path / "export")
    for name, items in (("fresh.db", []), ("no-threads.db", _items("gov-dec14"))):
        conn = nf.connect(tmp_path / name)
        _add(conn, items)
        gh, pushed = FakeGh(), []
        assert nr.run("o/r", tmp_path / name, gh, lambda: pushed.append(1), NoNet(True),
                      tmp_path / "digests", tmp_path / "export") == 1
        assert gh.open_titles() == [nr.FAIL_TITLE] and "restore it first" in gh.posts()[0][1]
        assert not pushed and not conn.execute("SELECT 1 FROM fetch_log").fetchone()


def test_an_unreadable_backup_is_reported_but_stops_nothing_else(tmp_path):
    (tmp_path / "export").mkdir()
    (tmp_path / "export/items.jsonl").write_text("<<<<<<< HEAD\n")
    gh = FakeGh()
    assert _run(tmp_path, gh) == 1
    assert len(gh.open_titles()) == 2 and "back up: JSONDecodeError" in gh.posts()[-1][1]
    # With nothing in the database there is no telling what was lost, so that does stop it.
    gh = FakeGh()
    nr.run("o/r", tmp_path / "fresh.db", gh, lambda: None, NoNet(True), tmp_path / "digests", tmp_path / "export")
    assert gh.open_titles() == [nr.FAIL_TITLE]
    assert not nf.connect(tmp_path / "fresh.db").execute("SELECT 1 FROM fetch_log").fetchone()


def test_a_row_removed_on_purpose_is_accepted_with_force(tmp_path):
    conn = _db(tmp_path, _items("gov-dec14"))
    _deliver(conn, FakeGh())
    nx.export(conn, tmp_path / "out")
    with conn:
        conn.execute("DELETE FROM threads")
    args = ["export", "--db", str(tmp_path / "news.db"), "--dir", str(tmp_path / "out")]
    with pytest.raises(nx.RowsLost, match="--force"):
        nx.main(args)
    assert nx.main([*args, "--force"]) == 0
    nx.check_nothing_lost(conn, tmp_path / "out")


def test_a_posting_error_still_backs_up_and_commits(tmp_path):
    pushed = []
    gh = FakeGh(fail=("repo view",))
    assert _run(tmp_path, gh, push=lambda: pushed.append(1)) == 1
    assert pushed and (tmp_path / "export/items.jsonl").exists()
    assert "post: RuntimeError" in gh.posts()[-1][1]


def sh(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def clones(tmp_path, monkeypatch):
    """The box's clone of the data repo, and another clone that pushed after it."""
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
    return box, other


def test_nothing_is_committed_to_another_sessions_branch(clones):
    box, _ = clones
    sh(box, "switch", "-qc", "feature")
    before = sh(box, "rev-parse", "HEAD")
    with pytest.raises(RuntimeError, match="is on feature, not main"):
        nr.commit_and_push()
    assert sh(box, "rev-parse", "HEAD") == before


def test_a_conflicting_remote_leaves_the_clone_on_its_branch_with_a_clean_backup(clones):
    box, other = clones
    (other / "news/export").mkdir(parents=True)
    (other / "news/export/items.jsonl").write_text("theirs")
    sh(other, "add", "news")
    sh(other, "commit", "-qm", "c")
    sh(other, "push", "-q")
    with pytest.raises(RuntimeError, match="git pull"):
        nr.commit_and_push()
    assert sh(box, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    assert (box / "news/export/items.jsonl").read_text() == "y"


def test_the_commit_takes_only_digests_and_backup_and_survives_a_newer_remote(tmp_path, clones):
    nr.commit_and_push()
    nr.commit_and_push()  # nothing new: no commit, no error
    files = sh(tmp_path / "origin.git", "ls-tree", "-r", "--name-only", "main").split()
    assert files == ["a", "b", "news/digests/2026-12-22.md", "news/export/items.jsonl"]
