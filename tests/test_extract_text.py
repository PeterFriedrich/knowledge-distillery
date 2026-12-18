"""Tests for src/extract_text.py. The byte-identity check against real books is
tools/verify_textbook_port.py (local only: the PDFs can't go in CI)."""

import subprocess
import sys
from pathlib import Path

import pymupdf  # noqa: requirements (requirements-nodeps.txt)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import extract_text as ex  # noqa: E402


def span(text, size=10.0, y=100.0, flags=0):
    return {"text": text, "size": size, "origin": (0.0, y), "flags": flags,
            "bbox": (0.0, y - size, 10.0, y)}


def test_small_raised_and_lowered_spans_become_marks():
    assert ex.line_text([span("10"), span("−7", size=6, y=96)]) == "10^{−7}"
    assert ex.line_text([span("CO"), span("2", size=6, y=102)]) == "CO_{2}"
    assert ex.line_text([span("plain "), span("text")]) == "plain text"


def test_profile_line_fixes_apply_only_with_the_profile():
    spans = [span("A⇌B")]
    assert ex.line_text(spans) == "A⇌B"
    assert ex.line_text(spans, ex.load_profile("nelson")) == "A⇌ B"


def _pdf(path, pages):
    doc = pymupdf.open()
    for words in pages:
        doc.new_page().insert_text((72, 72), words, fontsize=11)
    doc.save(path)


def test_cli_writes_one_file_per_page_under_out(tmp_path):
    _pdf(tmp_path / "b.pdf", ["first page words", "second page words"])
    home = tmp_path / "home"
    subprocess.run([sys.executable, "-I", str(ROOT / "src/extract_text.py"),
                    str(tmp_path / "b.pdf"), "book", "--out", str(home)],
                   check=True, capture_output=True)
    pages = sorted(p.name for p in (home / "text/book").iterdir())
    assert pages == ["p0001.txt", "p0002.txt"]
    assert (home / "text/book/p0002.txt").read_text() == "second page words\n"


def test_cli_refuses_to_run_without_out(tmp_path):
    _pdf(tmp_path / "b.pdf", ["words"])
    r = subprocess.run([sys.executable, "-I", str(ROOT / "src/extract_text.py"),
                        str(tmp_path / "b.pdf"), "book"],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode != 0 and "--out" in r.stderr
    assert not (tmp_path / "text").exists()


def _index(tmp_path, pdf, profile=None):
    cmd = [sys.executable, "-I", str(ROOT / "src/build_book_index.py"), str(pdf), "book",
           "--out", str(tmp_path / "home")] + (["--profile", profile] if profile else [])
    return subprocess.run(cmd, capture_output=True, text=True)


def test_outline_toc_ranges_and_page_labels(tmp_path):
    doc = pymupdf.open()
    for _ in range(6):
        doc.new_page()
    doc.set_toc([[1, "Part One\r", 1], [2, "Chapter 1", 2], [2, "Chapter 2", 4], [1, "Index", 6]])
    doc.set_page_labels([{"startpage": 0, "prefix": "", "style": "D", "firstpagenum": 10}])
    doc.save(tmp_path / "b.pdf")
    assert _index(tmp_path, tmp_path / "b.pdf").returncode == 0
    toc = (tmp_path / "home/index/book/toc.md").read_text().splitlines()
    assert toc[-4:] == ["- Part One — p0001–p0005 [10–14]",
                        "  - Chapter 1 — p0002–p0003 [11–12]",
                        "  - Chapter 2 — p0004–p0005 [13–14]",
                        "- Index — p0006–p0006 [15–15]"]


def test_outline_toc_reads_printed_page_from_profile_pattern(tmp_path):
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page()
    doc.set_toc([[1, "Chapter 1", 1]])
    doc.save(tmp_path / "b.pdf")
    text = tmp_path / "home/text/book"
    text.mkdir(parents=True)
    (text / "p0001.txt").write_text("12 Chapter 1\nbody\n")
    (text / "p0002.txt").write_text("The Nature of Matter 13\nbody\n")
    assert _index(tmp_path, tmp_path / "b.pdf", "nelson_chem11").returncode == 0
    assert (tmp_path / "home/index/book/toc.md").read_text().splitlines()[-1] == \
        "- Chapter 1 — p0001–p0002 [12–13]"


def test_outline_toc_marks_an_unknown_printed_page_with_a_question_mark(tmp_path):
    doc = pymupdf.open()
    for _ in range(2):
        doc.new_page()
    doc.set_toc([[1, "Cover", 1], [1, "Chapter 1", 2]])
    doc.save(tmp_path / "b.pdf")
    text = tmp_path / "home/text/book"
    text.mkdir(parents=True)
    (text / "p0001.txt").write_text("\n")
    (text / "p0002.txt").write_text("The Nature of Matter 13\nbody\n")
    assert _index(tmp_path, tmp_path / "b.pdf", "nelson_chem11").returncode == 0
    assert (tmp_path / "home/index/book/toc.md").read_text().splitlines()[-2:] == \
        ["- Cover — p0001–p0001 [?–?]", "- Chapter 1 — p0002–p0002 [13–13]"]


def test_index_without_outline_or_profile_fails_loudly(tmp_path):
    _pdf(tmp_path / "b.pdf", ["words"])
    r = _index(tmp_path, tmp_path / "b.pdf")
    assert r.returncode != 0 and "no outline" in r.stderr


def _hidden_layer_page():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "typed words", fontsize=11)
    page.insert_text((72, 100), "hidden ocr read", fontsize=11, render_mode=3)
    return doc, page


def test_invisible_text_dropped_only_when_the_profile_asks():
    doc, page = _hidden_layer_page()
    assert ex.page_text(page) == "typed words\nhidden ocr read\n"
    assert ex.page_text(page, ex.load_profile("nelson")) == "typed words\nhidden ocr read\n"
    assert ex.page_text(page, ex.load_profile("ios_scan")) == "typed words\n"


def test_invisible_skip_keeps_filled_and_stroked_text():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "filled", fontsize=11, render_mode=0)
    page.insert_text((72, 100), "outlined", fontsize=11, render_mode=1)
    assert ex.page_text(page, ex.load_profile("ios_scan")) == "filled\noutlined\n"


def test_dropped_hidden_text_is_counted_and_reported(tmp_path):
    doc, page = _hidden_layer_page()
    hidden = {}
    ex.page_text(page, ex.load_profile("ios_scan"), hidden)
    assert hidden == {"chars": len("hidden ocr read"), "mixed": 0}
    doc.save(tmp_path / "s.pdf")
    r = subprocess.run([sys.executable, "-I", str(ROOT / "src/extract_text.py"),
                        str(tmp_path / "s.pdf"), "s", "--out", str(tmp_path / "h"),
                        "--profile", "ios_scan"], check=True, capture_output=True, text=True)
    assert "hidden text dropped (page, chars): [(1, 15)]" in r.stdout


def test_a_line_mixing_drawn_and_hidden_spans_is_flagged():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "typed ", fontsize=11)
    page.insert_text((105, 72), "misread", fontsize=11, render_mode=3)
    hidden = {}
    assert ex.page_text(page, ex.load_profile("ios_scan"), hidden).strip() == "typed"
    assert hidden["mixed"] == 1


def _pi_page(base, glyph):
    """A page drawing "a" then one glyph of a font renamed to a Pi font, with
    the glyph's name in /Differences: the way Nelson's PDFs draw them."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "a", fontsize=11)
    page.insert_text((78, 72), "b", fontsize=11, fontname="tiro")
    doc = pymupdf.open("pdf", doc.tobytes())
    x = [f[0] for f in doc[0].get_fonts() if "Times" in f[3]][0]
    doc.xref_set_key(x, "BaseFont", f"/{base}")
    doc.xref_set_key(x, "Encoding", f"<< /Differences [98 /{glyph}] >>")
    unknown = ex.add_pi_tounicode(doc)
    return unknown, ex.page_text(doc[0])


def test_nelson_chem11_pi_glyphs_come_through_extraction():
    # Read from Nelson Chemistry 11's page images: p669 (rho, the vector
    # arrow over a letter), p605 (a brace drawn beside a list, no text).
    assert _pi_page("MathematicalPi-One", "H9267") == (set(), "a\u03c1\n")
    assert _pi_page("MathematicalPi-Three", "H20902") == (set(), "a\n")
    # MuPDF drops a span holding only a combining mark, so the arrow travels
    # as a placeholder and becomes U+20D7 in line_text.
    assert _pi_page("MathematicalPi-Five", "H6188") == (set(), "a\u20d7\n")


def test_nelson_chem11_drops_the_european_pi_brace():
    doc = pymupdf.open()
    x = doc.get_new_xref()
    doc.update_object(x, "<< /Type /Font /Subtype /Type1 /BaseFont /EuropeanPi-Two >>")
    ex.add_pi_tounicode(doc, ex.load_profile("nelson_chem11"))
    cmap = doc.xref_stream(int(doc.xref_get_key(x, "ToUnicode")[1].split()[0])).decode()
    assert "<01> <0020>" in cmap and f"<02> <{ord(ex.DROP):04X}>" in cmap


def test_a_small_raised_vector_arrow_is_not_a_superscript():
    assert ex.line_text([span("v", size=9), span(ex.VEC, size=6, y=96)]) == "v\u20d7"
    assert ex.UNMAPPED.search("leaked " + ex.VEC)
