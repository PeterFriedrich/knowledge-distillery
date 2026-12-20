"""Layout around archived items (tools/todo_archive.py, T-24).

Both TODO.md layouts are live: items packed line after line, and items with a
blank line between them (tax-viz). Closing an item must leave exactly one blank
line wherever there was one, in either layout.
"""

import datetime
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import todo_archive  # noqa: E402


def _archive(tmp_path, monkeypatch, work):
    (tmp_path / "docs").mkdir()
    todo = tmp_path / "TODO.md"
    todo.write_text(f"# TODO\n\n## Open work\n\n{work}\n## Done\n", encoding="utf-8")
    monkeypatch.setattr(todo_archive, "TODO", todo)
    monkeypatch.setattr(todo_archive, "ARCHIVE", tmp_path / "docs" / "TODO_archive.md")
    assert todo_archive.main() == 0
    text = todo.read_text(encoding="utf-8")
    return text[text.index("## Open work"):text.index("## Done")]


def test_closing_the_last_item_of_a_group_keeps_the_blank_before_the_next_heading(
        tmp_path, monkeypatch):
    body = _archive(tmp_path, monkeypatch,
                    "### A\n\n- [ ] keep a\n- [x] close a\n\n### B\n\n- [ ] keep b\n")
    assert "- [ ] keep a\n\n### B\n" in body


def test_closing_a_blank_separated_item_leaves_one_blank_not_two(tmp_path, monkeypatch):
    body = _archive(tmp_path, monkeypatch,
                    "### A\n\n- [ ] one\n\n- [x] two\n  detail\n\n- [ ] three\n\n"
                    "- [x] last\n\n### B\n\n- [ ] keep b\n")
    assert "- [ ] one\n\n- [ ] three\n\n### B\n" in body


# done_marker (2026-12-05, edmonton-civic-map). With no DONE/SHIPPED marker it
# took the first bare date in the item's head: the title's date, or the open
# date. Either one in `## Done` reads as the close date.
def test_an_unmarked_item_gets_the_archive_date_not_a_date_from_its_text():
    block = ["- [x] **T-99. Re-check the ward report filed 2026-11-13**, closed with the answer.",
             "  (opened 2026-11-20, S07.) Detail."]
    assert todo_archive.done_marker(block, "2026-12-08") == "archived 2026-12-08"


def test_a_marked_item_keeps_its_close_date():
    block = ["- [x] **T-5. Fix the loader.** (opened 2026-11-01) DONE 2026-11-30, PR #9."]
    assert todo_archive.done_marker(block, "2026-12-08") == "DONE 2026-11-30"


def test_the_done_line_of_an_unmarked_item_says_archived(tmp_path, monkeypatch):
    _archive(tmp_path, monkeypatch,
             "- [x] **T-99. Re-check the ward report filed 2026-11-13**\n"
             "  (opened 2026-11-20)\n- [ ] keep\n")
    done = (tmp_path / "TODO.md").read_text(encoding="utf-8").split("## Done")[1]
    line = next(l for l in done.splitlines() if l.startswith("- [x] **T-99."))
    today = datetime.date.today().isoformat()
    assert line.split("** — ")[1].startswith(f"archived {today} ")
