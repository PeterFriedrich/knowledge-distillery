"""Tests for src/build_epub.py. The identity check against tutoring-sources' own
builder on real Nelson pages is tools/verify_textbook_port.py (local only)."""

import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

import pymupdf  # noqa: requirements (requirements-nodeps.txt)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import build_epub as be  # noqa: E402

OUTLINE = ["# book: table of contents", "",
           "- Part I — p0001–p0005 [1–5]",
           "  - Chapter 1. Start — p0002–p0004 [2–4]",
           "    - Faults — p0002–p0002 [2–2]",
           "      - Disks — p0003–p0003 [3–3]",
           "    - Load — p0004–p0004 [4–4]",
           "  - Chapter 2. Next — p0005–p0005 [5–5]"]

NELSON = ["## Unit 5 Cells — p0010–p0020 [15–25]",
          "- *Are You Ready?* — p0011–p0012 [16–17]",
          "  - Inquiry p0012 · Skills p0014",
          "### Chapter 9 Cells — p0013–p0020 [18–25]",
          "## Unit 6 Next — p0021–p0030 [26–35]"]


def test_outline_heading_takes_only_its_deeper_entries_with_relative_levels():
    start, block = be.toc_block(OUTLINE, "Chapter 1.")
    assert start == 3 and block == OUTLINE[3:7]
    assert be.toc_nav(block, 2, 4) == [(0, "Chapter 1. Start", 2), (1, "Faults", 2),
                                       (2, "Disks", 3), (1, "Load", 4)]


def test_first_drops_earlier_entries_but_keeps_the_heading_at_first():
    _, block = be.toc_block(OUTLINE, "Chapter 1.")
    assert be.toc_nav(block, 3, 4) == [(0, "Chapter 1. Start", 3), (2, "Disks", 3), (1, "Load", 4)]


def test_nelson_heading_block_and_dotted_entries_unchanged():
    start, block = be.toc_block(NELSON, "Unit 5")
    assert start == 0 and block == NELSON[:4]
    assert be.toc_nav(block, 10, 13) == [(0, "Unit 5 Cells", 10), (2, "Are You Ready?", 11),
                                         (3, "Inquiry", 12), (1, "Chapter 9 Cells", 13)]


def test_line_break_hyphen_u2010_joins_known_words_only():
    rows = [("soft‐", "soft‐", 100), ("ware and half‐", "ware and half‐", 100), ("cell", "cell", 100)]
    assert be.join_rows(rows, 100, Counter(software=1)) == "software and half‐cell"


def test_body_font_is_the_profiles_else_the_commonest_family(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "body text " * 20, fontname="tiro", fontsize=10.5)
    page.insert_text((72, 200), "Heading", fontname="helv", fontsize=18)
    assert be.body_font(doc, [1], None) == ("Times", 10.0)
    assert be.body_font(doc, [1], be.ex.load_profile("nelson_chem12")) == ("Minion", 10)


def _book(tmp_path):
    doc = pymupdf.open()
    for i in range(5):
        doc.new_page().insert_text((72, 72), f"Words on page {i + 1}.", fontsize=11)
    doc.set_page_labels([{"startpage": 0, "prefix": "", "style": "D", "firstpagenum": 1}])
    doc.save(tmp_path / "b.pdf")
    toc = tmp_path / "home/index/book/toc.md"
    toc.parent.mkdir(parents=True)
    toc.write_text("\n".join(OUTLINE) + "\n", encoding="utf-8")


def _build(tmp_path, *opts):
    return subprocess.run([sys.executable, "-I", str(ROOT / "src/build_epub.py"), str(tmp_path / "b.pdf"),
                           "book", "Chapter 1.", str(tmp_path / "b.epub"), "--home", str(tmp_path / "home"),
                           *opts], capture_output=True, text=True)


def test_cli_builds_the_chapter_from_first_with_page_labels(tmp_path):
    _book(tmp_path)
    r = _build(tmp_path, "--first", "3")
    assert r.returncode == 0, r.stderr
    z = zipfile.ZipFile(tmp_path / "b.epub")
    assert z.namelist()[0] == "mimetype"
    assert sorted(n for n in z.namelist() if n.startswith("OEBPS/p0")) == ["OEBPS/p0003.xhtml", "OEBPS/p0004.xhtml"]
    page = z.read("OEBPS/p0003.xhtml").decode()
    assert "<title>Page 3</title>" in page and "Words on page 3." in page
    assert "no --profile: body text taken as" in r.stderr


def test_cli_refuses_an_empty_page_range(tmp_path):
    _book(tmp_path)
    r = _build(tmp_path, "--first", "4", "--last", "3")
    assert r.returncode != 0 and "no pages" in r.stderr
    assert not (tmp_path / "b.epub").exists()


def _uid(tmp_path, *opts):
    assert _build(tmp_path, *opts).returncode == 0
    opf = zipfile.ZipFile(tmp_path / "b.epub").read("OEBPS/content.opf").decode()
    return opf.split("urn:uuid:")[1].split("<")[0]


def test_partial_builds_of_one_chapter_get_distinct_identifiers(tmp_path):
    _book(tmp_path)
    assert _uid(tmp_path, "--last", "3") == _uid(tmp_path, "--last", "3")
    assert _uid(tmp_path, "--last", "3") != _uid(tmp_path, "--first", "4")


def test_last_zero_is_not_ignored(tmp_path):
    _book(tmp_path)
    r = _build(tmp_path, "--last", "0")
    assert r.returncode != 0 and "no pages" in r.stderr


def test_pages_outside_the_pdf_fail_with_a_message(tmp_path):
    _book(tmp_path)
    r = _build(tmp_path, "--extra", "9")
    assert r.returncode != 0 and "outside" in r.stderr and "Traceback" not in r.stderr


def test_heading_line_without_a_page_range_fails_with_a_message(tmp_path):
    _book(tmp_path)
    toc = tmp_path / "home/index/book/toc.md"
    toc.write_text(toc.read_text().replace("- Chapter 1. Start — p0002–p0004 [2–4]", "- Chapter 1. Start"))
    r = _build(tmp_path)
    assert r.returncode != 0 and "no pNNNN–pNNNN" in r.stderr and "Traceback" not in r.stderr


def test_page_labels_with_markup_characters_are_escaped(tmp_path):
    import xml.etree.ElementTree as ET
    _book(tmp_path)
    doc = pymupdf.open(tmp_path / "b.pdf")
    doc.set_page_labels([{"startpage": 0, "prefix": 'x"/><b>&', "style": "D", "firstpagenum": 1}])
    doc.saveIncr()
    assert _build(tmp_path, "--first", "3", "--last", "3").returncode == 0
    z = zipfile.ZipFile(tmp_path / "b.epub")
    for name in ("OEBPS/p0003.xhtml", "OEBPS/o0003.xhtml"):
        root = ET.fromstring(z.read(name).replace(b"<!DOCTYPE html>", b""))  # raises on broken markup
        assert 'x"/><b>&3' in "".join(root.itertext()) + "".join(e.get("alt", "") for e in root.iter())


def test_vector_arrow_placeholder_resolves_in_epub_html():
    s = {"text": "v" + be.ex.VEC, "flags": 0}
    assert be.span_html(s, "") == "v⃗"


def _page_html(draw):
    doc = pymupdf.open()
    draw(doc.new_page())
    doc = pymupdf.open("pdf", doc.tobytes())
    return be.page_items(be.Book(doc, [1], None, []), 1, {})[1]


def test_text_under_an_opacity_0_fill_is_kept_and_under_an_opaque_fill_dropped():
    def draw(p):
        p.insert_text((72, 100), "Under a clear box.", fontsize=11)
        p.draw_rect(pymupdf.Rect(60, 85, 300, 110), color=None, fill=(1, 1, 1), fill_opacity=0)
        p.insert_text((72, 200), "Under a white box.", fontsize=11)
        p.draw_rect(pymupdf.Rect(60, 185, 300, 210), color=None, fill=(1, 1, 1))
    h = _page_html(draw)
    assert "Under a clear box." in h and "Under a white box." not in h


def test_a_row_repeating_the_previous_row_is_kept():
    # Nelson's structure diagrams repeat atom labels row after row; each is real text.
    def draw(p):
        for y in (300, 330, 360):
            p.insert_text((72, y), "CH3", fontsize=11)
        p.insert_text((300, 500), "GO www.science.nelson.com", fontsize=11)
        p.insert_text((300, 600), "GO www.science.nelson.com", fontsize=11)
    h = _page_html(draw)
    assert h.count("CH3") == 3 and h.count("GO www.science.nelson.com") == 2, h
