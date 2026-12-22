import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import lesswrong_episode as lw

A, B, CITED = "A" * 17, "B" * 17, "C" * 17


def item(title, date, notes):
    return f"<item><title>{title}</title><pubDate>{date}</pubDate><description><![CDATA[{notes}]]></description></item>"


FEED = "<rss><channel>" + "".join([
    item("“Don’t Panic” by Zoëy Q", "Sat, 12 Dec 2026 10:00:00 GMT",
         f'See <a href="https://www.lesswrong.com/posts/{CITED}/cited">this</a>. <b>Source:</b><br/> '
         f"<a href='https://www.lesswrong.com/posts/{A}/dont-panic'>link</a> <img alt='Chart. Source: AIFP'/>"
         f'<a href="https://www.lesswrong.com/posts/{CITED}/cited">more</a>'),
    item('"Panic Later" by agg', "Sun, 20 Dec 2026 10:00:00 GMT",
         f'Source: <a href="https://www.lesswrong.com/posts/{B}/panic-later">link</a>'),
    item('"Old One" by x', "Sat, 01 Oct 2022 10:00:00 GMT", f"https://www.lesswrong.com/posts/{CITED}/cited"),
]) + "</channel></rss>"
POST = "# Don't Panic\n\nTop Comments Index\n---\n\nBody.\n\n### Navigation\n\nstill the post\n\nTop Comments Index\n------------------\n\n### Comment by [x](/users/x)\n\n### Navigation\n\n* home\n"


class Fake:
    def __init__(self, post=POST):
        self.post, self.urls = post, []

    def get(self, url, source_id):
        self.urls.append(url)
        if url.startswith(lw.SEARCH.format("")):
            return f"## Posts\n\n- [Old One](/api/post/{CITED}) - author: x\n\n## Users\n\n- [y](/users/y)\n"
        return FEED if url == lw.FEED else self.post


def test_episode_links_to_its_own_post_not_one_it_cites():
    eps = lw.episodes(FEED)
    assert [e["id"] for e in eps] == [B, A, None]  # newest first; no "Source:" means no link


def test_find_ignores_quotes_accents_case_and_word_order():
    eps = lw.episodes(FEED)
    assert [e["id"] for e in lw.find(eps, "zoey don't PANIC")] == [A]
    assert [e["id"] for e in lw.find(eps, "panic")] == [B, A]
    assert [e["id"] for e in lw.find(eps, A)] == [A]
    assert lw.find(eps, "???") == []


def test_one_match_saves_the_post_without_comments(tmp_path, capsys):
    f = Fake()
    lw.main(["dont", "panic"], f, tmp_path)
    assert f.urls[-1].endswith(A)
    assert (tmp_path / f"{A}.txt").read_text() == "# Don't Panic\n\nTop Comments Index\n---\n\nBody.\n\n### Navigation\n\nstill the post\n"
    assert str(tmp_path / f"{A}.txt") in capsys.readouterr().out


def test_several_matches_are_listed_and_nothing_is_fetched(tmp_path, capsys):
    f = Fake()
    lw.main(["panic"], f, tmp_path)
    assert f.urls == [lw.FEED] and not list(tmp_path.iterdir())
    assert A in capsys.readouterr().out


def test_an_id_or_link_works_for_a_post_the_podcast_lacks(tmp_path):
    for query in (CITED, f"https://www.lesswrong.com/posts/{CITED}/cited?x=1"):
        f = Fake()
        lw.main([query], f, tmp_path)
        assert f.urls[-1].endswith(CITED) and (tmp_path / f"{CITED}.txt").exists()
    assert lw.find(lw.episodes(FEED), "misrepresentation") == []  # 17 letters, but a word


def test_a_wrong_link_in_the_feed_is_flagged(tmp_path, capsys):
    lw.main(["dont", "panic"], Fake(), tmp_path)
    assert "WARNING" not in capsys.readouterr().out
    lw.main(["dont", "panic"], Fake(POST.replace("# Don't Panic", "# Feedbackloop-first Rationality")), tmp_path)
    out = capsys.readouterr().out
    assert "WARNING" in out and f"/api/post/{CITED}" in out


def test_no_link_and_no_match_fall_back_to_lesswrong_search(tmp_path):
    for query in ("old one", "nothing here"):
        with pytest.raises(SystemExit) as e:
            lw.main([query], Fake(), tmp_path)
        assert f"/api/post/{CITED}" in str(e.value) and "/users/" not in str(e.value)


def test_search_uses_the_post_title_only():
    f = Fake()
    lw.search(f, "[Linkpost] “Say “hi” now” by Zoëy Q")
    lw.search(f, "plain words")
    assert f.urls == [lw.SEARCH.format("Say+%E2%80%9Chi%E2%80%9D+now"), lw.SEARCH.format("plain+words")]


@pytest.mark.parametrize("args,post,error", [
    (["old", "one"], POST, SystemExit),      # no post link
    (["nothing", "here"], POST, SystemExit),
    (["dont", "panic"], None, SystemExit),   # post unreachable
    (["dont", "panic"], "# T\n\nBody.\n", ValueError),  # layout changed: don't guess where the post ends
])
def test_failures_are_loud_and_save_nothing(tmp_path, args, post, error):
    with pytest.raises(error):
        lw.main(args, Fake(post), tmp_path)
    assert not list(tmp_path.iterdir())
