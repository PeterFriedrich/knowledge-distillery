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
