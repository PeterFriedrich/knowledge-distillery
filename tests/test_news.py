"""Evals for the news module, replaying the Alberta breach timeline
(tests/fixtures/news/alberta_timeline.toml) through src/news_ledger.py,
src/news_fetch.py and src/news_digest.py. Offline: nothing here touches the
network."""

import sqlite3
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import news_digest as nd  # noqa: E402
import news_fetch as nf  # noqa: E402
import news_ledger as nl  # noqa: E402

STORY = nl.load_story(ROOT / "config/news/stories/alberta-breach-2026.toml")
SOURCES = nl.load_sources(ROOT / "config/news/sources.toml")
FIXTURE = ROOT / "tests/fixtures/news/alberta_timeline.toml"


def _items(until=None):
    """Fixture items with tier and name filled in from the source registry."""
    raw = tomllib.loads(FIXTURE.read_text())["item"]
    out = []
    for r in raw:
        src = SOURCES["by_id"][r["source"]]
        out.append({
            "id": r["id"], "source_id": src["id"], "source_name": src["name"],
            "tier": src["tier"], "url": r["url"], "stated_at": r["stated_at"],
            "seen_at": r["stated_at"], "title": "", "text": r["text"],
            "labels": r["labels"],
        })
        if r["id"] == until:
            break
    return out


def _status_at(fact, until):
    return nl.replay(STORY, _items(until))["facts"][fact]["status"]


def test_replay_reproduces_each_status_transition_in_order():
    got = [(h["fact"], h["from"], h["to"], h["item_id"])
           for h in nl.replay(STORY, _items())["history"]]
    want = [
        ("claim-azur-alberta", "UNKNOWN", "CLAIMED", "rl-1"),
        ("claim-size", "UNKNOWN", "CLAIMED", "rl-1"),
        ("claim-azure-storage", "UNKNOWN", "CLAIMED", "rl-1"),
        ("claim-github-backup", "UNKNOWN", "CLAIMED", "rl-1"),
        ("wildfire-data", "UNKNOWN", "CLAIMED", "rl-1"),
        ("hr-pay-data", "UNKNOWN", "CLAIMED", "rl-1"),
        ("gov-no-evidence", "UNKNOWN", "CONFIRMED", "gov-dec14"),
        ("systems-offline", "UNKNOWN", "CONFIRMED", "gov-dec14"),
        ("cccs-involved", "UNKNOWN", "CONFIRMED", "gov-dec14"),
        ("claim-released", "UNKNOWN", "CLAIMED", "rl-2"),
        ("gov-pi-accessed", "UNKNOWN", "CONFIRMED", "gov-dec16"),
        ("gov-no-evidence", "CONFIRMED", "CONTRADICTED", "gov-dec16"),
        ("claim-size", "CLAIMED", "REPORTED", "no-1"),
        ("claim-released", "CLAIMED", "REPORTED", "no-1"),
        ("cat-names", "UNKNOWN", "REPORTED", "no-1"),
        ("cat-birth-dates", "UNKNOWN", "REPORTED", "no-1"),
        ("cat-addresses", "UNKNOWN", "REPORTED", "no-1"),
        ("cat-health-numbers", "UNKNOWN", "REPORTED", "no-1"),
        ("cat-sin", "UNKNOWN", "REPORTED", "no-1"),
        ("thousands-records", "UNKNOWN", "REPORTED", "no-1"),
        ("claim-released", "REPORTED", "CONFIRMED", "ab-release-dec17"),
        ("cat-names", "REPORTED", "CONFIRMED", "ab-release-dec17"),
        ("cat-birth-dates", "REPORTED", "CONFIRMED", "ab-release-dec17"),
        ("cat-addresses", "REPORTED", "CONFIRMED", "ab-release-dec17"),
        ("cat-health-numbers", "REPORTED", "CONFIRMED", "ab-release-dec17"),
        ("cat-sin", "REPORTED", "CONFIRMED", "ab-release-dec17"),
        ("oipc-aware", "UNKNOWN", "CONFIRMED", "ab-release-dec17"),
        ("notify-individuals", "UNKNOWN", "CONFIRMED", "ab-release-dec17"),
    ]
    # Within one item, transitions follow the story file's fact order.
    assert got == want


def test_dec14_no_evidence_is_contradicted_by_the_dec16_confirmation():
    before = nl.replay(STORY, _items("rl-2"))["facts"]["gov-no-evidence"]
    assert before["status"] == "CONFIRMED"
    led = nl.replay(STORY, _items("gov-dec16"))
    fact = led["facts"]["gov-no-evidence"]
    assert fact["status"] == "CONTRADICTED"
    [c] = led["contradictions"]
    assert (c["fact"], c["by_fact"], c["item_id"]) == ("gov-no-evidence", "gov-pi-accessed", "gov-dec16")


def test_a_tier_d_article_repeating_a_claim_does_not_promote_it():
    led = nl.replay(STORY, _items("agg-1"))
    for fact in ("cat-sin", "cat-health-numbers"):
        assert led["facts"][fact]["status"] == "UNKNOWN"
        assert [e["item_id"] for e in led["facts"][fact]["evidence"]] == ["agg-1"]
    assert led["facts"]["claim-released"]["status"] == "CLAIMED"  # from rl-2, not agg-1
    assert "agg-1" in [i["id"] for i in led["leads"]]
    only_d = nl.replay(STORY, [i for i in _items() if i["tier"] == "D"])
    assert {f["status"] for f in only_d["facts"].values()} == {"UNKNOWN"}


def test_sin_and_health_numbers_stay_reported_until_a_tier_a_source_states_them():
    for fact in ("cat-sin", "cat-health-numbers"):
        assert _status_at(fact, "no-1") == "REPORTED"
        full = nl.replay(STORY, _items())["facts"][fact]
        assert full["status"] == "CONFIRMED"
        assert full["hedged"]  # the release says "may include"
        assert full["first_seen"]["CONFIRMED"] == "2026-12-17T22:00:00Z"
    # Unhedged official wording is not marked hedged.
    assert not nl.replay(STORY, _items())["facts"]["claim-released"]["hedged"]


def test_syndicated_copies_collapse_to_one_source_entry(tmp_path):
    conn = nf.connect(tmp_path / "news.db")
    body = "EDMONTON — The Alberta government says a cyberattack exposed personal information of Albertans.\nThe Canadian Press"
    a = nf.store_item(conn, SOURCES, {"url": "https://www.thealbertan.com/x", "text": body,
                                      "stated_at": "2026-12-17T16:00:00Z"}, now="2026-12-17T17:00:00Z")
    b = nf.store_item(conn, SOURCES, {"url": "https://ca.yahoo.com/news/x", "text": body.replace(" — ", " -- ") + "  ",
                                      "stated_at": "2026-12-17T16:05:00Z"}, now="2026-12-17T17:00:00Z")
    assert a[0] == "new" and b == ("duplicate", a[1])
    rows = nf.load_items(conn)
    assert len(rows) == 1
    assert rows[0]["source_id"] == "canadian-press" and rows[0]["tier"] == "B"
    assert rows[0]["also_at"] == ["https://ca.yahoo.com/news/x"]
    led = nl.replay(STORY, rows)
    assert len(led["facts"]["gov-pi-accessed"]["evidence"]) == 1
    # A syndicator's own story, without the CP credit, is not CP.
    c = nf.store_item(conn, SOURCES, {"url": "https://www.thealbertan.com/local", "text": "Alberta cyber breach: a local take.",
                                      "stated_at": "2026-12-17T18:00:00Z"}, now="2026-12-17T19:00:00Z")
    assert nf.load_items(conn)[-1]["id"] == c[1] and nf.load_items(conn)[-1]["tier"] == "D"


def test_a_changed_official_page_is_a_new_item_and_an_unchanged_one_is_not(tmp_path):
    conn = nf.connect(tmp_path / "news.db")
    item = {"url": "https://www.alberta.ca/cybersecurity-incident", "source_id": "alberta-incident-page",
            "text": "The information may include names.", "stated_at": "2026-12-18T00:00:00Z"}
    assert nf.store_item(conn, SOURCES, item, now="2026-12-18T00:00:00Z")[0] == "new"
    assert nf.store_item(conn, SOURCES, item, now="2026-12-19T00:00:00Z")[0] == "same"
    edited = dict(item, text="The information includes names and banking details.")
    assert nf.store_item(conn, SOURCES, edited, now="2026-12-20T00:00:00Z")[0] == "new"
    assert len(nf.load_items(conn)) == 2


def test_the_keyword_matcher_agrees_with_the_hand_labels():
    report = nl.compare_labels(STORY, _items())
    assert report["disagreements"] == []
    assert report["precision"] == 1.0 and report["recall"] == 1.0


def test_an_excluded_sentence_does_not_match():
    text = "Alberta cyber breach: the government will not ask for your social insurance number."
    assert "cat-sin" not in nl.match_facts(STORY, text)


@pytest.mark.parametrize("claim", ["26 Azure storage accounts", "415 gigabytes from Azure"])
def test_the_storage_claim_matches_as_news_sites_word_it(claim):
    assert "claim-azure-storage" in nl.match_facts(STORY, f"Azur says it took {claim} from Alberta.")


def test_a_relevant_item_that_matches_no_fact_is_listed_not_dropped():
    led = nl.replay(STORY, _items())
    assert [i["id"] for i in led["unmatched"]] == ["deepdive-1"]


def test_an_unrelated_item_is_not_attached_to_the_story():
    led = nl.replay(STORY, _items())
    attached = {e["item_id"] for f in led["facts"].values() for e in f["evidence"]}
    assert "ns-cbc" not in attached
    assert "ns-cbc" not in [i["id"] for i in led["unmatched"] + led["leads"]]


def test_an_unknown_domain_is_tier_d():
    assert nl.source_for_url(SOURCES, "https://some-new-blog.example/post") == ("unknown", "D")
    assert nl.source_for_url(SOURCES, "https://www.cbc.ca/news/x") == ("cbc", "B")
    assert nl.source_for_url(SOURCES, "https://archyde.com/x") == ("aggregators", "D")


def test_robots_disallow_blocks_a_fetch():
    robots = "User-agent: *\nAllow: /\n\nUser-agent: news-digest\nDisallow: /\n"
    assert not nf.robots_allows(robots, "news-digest/0.1 (personal, non-commercial)", "https://x.example/a")
    assert nf.robots_allows(robots, "other-agent/1.0", "https://x.example/a")


def test_manual_and_listed_only_sources_are_never_fetched():
    fetched = {s["id"] for s in nf.fetchable(SOURCES)}
    for sid in ("glubish-x", "national-observer", "breachsense", "aggregators"):
        assert sid not in fetched
    assert {"alberta-news", "alberta-incident-page", "ransomware-live"} <= fetched


def test_the_digest_shows_changes_contradictions_questions_and_cites_sources():
    led = nl.replay(STORY, _items())
    old = nd.state_at(STORY, _items(), "2026-12-16T00:00:00Z")
    md = nd.render(STORY, led, old, since="2026-12-16T00:00:00Z", now="2026-12-18T12:00:00Z")
    for heading in ("What changed since", "Contradictions", "Status", "Open questions", "Unmatched"):
        assert f"### {heading}" in md
    changed = md.split("### What changed since")[1].split("###")[0]
    assert "rl-1" not in changed and "Wildfire" not in changed  # before `since`
    assert "UNKNOWN → REPORTED" in changed
    # every change line carries a link
    lines = [ln for ln in changed.splitlines() if ln.startswith("- ")]
    assert lines and all("](" in ln for ln in lines)
    contra = md.split("### Contradictions")[1].split("###")[0]
    assert "no evidence" in contra and "personal information" in contra
    assert "CONFIRMED (may include)" in md
    questions = md.split("### Open questions")[1].split("###")[0]
    assert "How many people are affected?" in questions and "partial" in questions.lower()


def test_db_items_round_trip_through_the_ledger(tmp_path):
    conn = nf.connect(tmp_path / "news.db")
    for it in _items():
        nf.store_item(conn, SOURCES, {k: it[k] for k in ("url", "text", "stated_at", "source_id")},
                      now=it["stated_at"])
    rows = nf.load_items(conn)
    assert len(rows) == len(_items())
    assert nl.replay(STORY, rows)["facts"]["gov-no-evidence"]["status"] == "CONTRADICTED"
    assert isinstance(conn, sqlite3.Connection)


# --- found by the live dry run, 2026-12-18 ---

def _one(id_, source, at, text):
    src = SOURCES["by_id"][source]
    return {"id": id_, "source_id": source, "source_name": src["name"], "tier": src["tier"],
            "url": f"manual:{id_}", "stated_at": at, "seen_at": at, "title": "", "text": text}


def test_an_item_from_before_the_story_began_is_ignored():
    old = _one("old", "oipc-ab", "2026-12-07T00:00:00Z",
               "An Alberta privacy decision on a genetics breach: personal information was accessed.")
    led = nl.replay(STORY, [old])
    assert led["facts"]["gov-pi-accessed"]["status"] == "UNKNOWN"
    assert led["unmatched"] == [] and led["contradictions"] == []


def test_a_fact_no_source_stated_is_not_contradicted():
    led = nl.replay(STORY, [i for i in _items() if i["id"] != "gov-dec14"])
    assert led["facts"]["gov-no-evidence"]["status"] == "UNKNOWN"
    assert led["contradictions"] == []


def test_an_undated_item_takes_its_fetch_time_as_first_seen():
    it = dict(_one("page", "alberta-incident-page", None,
                   "Alberta cybersecurity incident: someone released information online."),
              seen_at="2026-12-18T06:00:00Z")
    assert nl.replay(STORY, [it])["facts"]["claim-released"]["first_seen"]["CONFIRMED"] == "2026-12-18T06:00:00Z"


def test_dry_run_false_matches_stay_fixed():
    hits = nl.match_facts(STORY, "Alberta breach: the data included provincial health-care numbers.")
    assert "cat-health-numbers" in hits
    assert "systems-offline" not in nl.match_facts(STORY, "Last week, New Brunswick reported some of its sites were offline.")
    assert "oipc-investigation" not in nl.match_facts(
        STORY, "The OIPC said it got an email from the department that it was investigating allegations of a breach.")
    assert "oipc-investigation" in nl.match_facts(STORY, "The privacy commissioner has opened an investigation.")
    assert "credit-monitoring" not in nl.match_facts(STORY, "The opposition is calling on the province to offer credit monitoring.")


def test_an_index_link_takes_the_date_printed_beside_it():
    # alberta.ca release pages carry no date; the newsroom index prints it
    # beside each link (live dry run, 2026-12-20).
    index = ('<li><div class="goa-date">Dec 18, 2026</div><a href="/announcements.cfm?xID=1">Santa wants you home safe</a></li>'
             '<li><div class="goa-date">Dec 17, 2026</div><a href="/announcements.cfm?xID=2">Update on the Alberta cybersecurity breach</a></li>')
    pages = {"https://www.alberta.ca/news": index,
             "https://www.alberta.ca/announcements.cfm?xID=2": "<p>Alberta breach: data released online.</p>"}

    class Fake:
        def get(self, url, sid):
            return pages.get(url)

        def log(self, *a):
            pass

    src = SOURCES["by_id"]["alberta-news"]
    items = list(nf.fetch_source(src, Fake(), [STORY]))
    assert [(i["url"][-5:], i["stated_at"], i["stated_at_basis"]) for i in items] == \
        [("xID=2", "2026-12-17T00:00:00Z", "index")]


def test_the_350000_estimate_answers_how_many_are_affected():
    # Sentences from the Dec 19 alberta.ca release, CBC and Global (live dry run,
    # 2026-12-20); none matched a fact, so "How many people are affected?" stayed open.
    for s in ("Alberta cybersecurity incident. It is estimated that approximately 350,000 individuals could be impacted, although this number may increase or decrease.",
              "The province estimates about 350,000 people may be affected by the recent cyberattack on Alberta government systems.",
              "Approximately 350K people impacted by cyberattack on Alberta government"):
        assert "affected-count" in nl.match_facts(STORY, s), s
    assert "affected-count" not in nl.match_facts(
        STORY, "Alberta breach. More than 4,600 people and organizations had been affected by a breach of Global Affairs' system.")
    it = dict(_items("ab-release-dec17")[-1], id="ab-release-dec19", stated_at="2026-12-19T18:00:00Z",
              seen_at="2026-12-19T18:00:00Z", url="https://www.alberta.ca/announcements.cfm?xID=983219",
              text="Alberta cybersecurity incident: it is estimated that approximately 350,000 individuals could be impacted.")
    led = nl.replay(STORY, _items() + [it])
    assert led["facts"]["affected-count"]["status"] == "CONFIRMED"
    md = nd.render(STORY, led, {}, now="2026-12-20T12:00:00Z")
    q = [ln for ln in md.split("### Open questions")[1].split("###")[0].splitlines() if "How many people" in ln]
    assert q and "answered" in q[0] and "350,000" in q[0]


# --- /code-review medium on the branch, 2026-12-20 ---

BREACH = "Alberta cyber breach: officials say government data was leaked."


def test_a_tier_upgrade_moves_the_url_to_the_stronger_copy(tmp_path):
    conn = nf.connect(tmp_path / "news.db")
    nf.store_item(conn, SOURCES, {"url": "https://randomblog.example/x", "text": BREACH}, now="2026-12-17T00:00:00Z")
    nf.store_item(conn, SOURCES, {"url": "https://www.cbc.ca/news/x", "source_id": "cbc", "text": BREACH},
                  now="2026-12-19T00:00:00Z")
    row = nf.load_items(conn)[0]
    assert (row["source_id"], row["tier"], row["url"]) == ("cbc", "B", "https://www.cbc.ca/news/x")
    assert row["also_at"] == ["https://randomblog.example/x"]


def test_a_status_change_from_a_tier_upgrade_shows_as_changed(tmp_path):
    conn = nf.connect(tmp_path / "news.db")
    nf.store_item(conn, SOURCES, {"url": "https://randomblog.example/x", "text": BREACH,
                                  "stated_at": "2026-12-17T00:00:00Z"}, now="2026-12-17T00:00:00Z")
    nf.store_item(conn, SOURCES, {"url": "https://www.cbc.ca/news/x", "source_id": "cbc", "text": BREACH},
                  now="2026-12-19T00:00:00Z")
    items = nf.load_items(conn, SOURCES)
    old = nd.state_at(STORY, items, "2026-12-18T00:00:00Z")
    md = nd.render(STORY, nl.replay(STORY, items), old, since="2026-12-18T00:00:00Z", now="2026-12-19T01:00:00Z")
    assert "UNKNOWN → REPORTED" in md.split("### What changed since")[1].split("###")[0]


def test_a_second_digest_on_one_day_keeps_the_first(tmp_path):
    db, out = tmp_path / "news.db", tmp_path / "digests"
    conn = nf.connect(db)
    nf.store_item(conn, SOURCES, {"url": "https://www.cbc.ca/news/x", "source_id": "cbc", "text": BREACH})
    conn.close()
    for _ in range(2):
        assert nd.main(["--db", str(db), "--out", str(out)]) == 0
    files = list(out.glob("*.md"))
    assert len(files) == 1 and files[0].read_text().count("# News digest") == 2


class FakeHTTP:
    """Stands in for Fetcher in run(): serves pages by URL, records the log."""

    def __init__(self, pages):
        self.pages, self.logged = pages, []
        self.log = lambda *a: None

    def get(self, url, sid):
        body = self.pages.get(url)
        if isinstance(body, Exception):
            raise body
        return body


def _reg(*srcs):
    return {"user_agent": "kd-test/0", "delay_s": 5, "source": list(srcs), "by_id": {s["id"]: s for s in srcs}}


def test_one_bad_source_does_not_stop_the_run(tmp_path):
    conn = nf.connect(tmp_path / "news.db")
    reg = _reg({"id": "rl", "tier": "C", "fetch": "ransomware_live", "url": "https://api.example/rl"},
               {"id": "pg", "tier": "A", "fetch": "page", "url": "https://gov.example/p"})
    http = FakeHTTP({"https://api.example/rl": "<html>error</html>", "https://gov.example/p": f"<p>{BREACH}</p>"})
    run_at, counts = nf.run(conn, reg, [STORY], fetcher=http)
    assert counts["pg"]["new"] == 1
    logged = conn.execute("SELECT source_id, result FROM fetch_log").fetchall()
    assert ("rl", "parse-error") in [tuple(r) for r in logged]


def test_requests_to_one_host_are_spaced_across_sources(tmp_path, monkeypatch):
    conn = nf.connect(tmp_path / "news.db")
    reg = _reg({"id": "p1", "tier": "A", "fetch": "page", "url": "https://gov.example/a"},
               {"id": "p2", "tier": "A", "fetch": "page", "url": "https://gov.example/b"})
    raw_calls, sleeps = [], []
    monkeypatch.setattr(nf.Fetcher, "_raw", lambda self, url: raw_calls.append(url) or f"<p>{BREACH} {url}</p>")
    monkeypatch.setattr(nf.time, "sleep", sleeps.append)
    nf.run(conn, reg, [STORY])
    assert raw_calls.count("https://gov.example/robots.txt") == 1
    assert sleeps and sleeps[-1] > 4


def test_a_robots_txt_server_error_blocks_the_host(monkeypatch):
    import urllib.error

    def raw(self, url):
        if url.endswith("/robots.txt"):
            raise urllib.error.HTTPError(url, 503, "down", {}, None)
        return "<p>page</p>"
    monkeypatch.setattr(nf.Fetcher, "_raw", raw)
    log = []
    assert nf.Fetcher(_reg(), lambda *a: log.append(a)).get("https://news.example/x", "s") is None
    monkeypatch.setattr(nf.Fetcher, "_raw", lambda self, url: (_ for _ in ()).throw(
        urllib.error.HTTPError(url, 404, "nf", {}, None)) if url.endswith("/robots.txt") else "<p>page</p>")
    assert nf.Fetcher(_reg(), lambda *a: None).get("https://news.example/x", "s") == "<p>page</p>"


def test_a_claim_repeated_after_the_official_reversal_is_contradicted():
    official = _one("gov", "glubish-x", "2026-12-16T20:00:00Z",
                    "Alberta cybersecurity incident: some personal information of Albertans was accessed.")
    late = _one("late", "cbc", "2026-12-17T10:00:00Z",
                "Alberta breach: officials earlier said there was no evidence Albertans' information was breached.")
    led = nl.replay(STORY, [official, late])
    assert led["facts"]["gov-no-evidence"]["status"] == "CONTRADICTED"
    assert [c["fact"] for c in led["contradictions"]] == ["gov-no-evidence"]


def test_words_that_start_like_a_month_are_not_dates():
    assert nf.page_date("<p>Ministerial Decision 3, 2026</p>") == (None, "seen")
    assert nf.page_date("<p>Mayor 5, 2026</p>") == (None, "seen")
    assert nf.page_date("<p>Feb 30, 2026</p>") == (None, "seen")
    assert nf.page_date("<p>December 17, 2026</p>")[0] == "2026-12-17T00:00:00Z"
    assert nf.page_date("<p>Sept. 5, 2026</p>")[0] == "2026-09-05T00:00:00Z"


def test_an_atom_entry_takes_its_alternate_link():
    xml = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>t</title>'
           '<link rel="alternate" href="https://blog.example/post"/>'
           '<link rel="self" href="https://blog.example/feeds/posts/default/123"/></entry></feed>')
    assert nf.parse_feed(xml)[0]["link"] == "https://blog.example/post"


def _index_fetch(index, pages, known=()):
    got = []

    class Fake:
        def get(self, url, sid):
            got.append(url)
            return pages.get(url) if url != "https://www.alberta.ca/news" else index

        def log(self, *a):
            pass
    items = list(nf.fetch_source(SOURCES["by_id"]["alberta-news"], Fake(), [STORY], known=set(known)))
    return items, got


def test_an_official_headline_without_alberta_in_it_is_still_fetched():
    index = '<li><a href="/announcements.cfm?xID=3">Update on government cybersecurity incident</a></li>' \
            '<li><a href="/announcements.cfm?xID=4">Santa wants you home safe</a></li>'
    items, got = _index_fetch(index, {"https://www.alberta.ca/announcements.cfm?xID=3": f"<p>{BREACH}</p>"})
    assert [i["url"][-5:] for i in items] == ["xID=3"]


def test_a_link_already_stored_is_not_fetched_again():
    index = '<li><a href="/announcements.cfm?xID=2">Update on the Alberta cybersecurity breach</a></li>'
    url = "https://www.alberta.ca/announcements.cfm?xID=2"
    items, got = _index_fetch(index, {url: f"<p>{BREACH}</p>"}, known=[url])
    assert items == [] and url not in got


def test_an_ordinary_official_headline_is_not_fetched():
    # Live run, 2026-12-21: with "any relevance group" every alberta.ca release passed on "Alberta".
    index = '<li><a href="/announcements.cfm?xID=5">Alberta invests in rural roads</a></li>'
    items, got = _index_fetch(index, {"https://www.alberta.ca/announcements.cfm?xID=5": "<p>Roads.</p>"})
    assert items == [] and len(got) == 1


# --- first scheduled run, 2026-12-24 ---

def _feed_fetch(sid, page):
    url, logged = "https://news.example/a", []
    feed = f"<rss><channel><item><title>Alberta government cyberattack</title><link>{url}</link>" \
           "<description>Alberta cyberattack: people to be contacted soon.</description></item></channel></rss>"
    http = FakeHTTP({SOURCES["by_id"][sid]["url"]: feed, url: page})
    http.log = lambda *a: logged.append(a[0])
    (item,) = nf.fetch_source(SOURCES["by_id"][sid], http, [STORY])
    return item["text"], logged


COMMENT = "Will hundreds of thousands of Albertans hear about the Alberta cyberattack?"
TEASER = "Alberta data has been leaked online in a massive cyberattack."
STORY_P = "<p>About 350,000 people are affected by the Alberta cyberattack.</p>"


@pytest.mark.parametrize("sid, page", [
    ("global", f'<div id="menuComments"><p>{COMMENT}</p></div>'
               f'<article class="l-article__text js-story-text" aria-label="Article text">{STORY_P}</article>'
               f'<article class="sidebar-widget__card"><p>{TEASER}</p></article>'),
    ("citynews-edmonton", f"<article>\n{STORY_P}</article><section class=\"top-stories\"><p>{TEASER}</p></section>"),
])
def test_comments_and_other_stories_teasers_are_not_the_outlets_reporting(sid, page):
    # Global's reader comments and CityNews's "Top Stories" were stored as article text, and matched facts.
    assert nl.match_facts(STORY, COMMENT) and nl.match_facts(STORY, TEASER)
    text, _ = _feed_fetch(sid, page)
    assert set(nl.match_facts(STORY, text)) == {"affected-count"}


def test_a_page_without_its_article_element_keeps_the_feed_summary_and_says_so():
    text, logged = _feed_fetch("global", f'<article class="sidebar-widget__card"><p>{TEASER}</p></article>')
    assert text == "Alberta cyberattack: people to be contacted soon." and "no-article" in logged


def test_an_older_article_found_late_is_not_a_change():
    # CityNews's Dec 16 article, first fetched Dec 24, showed "CLAIMED -> REPORTED" for a fact confirmed on Dec 17.
    since = "2026-12-23T00:00:00Z"
    late = dict(_one("late", "citynews-edmonton", "2026-12-16T22:46:00Z",
                     "Alberta government cyberattack: some personal information of Albertans was accessed."),
                seen_at="2026-12-24T13:00:00Z")
    items = _items() + [late]
    led = nl.replay(STORY, items)
    assert any(e["item_id"] == "late" for e in led["facts"]["gov-pi-accessed"]["evidence"])
    md = nd.render(STORY, led, nd.state_at(STORY, items, since), since=since)
    assert md.split("### What changed since")[1].split("###")[0].splitlines()[1:] == ["- Nothing new.", ""]


def test_a_contradiction_already_on_record_is_not_marked_new_when_an_earlier_release_turns_up():
    since = "2026-12-23T00:00:00Z"
    late = dict(_one("late", "alberta-news", "2026-12-16T10:00:00Z",
                     "Alberta government cyberattack: some personal information of Albertans was accessed."),
                seen_at="2026-12-24T13:00:00Z")
    items = _items() + [late]
    led = nl.replay(STORY, items)
    assert [c["item_id"] for c in led["contradictions"]] == ["late"]
    assert "**NEW**" not in nd.render(STORY, led, nd.state_at(STORY, items, since), since=since)
    assert "**NEW**" in nd.render(STORY, led, {})
