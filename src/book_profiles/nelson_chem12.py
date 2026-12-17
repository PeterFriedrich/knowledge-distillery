"""Book profile: Nelson Chemistry 12 (nelson-chem12 in tutoring-sources).

Extraction uses the shared Nelson maps. build_index serves
src/build_book_index.py: this book's outline is production file names
(C12SB002), so its index is read from type style (font and size) instead.
BODY_FONT and MARGIN_COLUMN serve src/build_epub.py.
Ported from tutoring-sources scripts/build_index.py and build_epub.py at 84fb2b0.
"""
import collections
import pathlib
import re
import sys

from book_profiles.nelson import FONT_GLYPHS, LINE_FIXES  # noqa: F401
from extract_text import line_text


# (rounded size, font) -> role, for Nelson Chemistry 12.
STYLE = {
    (18.0, "ImagoBQ-MediumItalic"): "opener",  # the word "unit" / "chapter"
    (31.2, "ImagoBQ-ExtraBoldItalic"): "secnum",
    (20.0, "ImagoBQ-MediumItalic"): "sectitle",
    (21.0, "ImagoBQ-MediumItalic"): "sectitle",
    (24.0, "ImagoBQ-MediumItalic"): "feature",  # SUMMARY, REVIEW, SELF-QUIZ...
    (15.0, "ImagoBQ-Medium"): "head",
    (12.5, "ImagoBQ-Medium"): "head",
    (12.0, "ImagoBQ-MediumItalic"): "box",  # SAMPLE problem, Practice...
    (14.0, "ImagoBQ-MediumItalic"): "box14",  # TRY THIS activity, EXPLORE...
    (14.5, "ImagoBQ-MediumItalic"): "boxtitle",
    (10.5, "ImagoBQ-Medium"): "lab",  # INVESTIGATION 7.5.1
    (20.0, "ImagoBQ-BoldItalic"): "appendix",
}
NOT_HEADS = {
    "Understanding Concepts", "Applying Inquiry Skills", "Making Connections",
    "Reflecting", "Answers", "Overall Expectations", "Prerequisites",
    "Safety and Technical Skills", "Knowledge and Understanding", "Inquiry",
    "Communication", "In this chapter,", "you will be able to", "Concepts",
    "Skills", "Exploring", "Extension", "Extensions", "Analysis", "Evaluation",
    "Synthesis", "Your Task",
}
# For src/build_epub.py, checked on Unit 5 (2026-12-11): body text is Minion
# at 10 pt or more; sidebar blocks lie wholly outside x 180-425 pt.
BODY_FONT = ("Minion", 10)
MARGIN_COLUMN = (180, 425)
LAB = re.compile(r"^(INVESTIGATION|ACTIVITY|LAB EXERCISE) ?(\d+\.\d+\.\d+)$", re.I)
QNUM = re.compile(r"^(\d+)\.\s*(.*)")


def clean(t):
    t = re.sub(r"\s+", " ", t).strip()
    for a, b in (("SAMPLEproblem", "SAMPLE problem"), ("TRYTHIS", "TRY THIS "),
                 ("EXPLOREan", "EXPLORE an"), ("MAKEa", "MAKE a"),
                 ("DID YOUKNOW", "DID YOU KNOW"), ("LEARNINGTIP", "LEARNING TIP"),
                 ("KEYEQUATION", "KEY EQUATION"), ("CAREERSin", "CAREERS in")):
        t = t.replace(a, b)
    return t


def page_lines(page):
    """[(x0, y0, role, text, size)] in MuPDF order; drop-shadow duplicates removed."""
    out, seen = [], []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            sp = [s for s in ln["spans"] if s["text"].strip()]
            if not sp:
                continue
            big = max(sp, key=lambda s: s["size"])
            text = clean(line_text(ln["spans"], sys.modules[__name__]).replace("\x00", ""))
            if not text:
                continue
            x0, y0 = ln["bbox"][0], ln["bbox"][1]
            if any(t == text and abs(x - x0) < 5 and abs(y - y0) < 5 for x, y, t in seen):
                continue
            seen.append((x0, y0, text))
            role = STYLE.get((round(big["size"], 1), big["font"]), "")
            if big["size"] > 100:
                role = "bignum"
            out.append((x0, y0, role, text, big["size"]))
    return out


def follow(lines, i, n=3, width=170):
    """Body text after a box label: the first n lines below it, joined."""
    x0, y0 = lines[i][0], lines[i][1]
    below = [ln for ln in lines if ln[1] > y0 + 2 and ln[0] >= x0 - 30 and ln[2] in ("", "box")]
    below.sort(key=lambda ln: (round(ln[1]), ln[0]))
    text = " ".join(ln[3] for ln in below[:n])
    return text[:width] + ("…" if len(text) > width else "")


END_FEATURES = {"ARE YOU READY?", "LAB ACTIVITIES", "SUMMARY", "SELF-QUIZ", "REVIEW",
                "CAREERS in Chemistry", "PERFORMANCE TASK"}


def merge_heads(lines):
    """Join a heading set on two lines ("Limitations of ... and" / "Percent ...")."""
    out = []
    for ln in lines:
        p = out[-1] if out else None
        if (p and ln[2] == "head" and p[2] == "head" and abs(ln[0] - p[0]) < 40
                and 0 < ln[1] - p[1] < 1.6 * ln[4]):
            out[-1] = (p[0], ln[1], "head", f"{p[3]} {ln[3]}", ln[4])
        else:
            out.append(ln)
    return out


def sample_problem(lines, y0):
    """(title, start of statement) for a SAMPLE problem label at height y0.

    The title sits level with the label, on whichever side of the page, and
    may wrap; the statement starts under the title in the same column."""
    title = [ln for ln in lines if ln[2] == "box" and ln[3] != "SAMPLE problem"
             and abs(ln[1] - y0) < 6]
    if not title:
        return "", ""
    title.sort(key=lambda ln: ln[0])  # one row can be split at a script
    xt, yt = title[0][0], max(ln[1] for ln in title)
    for ln in sorted(lines, key=lambda ln: ln[1]):
        if ln[2] == "box" and abs(ln[0] - xt) < 6 and 0 < ln[1] - yt < 18:
            title.append(ln)
            yt = ln[1]
    body = [ln for ln in lines if ln[2] == "" and yt < ln[1] < yt + 200
            and xt - 6 < ln[0] < xt + 40 and not ln[3].isdigit()]
    body.sort(key=lambda ln: (round(ln[1]), ln[0]))
    stmt = re.sub(r"- (?=[a-z])", "", " ".join(ln[3] for ln in body[:5]))
    return " ".join(ln[3] for ln in title), stmt[:220] + ("…" if len(stmt) > 220 else "")


def scan(doc):
    """Events in page order: (pdf_page, kind, text, detail)."""
    ev = []
    chapter = None
    for pno, page in enumerate(doc, start=1):
        lines = merge_heads(page_lines(page))
        # Back matter: a group opener ("Appendix C" over "REFERENCE"), or the
        # glossary's first page.
        first = lines[0][3] if lines else ""
        if re.fullmatch(r"Appendix [A-Z]", first) and lines[1][2] == "feature":
            ev.append((pno, "backpart", f"{first} {lines[1][3].title()}", ""))
            lines = lines[2:]
        elif first == "Glossary" and not any(e[2] == "Glossary" for e in ev):
            ev.append((pno, "backpart", "Glossary", ""))
        roles = collections.defaultdict(list)
        for i, ln in enumerate(lines):
            roles[ln[2]].append(i)
        texts = lambda r: [lines[i][3] for i in roles[r]]  # noqa: E731

        opener = [t.lower() for t in texts("opener")]
        if opener and roles["bignum"]:
            num = lines[roles["bignum"][0]][3]
            title = " ".join(dict.fromkeys(
                ln[3] for ln in lines if 30 < ln[4] < 40 and ln[2] != "secnum"))
            ev.append((pno, opener[0], f"{num} {title}", ""))
            if opener[0] == "chapter":
                chapter = num
        # p0647 draws a stale "7.1" under "9.1": prefer the current chapter's.
        nums = [t for t in texts("secnum") if re.fullmatch(r"\d+\.\d+", t)]
        nums.sort(key=lambda t: t.split(".")[0] != chapter)
        if nums:
            ev.append((pno, "section", nums[0], " ".join(texts("sectitle"))))
        for t in texts("feature"):
            ev.append((pno, "end" if t in END_FEATURES else "feature", t, ""))
        for t in texts("appendix"):
            ev.append((pno, "appendix", t, ""))
        for t in texts("head"):
            if t not in NOT_HEADS and not t.startswith("•") and len(t) > 3:
                ev.append((pno, "head", t, ""))

        for i in roles["box"]:
            x0, y0, _, t, _ = lines[i]
            if t == "SAMPLE problem":
                ev.append((pno, "sample", *sample_problem(lines, y0)))
            elif t == "Practice":
                qs = sorted((ln[1], QNUM.match(ln[3])) for ln in lines
                            if ln[1] > y0 and x0 - 30 < ln[0] < x0 + 10 and QNUM.match(ln[3]))
                run = []  # the box's own questions: consecutive numbers
                for _, m in qs:
                    if not run or int(m.group(1)) == int(run[-1].group(1)) + 1:
                        run.append(m)
                head = f"Q{run[0].group(1)}–{run[-1].group(1)}" if run else ""
                first = (run[0].group(2)[:120] if run else "") or follow(lines, i)
                ev.append((pno, "practice", head, first))
            elif re.fullmatch(r"Section \d+\.\d+ ?Questions", t):
                ev.append((pno, "secq", t.replace("Questions", " Questions").replace("  ", " "), ""))
            elif t == "KEY EQUATION":
                ev.append((pno, "keyeq", follow(lines, i, 2, 120), ""))
        for i in roles["box14"]:
            t = lines[i][3]
            if t.startswith(("TRY THIS", "EXPLORE")):
                title = [ln[3] for ln in lines if ln[2] == "boxtitle"
                         and abs(ln[1] - lines[i][1]) < 40]
                ev.append((pno, "activity", t, " ".join(title)))
        # A lab's own page opens with "INVESTIGATION 7.1.1" in heading type and
        # its title below; the smaller "lab" style is a pointer from the text.
        for i in roles["head"]:
            m = LAB.match(lines[i][3])
            if m:
                x0, y0 = lines[i][0], lines[i][1]
                title = [ln[3] for ln in lines if ln[2] == "boxtitle"
                         and 0 < ln[1] - y0 < 70 and abs(ln[0] - x0) < 40]
                ev.append((pno, "lab", f"{m.group(1).title()} {m.group(2)}", " ".join(title)))
    return ev


def build_index(doc, pdf, source_id, home, generator):
    """index/<source_id>/toc.md and examples.md from Nelson's type styles.

    doc already has its glyph maps (add_pi_tounicode with this profile)."""
    ev = scan(doc)
    text_dir = home / "text" / source_id

    def label(p):
        # The number printed in the running header ("473NEL", "472 ... NEL")
        # beats the PDF's page labels: Nelson's PDF has pages 745 and 746
        # swapped (p0740, p0741), and its labels don't know.
        t = (text_dir / f"p{p:04d}.txt").read_text(encoding="utf-8")
        m = re.search(r"^(\d{1,3}) .*NEL$|^.*?(\d{1,3}) ?NEL$", t, re.M)
        return (m.group(1) or m.group(2)) if m else (doc[p - 1].get_label() or "–")

    ref = lambda p: f"p{p:04d} [{label(p)}]"  # noqa: E731
    out = home / "index" / source_id
    out.mkdir(parents=True, exist_ok=True)

    # Page ranges: each unit/chapter/section runs to the page before the next
    # one at the same or a higher level.
    level = {"unit": 1, "chapter": 2, "section": 3, "appendix": 2, "end": 3, "backpart": 1}
    starts = [(p, level[k]) for p, k, *_ in ev if k in level]

    def end(p0, lv):
        nxt = [p for p, l in starts if p > p0 and l <= lv]
        return (min(nxt) - 1) if nxt else len(doc)

    def span(p0, lv):
        p1 = end(p0, lv)
        return f"p{p0:04d}–p{p1:04d} [{label(p0)}–{label(p1)}]"

    hdr = (f"<!-- generated by {generator} from {pathlib.Path(pdf).name}; "
           "don't edit by hand -->\n"
           f"pNNNN = PDF page = text/{source_id}/pNNNN.txt; [n] = printed page.\n\n")

    toc = [f"# {source_id}: table of contents\n", hdr]
    heads, feats = [], []

    def flush():
        if feats:
            toc.append("  - " + " · ".join(feats) + "\n")
        if heads:
            toc.append("  - " + " · ".join(heads) + "\n")
        heads.clear()
        feats.clear()

    unit_end = False
    for p, k, t, d in ev:
        if k in ("unit", "chapter", "section", "appendix", "end", "backpart"):
            flush()
            if k == "chapter":
                unit_end = False
            if k == "unit":
                toc.append(f"\n## Unit {t} — {span(p, 1)}\n")
            elif k == "chapter":
                toc.append(f"\n### Chapter {t} — {span(p, 2)}\n")
            elif k == "backpart":
                toc.append(f"\n## {t} — {span(p, 1)}\n")
            elif k == "appendix":
                toc.append(f"- **{t}** — {span(p, 2)}\n")
            elif k == "end":
                if t == "PERFORMANCE TASK":
                    unit_end = True
                name = ("Unit " if unit_end and t in ("SELF-QUIZ", "REVIEW") else "") + (
                    "Careers in Chemistry" if t.startswith("CAREERS") else t.title())
                toc.append(f"- *{name}* — {span(p, 3)}\n")
            else:
                toc.append(f"- **{t} {d}** — {span(p, 3)}\n")
        elif k == "head":
            heads.append(f"{t} p{p:04d}")
        elif k == "feature":
            feats.append(f"{t.title()} p{p:04d}")
    flush()
    (out / "toc.md").write_text("".join(toc), encoding="utf-8")

    ex = [f"# {source_id}: worked examples, practice and labs\n", hdr,
          "SP = Sample Problem (title, then the start of its statement). "
          "Practice = the question range and its first question.\n"]
    for p, k, t, d in ev:
        if k == "chapter":
            ex.append(f"\n## Chapter {t}\n")
        elif k == "section":
            ex.append(f"\n### {t} {d}\n")
        elif k == "sample":
            ex.append(f"- SP {ref(p)} **{t}** — {d}\n")
        elif k == "practice":
            ex.append(f"- Practice {ref(p)} {t}: {d}\n")
        elif k == "secq":
            ex.append(f"- {t} {ref(p)}\n")
        elif k == "keyeq":
            ex.append(f"- Key equation {ref(p)}: {t}\n")
        elif k == "activity":
            ex.append(f"- {t.title()} {ref(p)}: {d}\n")
        elif k == "lab":
            ex.append(f"- {t} {ref(p)}: {d}\n")
        elif k == "end" and t == "LAB ACTIVITIES":
            ex.append("\n### Lab Activities (end of chapter)\n")
        elif k == "end" and t in ("REVIEW", "SELF-QUIZ"):
            ex.append(f"- Chapter {t.lower()} {ref(p)}\n")
    (out / "examples.md").write_text("".join(ex), encoding="utf-8")

    counts = collections.Counter(k for _, k, *_ in ev)
    print(f"-> {out}: {dict(counts)}")
