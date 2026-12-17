"""A reflowable EPUB of one unit or chapter of a textbook, for private study.

Usage:
  .venv/bin/python -I src/build_epub.py <pdf> <source_id> "<toc heading>" <out.epub> --home <home>
      [--profile nelson_chem12] [--first 650] [--last 575] [--extra 798,811,812]
      [--whole 798,811,812] [--title "..."]

<home> holds index/<source_id>/toc.md (run src/build_book_index.py first).
<toc heading> is the start of a "##" or "###" heading there ("Unit 5",
"Chapter 9"), or, in a toc.md made from the PDF outline, of a "- " entry
("Chapter 1."); its page range and entries become the book and its contents.
A "Chapter 1" heading also matches "Chapter 10": the first match wins.
--first and --last start and end the book at those PDF pages (part of a
chapter), dropping contents entries outside them. --extra adds pages after it
(a reference table, the answer pages); --whole renders those pages as one
picture each, for tables and multi-column pages that don't reflow.

Text comes from the PDF's text layer, with Pi glyphs and the profile's fonts
mapped by extract_text.py. The printed page is the number in the running
footer, else the PDF's page label. Figures, tables and equations with stacked
fractions are cut from the page as pictures with their labels. Text hidden
under an opaque fill (Nelson p0747's old answer box) is dropped. Every page
links to a picture of the printed page, for when the reflow gets a layout
wrong.

The profile's BODY_FONT (font-name prefix, minimum size) marks body text, and
its MARGIN_COLUMN (x0, x1) puts blocks wholly outside it in sidebars. Without
them, body text is the font family and size with the most characters in the
book's pages, and there are no sidebars. Tuned on Nelson Chemistry 12 Unit 5
(2026-12-11). Known faults: small diagrams made mostly of text (Nelson p0672
Figure 5) come out as loose words, and a figure crop can clip slivers of
nearby margin text. The output holds the book's text and pictures: never
commit it or put it anywhere public.
Ported from tutoring-sources scripts/build_epub.py at 84fb2b0 (owner, 2026-12-14).
"""
import argparse
import collections
import datetime
import html
import pathlib
import re
import sys
import uuid
import zipfile

import pymupdf  # noqa: requirements (requirements-nodeps.txt)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import extract_text as ex  # noqa: E402

DPI = 150
FRAC = re.compile(r"^\s*—\s*$|(=|\s)\s*—|—\s*$|^\s*—")
nums = lambda s: [int(x) for x in s.split(",") if x.strip()]  # noqa: E731


def center_in(r, region, pad=0):
    cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
    return region.x0 - pad <= cx <= region.x1 + pad and region.y0 - pad <= cy <= region.y1 + pad


def body_font(doc, pages, profile):
    """(font-name prefix, minimum size) of body text: the profile's, else the commonest by characters."""
    if hasattr(profile, "BODY_FONT"):
        return profile.BODY_FONT
    chars = collections.Counter()
    for n in pages:
        for b in doc[n - 1].get_text("dict")["blocks"]:
            for line in b.get("lines", []):
                for s in line["spans"]:
                    chars[(s["font"].split("-")[0], round(s["size"], 1))] += len(s["text"].strip())
    if not chars:
        return ("", 0)
    (family, size), _ = chars.most_common(1)[0]
    return (family, size - 0.5)


class Book:
    def __init__(self, doc, pages, profile, whole):
        self.doc = doc
        self.whole = set(whole)
        self.font, self.min_size = body_font(doc, pages, profile)
        self.column = getattr(profile, "MARGIN_COLUMN", None)
        self.fixes = getattr(profile, "LINE_FIXES", [])
        # Vocabulary for de-hyphenating line breaks: "stan-" + "dard" joins only if
        # "standard" appears unbroken somewhere in these pages; "half-" + "cell" stays.
        self.vocab = collections.Counter()
        for n in pages:
            self.vocab.update(w.lower() for w in re.findall(r"[A-Za-z]+", doc[n - 1].get_text()))

    def is_body(self, span):
        return span["font"].startswith(self.font) and span["size"] >= self.min_size

    def is_side(self, rect):
        return self.column is not None and (rect.x1 <= self.column[0] or rect.x0 >= self.column[1])


def span_html(s, mark):
    t = html.escape(ex.unplace(s["text"]))
    if s["flags"] & 16:
        t = f"<b>{t}</b>" if t.strip() else t
    if s["flags"] & 2:
        t = f"<i>{t}</i>" if t.strip() else t
    return t


def row_html(spans, fixes=()):
    """extract_text.line_text, but writing <sup>/<sub> and bold/italic."""
    spans = [s for s in spans if s["text"].replace(ex.DROP, "")]
    if not spans:
        return "", ""
    words = [s for s in spans if any(c.isalnum() for c in s["text"])] or spans
    base = max(words, key=lambda s: s["size"])
    size = base["size"] if base["size"] <= 16 else 0
    parts = []
    for s in spans:
        small = s["size"] < size * 0.85
        dy = s["origin"][1] - base["origin"][1]
        mark = ""
        if small and s["text"].strip():
            if s["flags"] & pymupdf.TEXT_FONT_SUPERSCRIPT or dy < -0.5:
                mark = "sup"
            elif dy > 0.5:
                mark = "sub"
        h = span_html(s, mark)
        if mark:
            h = h.strip()
        if parts and parts[-1][0] == mark:
            parts[-1][1] += h
        else:
            parts.append([mark, h])
    out = "".join(f"<{m}>{h}</{m}>" if m else h for m, h in parts)
    for pattern, repl in fixes:
        out = pattern.sub(repl, out)
    plain = re.sub(r"<[^>]+>", "", out)
    return out, html.unescape(plain)


def join_rows(rows, width, vocab):
    """Rows that fill the block's width wrapped; shorter rows end a line."""
    out = ""
    for i, (h, plain, w) in enumerate(rows):
        if i == 0:
            out = h
            continue
        prev_plain, prev_w = rows[i - 1][1], rows[i - 1][2]
        if prev_w < 0.8 * width:
            out += "<br/>" + h
            continue
        m = re.search(r"([A-Za-z]+)[-‐]\s*$", prev_plain)  # "‐" U+2010: O'Reilly's hyphen
        n = re.match(r"\s*([a-z]+)", plain)
        if m and n and vocab[(m.group(1) + n.group(1)).lower()]:
            out = re.sub(r"[-‐](\s*(</[a-z]+>)*)\s*$", r"\1", out) + h.lstrip()
        elif out.rstrip().endswith(("-", "‐")):
            out = out.rstrip() + h.lstrip()
        else:
            out = out.rstrip() + " " + h.lstrip()
    return out


def merge_rects(rs):
    rs = [pymupdf.Rect(r) for r in rs]
    merged = True
    while merged:
        merged = False
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                if rs[i].intersects(rs[j]):
                    rs[i] |= rs.pop(j)
                    merged = True
                    break
            if merged:
                break
    return rs


def is_label(ln):
    """A short non-body line: a figure label, not a caption or sidebar text."""
    return not ln["body"] and not ln["cap"] and ln["bbox"].width < 90


def figure_regions(page, drawings, lines, column=None):
    regions = []
    for info in page.get_image_info():
        r = pymupdf.Rect(info["bbox"]) & page.rect
        if r.get_area() > 1500:
            regions.append(r)
    for c in page.cluster_drawings(drawings=drawings):
        # Diagrams are drawn with lines and curves; sidebar panels are only rectangles.
        n = sum(1 for d in drawings if c.contains(d["rect"]) for it in d["items"] if it[0] in "lc")
        body = sum(1 for ln in lines if ln["body"] and center_in(ln["bbox"], c))
        if n >= 10 and body < 5 and c.get_area() > 2000:
            regions.append(pymupdf.Rect(c))
    # Tables: the rows under a "Table N" caption, down to the next body text,
    # heading or gap. Unruled tables would otherwise flatten into one column.
    for cap in lines:
        sp = cap["spans"][0]
        if not (re.match(r"Table \d", cap["plain"]) and sp["flags"] & 16 and not cap["body"]):
            continue
        t = None
        below = sorted((o for o in lines if o["bbox"].y0 >= cap["bbox"].y1 - 1
                        and o["bbox"].x1 > cap["bbox"].x0 - 15), key=lambda o: o["bbox"].y0)
        for o in below:
            bottom = t.y1 if t else cap["bbox"].y1
            if o["bbox"].y0 - bottom > 18:
                break
            if o["body"] or max(x["size"] for x in o["spans"]) >= 13 or re.match(r"(Figure|Table) \d", o["plain"]):
                break
            if o["bbox"].x0 < cap["bbox"].x0 - 15 or (column and cap["bbox"].x0 < column[1] <= o["bbox"].x0):
                continue
            t = pymupdf.Rect(o["bbox"]) if t is None else t | o["bbox"]
        if t is not None:
            regions.append(t)
    regions = merge_rects(regions)
    # Swallow labels drawn on or beside a figure, but never a caption.
    for k in range(len(regions)):
        r = regions[k]
        for _ in range(5):
            grown = False
            for ln in lines:
                if not is_label(ln) or r.contains(ln["bbox"]):
                    continue
                if ln["bbox"].intersects(r + (-12, -12, 12, 12)):
                    u = r | ln["bbox"]
                    if any(not is_label(o) and o["bbox"].intersects(u) and not o["bbox"].intersects(r) for o in lines):
                        continue
                    r = u
                    grown = True
            if not grown:
                break
        regions[k] = r
    regions = merge_rects(regions)
    # Equations with a stacked fraction: the bar extracts as a "—" standing
    # alone or beside "=", and numerator/denominator land on separate rows.
    # Render them as images, with the short rows around them.
    frac = [ln for ln in lines if ln["bbox"].width < 300 and not ln["cap"] and FRAC.search(ln["plain"])]
    eqs = []
    for ln in frac:
        if any(e.intersects(ln["bbox"]) for e in eqs):
            continue
        e = pymupdf.Rect(ln["bbox"])
        for _ in range(10):
            grown = False
            for o in lines:
                if (not e.contains(o["bbox"]) and o["bbox"].width < 260 and not o["cap"]
                        and o["bbox"].intersects(e + (-4, -7, 4, 7))):
                    e |= o["bbox"]
                    grown = True
            if not grown:
                break
        eqs.append(e)
    regions += [e for e in eqs if not any(r.contains(e) for r in regions)]
    return regions


def page_items(book, n, images):
    page = book.doc[n - 1]
    H = page.rect.height
    drawings = page.get_drawings()
    # A fill with opacity 0 hides nothing; `or 1` would have read it as opaque.
    fills = [d for d in drawings if d.get("fill") is not None
             and (1 if d.get("fill_opacity") is None else d["fill_opacity"]) > 0.9]
    hidden = []
    for s in page.get_texttrace():
        r = pymupdf.Rect(s["bbox"])
        if any(f["seqno"] > s["seqno"] and f["rect"].contains(r) for f in fills):
            hidden.append(r)

    blocks = []
    lines = []
    printed = None
    for b in page.get_text("dict")["blocks"]:
        if b["type"] != 0:
            continue
        rows = []
        for line in b["lines"]:
            spans = [dict(s) for s in line["spans"] if s["text"]
                     and not any(center_in(s["bbox"], h) for h in hidden)]
            if not spans:
                continue
            y0, y1 = line["bbox"][1], line["bbox"][3]
            if y0 > H - 20:  # running footer: printed page number
                for s in spans:
                    if s["text"].strip().isdigit():
                        printed = s["text"].strip()
                continue
            if rows and (min(y1, rows[-1]["y1"]) - max(y0, rows[-1]["y0"])
                         > 0.5 * min(y1 - y0, rows[-1]["y1"] - rows[-1]["y0"])):
                prev = rows[-1]["spans"][-1]
                gap = spans[0]["bbox"][0] - prev["bbox"][2]
                if gap > 0.2 * prev["size"] and not prev["text"][-1].isspace():
                    spans[0]["text"] = " " + spans[0]["text"]
                rows[-1]["spans"] += spans
                rows[-1]["bbox"] |= line["bbox"]
            else:
                rows.append({"spans": spans, "y0": y0, "y1": y1, "bbox": pymupdf.Rect(line["bbox"])})
        first = "".join(s["text"] for s in rows[0]["spans"]).strip() if rows else ""
        cap = bool(re.match(r"(Figure|Table) \d", first))
        for r in rows:
            r["body"] = any(book.is_body(s) for s in r["spans"])
            r["cap"] = cap
            r["plain"] = ex.unplace("".join(s["text"] for s in r["spans"]))
        if rows:
            blocks.append({"bbox": pymupdf.Rect(b["bbox"]), "rows": rows})
            lines += rows

    for b in blocks:
        b["side"] = book.is_side(b["bbox"])
    side = sorted((b for b in blocks if b["side"]), key=lambda b: b["bbox"].y0)
    joined = []
    for b in side:
        p = joined[-1] if joined else None
        if p and b["bbox"].y0 - p["bbox"].y1 < 14 and min(b["bbox"].x1, p["bbox"].x1) > max(b["bbox"].x0, p["bbox"].x0):
            p["rows"] += b["rows"]
            p["bbox"] |= b["bbox"]
        else:
            joined.append(b)
    blocks = [b for b in blocks if not b["side"]] + joined
    for b in blocks:
        first = "".join(x["text"] for x in b["rows"][0]["spans"]).strip()
        for r in b["rows"]:
            r["cap"] = bool(re.match(r"(Figure|Table) \d", first))
    regions = figure_regions(page, drawings, lines, book.column)
    if n in book.whole:
        regions = [pymupdf.Rect(page.rect.x0 + 20, 30, page.rect.x1 - 20, H - 20)]
    items = []
    for k, r in enumerate(regions):
        clip = (r + (-3, -3, 3, 3)) & page.rect
        pix = page.get_pixmap(dpi=DPI if clip.width * clip.height > 20000 else 200, clip=clip)
        name = f"img/p{n:04d}_{k}.jpg"
        images[name] = pix.tobytes(output="jpeg", jpg_quality=80)
        items.append((r.y0, f'<figure><img src="{name}" alt="Figure from page {n}"/></figure>', r.x0))

    for b in blocks:
        rows = [r for r in b["rows"] if not any(center_in(r["bbox"], g) for g in regions)]
        if not rows:
            continue
        side = b["side"]
        width = max(r["bbox"].width for r in rows)
        out, para = [], []

        def flush():
            if para:
                out.append(f"<p>{join_rows(para, width, book.vocab)}</p>")
                para.clear()

        for r in rows:
            h, plain = row_html(r["spans"], book.fixes)
            if not plain.strip():
                continue
            size = max(s["size"] for s in r["spans"])
            bold = all(s["flags"] & 16 for s in r["spans"] if s["text"].strip())
            if size >= 18:
                flush()
                out.append(f"<h2>{html.escape(plain.strip())}</h2>")
            elif size >= 13:
                flush()
                out.append(f"<h3>{html.escape(plain.strip())}</h3>")
            elif bold and size >= 10 and not r["body"]:
                flush()
                out.append(f"<h4>{html.escape(plain.strip())}</h4>")
            else:
                para.append((h, plain, r["bbox"].width))
        flush()
        if out:
            body = "\n".join(out)
            items.append((b["bbox"].y0, f'<aside class="side">{body}</aside>' if side else body, b["bbox"].x0))

    items.sort(key=lambda t: (round(t[0] / 20), t[2]))
    items = [(y, h) for y, h, _ in items]
    merged = []
    for y, h in items:
        if merged and h.startswith('<aside') and merged[-1][1].endswith('</aside>'):
            merged[-1] = (merged[-1][0], merged[-1][1][:-len('</aside>')] + h[len('<aside class="side">'):])
        else:
            merged.append((y, h))
    items = merged
    return printed or page.get_label() or None, "\n".join(h for _, h in items)


def xhtml(title, body):
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en">\n'
        f'<head><meta charset="utf-8"/><title>{html.escape(title)}</title>'
        '<link rel="stylesheet" href="style.css"/></head>\n'
        f"<body>\n{body}\n</body>\n</html>\n"
    )


CSS = """
body { font-family: serif; line-height: 1.45; margin: 0 0.4em; }
p { margin: 0.5em 0; }
h2 { font-size: 1.5em; margin: 1em 0 0.3em; }
h3 { font-size: 1.2em; margin: 1em 0 0.3em; }
h4 { font-size: 1em; margin: 0.8em 0 0.2em; }
.pg { font-size: 0.75em; color: #888; text-align: right; border-top: 1px solid #ccc; margin-top: 1.5em; }
aside.side { font-size: 0.88em; border-left: 3px solid #9ab; padding: 0.1em 0.6em; margin: 0.6em 0; background: #f3f6f8; }
figure { margin: 0.8em 0; text-align: center; }
figure img { max-width: 100%; height: auto; }
sup, sub { font-size: 0.7em; line-height: 0; }
"""


def toc_block(toc_lines, heading):
    """(index of the heading line, its lines plus the entries under it)."""
    start = next((i for i, l in enumerate(toc_lines)
                  if re.match(r"#{2,3} " + re.escape(heading), l)), None)
    if start is not None:
        level = len(toc_lines[start].split()[0])
        block = [toc_lines[start]]
        for l in toc_lines[start + 1:]:
            if re.match(r"#{2,%d} " % level, l):
                break
            block.append(l)
        return start, block
    # A toc.md from the PDF outline: nested "- " entries; children are indented deeper.
    start = next((i for i, l in enumerate(toc_lines)
                  if re.match(r"\s*- " + re.escape(heading), l)), None)
    if start is None:
        sys.exit(f"no ## or ### heading, or - entry, starting {heading!r} in toc.md")
    indent = len(toc_lines[start]) - len(toc_lines[start].lstrip())
    block = [toc_lines[start]]
    for l in toc_lines[start + 1:]:
        if l.strip() and len(l) - len(l.lstrip()) <= indent:
            break
        block.append(l)
    return start, block


def toc_nav(block, first, last):
    """(level, title, pdf page) for each contents entry from first to last; the heading itself is kept at first."""
    nav = []
    top = block[0]
    outline = top.lstrip().startswith("- ")
    base = len(top) - len(top.lstrip())
    for l in block:
        m = re.match(r"(#+|\s*-)\s*(.*?)\s+—\s+p(\d{4})", l)
        if m:
            if m.group(1).startswith("#"):
                lvl = len(m.group(1)) - 2
            elif outline:
                lvl = (len(m.group(1)) - 1 - base) // 2
            else:
                lvl = 2
            p = int(m.group(3))
            if l is top:
                p = max(p, first)
            if first <= p <= last:
                nav.append((lvl, m.group(2).strip("*"), p))
        elif l.startswith("  - ") and not outline:
            for part in l[4:].split(" · "):
                pm = re.match(r"(.*?)\s+p(\d{4})$", part.strip())
                if pm and first <= int(pm.group(2)) <= last:
                    nav.append((3, pm.group(1), int(pm.group(2))))
    return nav


def nav_html(nav):
    out, depth = [], -1
    for lvl, title, n in nav:
        lvl = min(lvl, depth + 1)
        if lvl > depth:
            out.append("<ol>")
        else:
            out.append("</li>")
            for _ in range(depth - lvl):
                out.append("</ol></li>")
        out.append(f'<li><a href="p{n:04d}.xhtml">{html.escape(re.sub(r"[_^]\{(.*?)\}", r"\1", title))}</a>')
        depth = lvl
    out.append("</li>")
    for _ in range(depth):
        out.append("</ol></li>")
    out.append("</ol>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pdf")
    ap.add_argument("source_id")
    ap.add_argument("heading")
    ap.add_argument("out")
    ap.add_argument("--home", required=True, type=pathlib.Path,
                    help="the home repo; toc.md is read from <home>/index/<source_id>/")
    ap.add_argument("--profile", help="module in src/book_profiles/")
    ap.add_argument("--first", type=int)
    ap.add_argument("--last", type=int)
    ap.add_argument("--extra", default="")
    ap.add_argument("--whole", default="")
    ap.add_argument("--title")
    args = ap.parse_args()
    OUT = pathlib.Path(args.out)
    profile = ex.load_profile(args.profile)

    toc_lines = (args.home / "index" / args.source_id / "toc.md").read_text(encoding="utf-8").splitlines()
    start, block = toc_block(toc_lines, args.heading)
    span = re.search(r"p(\d{4})–p(\d{4})", toc_lines[start])
    if not span:
        sys.exit(f"toc.md line {start + 1} has no pNNNN–pNNNN page range: {toc_lines[start]!r}")
    first, last = map(int, span.groups())
    if args.first is not None:
        first = max(first, args.first)
    if args.last is not None:
        last = min(last, args.last)
    if first > last:
        sys.exit(f"--first/--last leave no pages: p{first:04d}–p{last:04d}")
    PAGES = list(range(first, last + 1)) + nums(args.extra)

    doc = pymupdf.open(args.pdf)
    outside = sorted({n for n in PAGES + nums(args.whole) if not 1 <= n <= len(doc)})
    if outside:  # a toc.md from another book, or a mistyped page
        sys.exit(f"pages {outside} are outside {args.pdf} ({len(doc)} pages): is toc.md this PDF's?")
    unknown = ex.add_pi_tounicode(doc, profile)
    book = Book(doc, PAGES, profile, nums(args.whole))
    if profile is None:
        print(f"no --profile: body text taken as {book.font} >= {book.min_size} pt; no sidebars", file=sys.stderr)

    nav = toc_nav(block, first, last)
    # Extra pages: the toc entry that starts there, else the heading that holds it.
    extra = nums(args.extra)
    for n in extra:
        if n - 1 in extra:
            continue
        starts = [re.match(r"(?:#+|-)\s*(.*?)\s+—", l.strip()) for l in toc_lines if f"— p{n:04d}" in l]
        holds = [l for l in toc_lines if l.startswith("## ") and (r := re.search(r"p(\d{4})–p(\d{4})", l))
                 and int(r.group(1)) <= n <= int(r.group(2))]
        if starts and starts[-1]:
            name = starts[-1].group(1).strip("*")
        elif holds:
            name = f"{re.sub(r'\s+—.*', '', holds[-1][3:])} (p{n:04d})"
        else:
            name = f"PDF page {n}"
        nav.append((0, name, n))

    images, pages, originals = {}, [], []
    for n in PAGES:
        printed, body = page_items(book, n, images)
        label = f"Page {printed}" if printed else f"PDF page {n}"
        lab = html.escape(label)  # a PDF page label is any string; xhtml() escapes the title itself
        pages.append((n, xhtml(label, f'<section id="p{n:04d}">\n<p class="pg">{lab} · PDF p{n:04d} · <a href="o{n:04d}.xhtml">original page</a></p>\n{body}\n</section>')))
        images[f"pages/p{n:04d}.jpg"] = doc[n - 1].get_pixmap(dpi=96).tobytes(output="jpeg", jpg_quality=62)
        originals.append((n, xhtml(f"{label} (original)", f'<p class="pg"><a href="p{n:04d}.xhtml#p{n:04d}">← back to text</a> · {lab}</p>\n<figure class="orig"><img src="pages/p{n:04d}.jpg" alt="{lab} as printed"/></figure>')))

    nav_doc = xhtml("Contents", f'<nav epub:type="toc" id="toc"><h1>Contents</h1>\n{nav_html(nav)}\n</nav>')
    heading = re.sub(r"\s+—.*", "", re.sub(r"^\s*(#+|-)\s*", "", toc_lines[start]))
    title = args.title or f"{args.source_id}: {heading} (study copy)"
    # Two partial builds of one chapter need different identifiers, or a reader takes them for one book.
    narrowed = "" if args.first is None and args.last is None else f"/{first}-{last}"
    uid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{args.source_id}/{heading}/{args.extra}{narrowed}"))
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '<item id="css" href="style.css" media-type="text/css"/>']
    manifest += [f'<item id="p{n:04d}" href="p{n:04d}.xhtml" media-type="application/xhtml+xml"/>' for n, _ in pages]
    manifest += [f'<item id="o{n:04d}" href="o{n:04d}.xhtml" media-type="application/xhtml+xml"/>' for n, _ in originals]
    manifest += [f'<item id="i{k}" href="{name}" media-type="image/jpeg"/>' for k, name in enumerate(images)]
    spine = ['<itemref idref="nav" linear="no"/>'] + [f'<itemref idref="p{n:04d}"/>' for n, _ in pages]
    spine += [f'<itemref idref="o{n:04d}" linear="no"/>' for n, _ in originals]
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="en">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">urn:uuid:{uid}</dc:identifier>
<dc:title>{html.escape(title)}</dc:title>
<dc:language>en</dc:language>
<meta property="dcterms:modified">{now}</meta>
</metadata>
<manifest>
{chr(10).join(manifest)}
</manifest>
<spine>
{chr(10).join(spine)}
</spine>
</package>
"""
    container = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>
"""
    with zipfile.ZipFile(OUT, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/nav.xhtml", nav_doc, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/style.css", CSS, compress_type=zipfile.ZIP_DEFLATED)
        for n, x in pages:
            z.writestr(f"OEBPS/p{n:04d}.xhtml", x, compress_type=zipfile.ZIP_DEFLATED)
        for n, x in originals:
            z.writestr(f"OEBPS/o{n:04d}.xhtml", x, compress_type=zipfile.ZIP_DEFLATED)
        for name, data in images.items():
            z.writestr(f"OEBPS/{name}", data, compress_type=zipfile.ZIP_STORED)
    print(f"{len(pages)} pages, {len(images)} images, {OUT.stat().st_size / 1e6:.1f} MB; unknown Pi glyphs: {sorted(unknown)}")


if __name__ == "__main__":
    main()
