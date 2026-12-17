"""Extract a PDF's text layer, one file per PDF page: <home>/text/<source_id>/p0001.txt.

Usage: .venv/bin/python -I src/extract_text.py <pdf> <source_id> --out <home> [--profile nelson]

Scans from iOS carry a hidden OCR layer that misreads handwriting:
--profile ios_scan drops it (and prints the pages that lost text).

<home> is the repo that holds the book's text (knowledge-distillery-data,
tutoring-sources). --profile names a module in src/book_profiles/ holding the
book's own glyph maps and fixes; without one, only the generic parts run.
Ported from tutoring-sources scripts/extract_text.py at 84fb2b0 (owner,
2026-12-14).
Prints pages with under 50 characters (they need OCR or are image-only) and
pages with characters it could not map.

Superscripts are written ^{...} and subscripts _{...}: "10^{−7}", "CO_{2(g)}".
A span counts as one when it is smaller than the line's main text and sits
above or below its baseline.

Known faults (Nelson Chemistry 12, 2026-12-10), so check a number against the
page image before it becomes a test:
- stacked fractions come out scrambled, numerator and denominator interleaved;
- about 1% of state subscripts land alone on the next line ("Fe^{3+}" then
  "_{(aq)}"), and a stacked ion such as IO3− can read "IO^{3−}";
- nested subscripts are flattened: ΔH_{comb(methanol)};
- a few sidebar lines next to body text are marked as scripts.
"""
import argparse
import importlib
import pathlib
import re
import sys

import pymupdf  # noqa: requirements (requirements-nodeps.txt)

DROP = ""  # stands in for a glyph that carries no text; removed on output
# MuPDF's dict output drops a span holding only a combining mark, so the
# vector arrow is mapped to U+FFFC and becomes U+20D7 (combining arrow) in
# unplace().
VEC = "\ufffc"

# Adobe Mathematical Pi glyph names. These fonts have no ToUnicode map, so a
# text extractor can't tell what they draw. Meanings were read from each
# glyph's outline in the embedded font, and checked against context in Nelson
# Chemistry 12 (2026-12-10); H6188, H9267 and H20902 from Nelson Chemistry 11's
# page images (2026-12-17). The same name means the same glyph across
# Pi-One..Pi-Six, but each font copy in a PDF numbers its glyphs differently,
# so the map is built per copy from its own /Differences.
PI_GLYPHS = {
    "H11001": "+", "H11545": "+",
    "H11002": "−", "H11546": "−",  # also a single bond: C−C
    "H11003": "×", "H11547": "×",
    "H11005": "=", "H11549": "=",
    "H33527": "=",  # double bond: C=O
    "H11013": "≡",  # triple bond
    "H11006": "±",
    "H11021": "<", "H11022": ">",
    "H11349": "≤", "H11350": "≥",
    "H11039": "≈",  # drawn as ≐; Nelson's "approximately equal"
    "H11032": "′", "H11033": "″",
    "H11080": "·", "H11554": "·",
    "H11408": "/",
    "H5007": "—",  # long rule: a bond dash, or a fraction bar
    "H6023": "→",
    "H9004": "Δ", "H9016": "Π",
    "H6188": VEC,  # vector arrow over the letter before it (Chem 11 p669)
    "H9251": "α", "H9252": "β", "H9253": "γ", "H9254": "δ",
    "H9261": "λ", "H9262": "μ", "H9266": "π", "H9267": "ρ", "H9268": "σ",
    "H20841": "|", "H20879": "|", "H20919": "|",  # cell notation
    "H20857": "√", "H20906": "√",
    "H20898": "(", "H20899": ")",
    "H20902": None,  # tall brace beside a list (Chem 11 p605)
    "H20913": "Σ",
    "H20907": None,  # unit-cancellation stroke
    "H33526": None, "H33702": None,  # √ overbar
    "space": " ",
}


def unplace(t):
    """Span text with the placeholders resolved: DROP removed, VEC made U+20D7."""
    return t.replace(DROP, "").replace(VEC, "\u20d7")


UNMAPPED = re.compile(r"[\x00-\x08\x0b-\x1f�\ufffc]")


def set_tounicode(doc, x, pairs):
    body = "".join(f"<{c:02X}> <{ord(u):04X}>\n" for c, u in pairs)
    cmap = (
        "/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        "/CMapName /PiMap def /CMapType 2 def\n"
        "1 begincodespacerange <00> <FF> endcodespacerange\n"
        f"{len(pairs)} beginbfchar\n{body}endbfchar\n"
        "endcmap CMapName currentdict /CMap defineresource pop end end"
    )
    ref = doc.get_new_xref()
    doc.update_object(ref, "<<>>")
    doc.update_stream(ref, cmap.encode())
    doc.xref_set_key(x, "ToUnicode", f"{ref} 0 R")


def load_profile(name):
    """The book profile module src/book_profiles/<name>.py, or None."""
    if not name:
        return None
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    return importlib.import_module(f"book_profiles.{name}")


def add_pi_tounicode(doc, profile=None):
    """Give every Mathematical Pi font, and each font the profile maps, a ToUnicode map, in memory only."""
    font_glyphs = getattr(profile, "FONT_GLYPHS", {})
    unknown = set()
    for x in range(1, doc.xref_length()):
        try:
            if doc.xref_get_key(x, "Type") != ("name", "/Font"):
                continue
        except Exception:  # dangling xref entries in some PDFs
            continue
        base = doc.xref_get_key(x, "BaseFont")[1]
        if base in font_glyphs:
            set_tounicode(doc, x, list(font_glyphs[base].items()))
            continue
        if "MathematicalPi" not in base:
            continue
        kind, enc = doc.xref_get_key(x, "Encoding")
        if kind == "xref":
            enc = doc.xref_object(int(enc.split()[0]))
        diffs = re.search(r"/Differences\s*\[(.*?)\]", enc, re.S)
        if not diffs:
            continue
        pairs, code = [], 0
        for tok in re.findall(r"\d+|/[^\s/\[\]]+", diffs.group(1)):
            if tok[0] != "/":
                code = int(tok)
                continue
            if tok[1:] in PI_GLYPHS:
                pairs.append((code, PI_GLYPHS[tok[1:]] or DROP))
            else:
                unknown.add(tok[1:])
            code += 1
        set_tounicode(doc, x, pairs)
    return unknown


def line_text(spans, profile=None):
    spans = [s for s in spans if s["text"]]
    if not spans:
        return ""
    # The largest span with a letter or digit sets the line's size and
    # baseline; a big bullet doesn't count. Scripts are under 85% of it
    # (Nelson: 6.4-6.8 pt against 8.5-9 pt; inline math runs to 10.5 pt).
    # Display lines (over 16 pt) get no marks: a 20 pt heading beside a 31 pt
    # section number would read as a superscript.
    words = [s for s in spans if any(c.isalnum() for c in s["text"])] or spans
    base = max(words, key=lambda s: s["size"])
    size = base["size"] if base["size"] <= 16 else 0
    parts = []  # [mark, text]; mark "" normal, "^" super, "_" sub
    for s in spans:
        t = unplace(s["text"])
        small = s["size"] < size * 0.85
        dy = s["origin"][1] - base["origin"][1]  # PDF y grows downward here
        mark = ""
        # The vector arrow sits over its letter and may be small and raised;
        # it combines with the letter, so it never becomes a script mark.
        if small and t.strip() and t.strip() != "\u20d7":
            if s["flags"] & pymupdf.TEXT_FONT_SUPERSCRIPT or dy < -0.5:
                mark = "^"
            elif dy > 0.5:
                mark = "_"
        if parts and parts[-1][0] == mark:
            parts[-1][1] += t
        else:
            parts.append([mark, t])
    text = "".join(m + "{" + t.strip() + "}" if m else t for m, t in parts)
    for pattern, repl in getattr(profile, "LINE_FIXES", []):
        text = pattern.sub(repl, text)
    return text


# A span drawn with neither fill nor stroke is render mode 3: an OCR layer
# laid under a scan. Kept by default (Nelson Chemistry 12 has hidden layers,
# p0747); a profile with SKIP_INVISIBLE_TEXT = True drops it. Text that is
# filled but transparent or white is not caught. Extraction only: build_epub.py
# reads spans itself and keeps hidden text.
DRAWN = pymupdf.mupdf.FZ_STEXT_FILLED | pymupdf.mupdf.FZ_STEXT_STROKED


def page_text(page, profile=None, hidden=None):
    """Page text. With a SKIP_INVISIBLE_TEXT profile and a dict `hidden`, counts
    hidden["chars"] dropped and hidden["mixed"] lines that mixed drawn and
    hidden spans (their spacing and row joins went unchecked)."""
    skip_hidden = getattr(profile, "SKIP_INVISIBLE_TEXT", False)
    lines = []
    for block in page.get_text("dict")["blocks"]:
        # MuPDF starts a new line at a stacked script (the "(aq)" under the
        # "2+" in Co2+(aq)). Rejoin a line whose box overlaps the previous
        # row's by over half the shorter height; its spans continue the row in
        # MuPDF's order. Consecutive text lines don't overlap.
        rows = []
        for line in block.get("lines", []):
            spans = [dict(s) for s in line["spans"] if s["text"]]
            if skip_hidden:
                drawn = [s for s in spans if s["char_flags"] & DRAWN]
                if hidden is not None and len(drawn) < len(spans):
                    hidden["chars"] = hidden.get("chars", 0) + sum(
                        len(s["text"]) for s in spans if not s["char_flags"] & DRAWN)
                    hidden["mixed"] = hidden.get("mixed", 0) + bool(drawn)
                spans = drawn
            if not spans:
                continue
            y0, y1 = line["bbox"][1], line["bbox"][3]
            if rows and (min(y1, rows[-1]["y1"]) - max(y0, rows[-1]["y0"])
                         > 0.5 * min(y1 - y0, rows[-1]["y1"] - rows[-1]["y0"])):
                prev = rows[-1]["spans"][-1]
                gap = spans[0]["bbox"][0] - prev["bbox"][2]
                if gap > 0.2 * prev["size"] and not prev["text"][-1].isspace():
                    spans[0]["text"] = " " + spans[0]["text"]
                rows[-1]["spans"] += spans
            else:
                rows.append({"spans": spans, "y0": line["bbox"][1], "y1": line["bbox"][3]})
        for row in rows:
            lines.append(line_text(row["spans"], profile))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pdf")
    ap.add_argument("source_id")
    ap.add_argument("--out", required=True, type=pathlib.Path,
                    help="the home repo; text goes to <out>/text/<source_id>/")
    ap.add_argument("--profile", help="module in src/book_profiles/")
    args = ap.parse_args()
    profile = load_profile(args.profile)
    out = args.out / "text" / args.source_id
    out.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(args.pdf)
    unknown = add_pi_tounicode(doc, profile)
    thin, unmapped, hid, mixed = [], [], [], []
    for i, page in enumerate(doc, start=1):
        hidden = {}
        text = page_text(page, profile, hidden)
        if hidden.get("chars"):
            hid.append((i, hidden["chars"]))
        if hidden.get("mixed"):
            mixed.append(i)
        (out / f"p{i:04d}.txt").write_text(text, encoding="utf-8")
        if len(text.strip()) < 50:
            thin.append(i)
        if UNMAPPED.search(text):
            unmapped.append(i)
    print(f"{len(doc)} pages -> {out}")
    print(f"under 50 chars: {thin}")
    print(f"unknown Pi glyph names: {sorted(unknown)}")
    print(f"pages with unmapped characters: {unmapped}")
    if getattr(profile, "SKIP_INVISIBLE_TEXT", False):
        print(f"hidden text dropped (page, chars): {hid}")
        print(f"lines mixing drawn and hidden text, check by hand: {mixed}")
