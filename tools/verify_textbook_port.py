#!/usr/bin/env python3
"""Local check: src/extract_text.py, src/build_book_index.py and src/build_epub.py reproduce each reference byte for byte.

Usage: .venv/bin/python -I tools/verify_textbook_port.py

Runs on the box only: it needs the source PDFs, which are never committed.
A missing PDF or reference folder is a failure, not a skip. References:
nelson-chem12 as tutoring-sources made it at 84fb2b0 (the port's target),
kleppmann-ddia-2017 as made on 2026-12-14 from the same code. Index files
are compared for each file the tool writes (hand-written topics.md is not);
the only allowed difference is the generator's name in Nelson's header line.
EPUBs are built twice, by tutoring-sources' build_epub.py as it was at 84fb2b0
(read with git show, so it outlives the handover) and by src/build_epub.py; every
file in the two zips must match, apart from the dcterms:modified time stamp,
the identifier of a build narrowed by --first/--last (now distinct per range), and
one deliberate change: a page with no printed number in its footer, which the
old code called "PDF page N", is now named from the PDF's page label. Later
deliberate fixes are applied to the old builder's text first (OLD_EPUB_FIXES).
Exit 0 when every book matches.
"""
import filecmp
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile

import pymupdf  # noqa: requirements (requirements-nodeps.txt)

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOME = pathlib.Path.home()
BOOKS = [  # (source_id, pdf, reference home, profile)
    ("nelson-chem12", HOME / "tutoring-sources/pdfs/nelson-chem12.pdf",
     HOME / "tutoring-sources", "nelson_chem12"),
    ("kleppmann-ddia-2017", ROOT / "data/raw/private/pdfs/kleppmann-ddia-2017.pdf",
     ROOT / "data/raw/private", None),
]

TS = HOME / "tutoring-sources"
TS_COMMIT = "84fb2b0"
EPUBS = [  # (source_id, heading, options): Unit 5 as built on 2026-12-11; Chapter 7 has ⇌
    ("nelson-chem12", "Unit 5", ["--extra", "798,811,812", "--whole", "798"]),
    ("nelson-chem12", "Chapter 7", ["--last", "430"]),
]
# Deliberate fixes since the port, applied to the old builder's text before it runs so the
# rest of its output must still match byte for byte. Each must match exactly once.
OLD_EPUB_FIXES = [
    # 2026-12-17: a fill with opacity 0 no longer hides the text under it.
    ('(d.get("fill_opacity") or 1) > 0.9', '(1 if d.get("fill_opacity") is None else d["fill_opacity"]) > 0.9'),
    # 2026-12-17: a row repeating the previous kept row is no longer dropped.
    ("if not plain.strip() or plain == last:", "if not plain.strip():"),
]


def differing(a, b):
    """Files missing on one side or differing (text folders are flat)."""
    c = filecmp.dircmp(a, b)
    out = [f"only in {a}: {n}" for n in c.left_only] + [f"only in {b}: {n}" for n in c.right_only]
    _, mismatch, errors = filecmp.cmpfiles(a, b, c.common_files, shallow=False)
    return out + mismatch + errors


def epub_differing(a, b, labels):
    """Zip members missing on one side or differing, ignoring the modified time stamp.

    labels maps a PDF page to its label; the old "PDF page N" reads as "Page <label>".
    """
    za, zb = zipfile.ZipFile(a), zipfile.ZipFile(b)
    if za.namelist() != zb.namelist():
        return [f"member lists differ: {len(za.namelist())} vs {len(zb.namelist())}"]
    stamp = re.compile(rb'<meta property="dcterms:modified">[^<]*</meta>|urn:uuid:[0-9a-f-]+')
    out = []
    for name in za.namelist():
        old = stamp.sub(b"", za.read(name))
        page = re.fullmatch(r"OEBPS/[po](\d{4})\.xhtml", name)
        if page and labels.get(int(page.group(1))):
            n = int(page.group(1))
            old = old.replace(f"PDF page {n}".encode(), f"Page {labels[n]}".encode())
        if old != stamp.sub(b"", zb.read(name)) or za.getinfo(name).compress_type != zb.getinfo(name).compress_type:
            out.append(name)
    return out


def check_epubs(tmp):
    """Build each EPUB with the old and the new code; True when all match."""
    old = pathlib.Path(tmp) / "old-epub"
    if not (TS / ".git").exists():
        print(f"FAIL EPUBs: no clone of tutoring-sources at {TS}")
        return False
    for f in ("scripts/build_epub.py", "scripts/extract_text.py"):
        (old / f).parent.mkdir(parents=True, exist_ok=True)
        (old / f).write_bytes(subprocess.run(["git", "-C", str(TS), "show", f"{TS_COMMIT}:{f}"],
                                             check=True, capture_output=True).stdout)
    src = (old / "scripts/build_epub.py").read_text(encoding="utf-8")
    for a, b in OLD_EPUB_FIXES:
        if src.count(a) != 1:
            print(f"FAIL EPUBs: fix {a!r} matches the old builder {src.count(a)} times, not once")
            return False
        src = src.replace(a, b)
    (old / "scripts/build_epub.py").write_text(src, encoding="utf-8")
    ok = True
    for sid, heading, opts in EPUBS:
        pdf = TS / "pdfs" / f"{sid}.pdf"
        if not pdf.exists():
            print(f"FAIL {sid} EPUB: missing {pdf}")
            ok = False
            continue
        toc = old / "index" / sid / "toc.md"
        toc.parent.mkdir(parents=True, exist_ok=True)
        toc.write_bytes(subprocess.run(["git", "-C", str(TS), "show", f"{TS_COMMIT}:index/{sid}/toc.md"],
                                       check=True, capture_output=True).stdout)
        (old / "pdfs").mkdir(exist_ok=True)
        if not (old / "pdfs" / pdf.name).exists():
            os.symlink(pdf, old / "pdfs" / pdf.name)
        a, b = pathlib.Path(tmp) / "old.epub", pathlib.Path(tmp) / "new.epub"
        runs = [[str(old / "scripts/build_epub.py"), sid, heading, str(a)],
                [str(ROOT / "src/build_epub.py"), str(pdf), sid, heading, str(b),
                 "--home", str(old), "--profile", "nelson_chem12"]]
        failed_run = None
        for cmd in runs:
            r = subprocess.run([sys.executable, "-I"] + cmd + opts, capture_output=True, text=True)
            if r.returncode:
                failed_run = f"{cmd[0]} exited {r.returncode}: {r.stderr.strip()[-500:]}"
                break
        if failed_run:
            ok = False
            print(f"FAIL {sid} EPUB {heading!r}: {failed_run}")
            continue
        doc = pymupdf.open(pdf)
        diffs = epub_differing(a, b, {i + 1: doc[i].get_label() for i in range(len(doc))})
        n = len(zipfile.ZipFile(a).namelist())
        if diffs:
            ok = False
            print(f"FAIL {sid} EPUB {heading!r}: {len(diffs)} of {n} files differ, e.g. {diffs[:5]}")
        else:
            print(f"OK   {sid} EPUB {heading!r}: {n} files identical")
    return ok


def main():
    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        for sid, pdf, ref, profile in BOOKS:
            ref_text = ref / "text" / sid
            if not pdf.exists() or not ref_text.is_dir():
                print(f"FAIL {sid}: missing {pdf if not pdf.exists() else ref_text}")
                failed = True
                continue
            cmd = [sys.executable, "-I", str(ROOT / "src/extract_text.py"), str(pdf), sid,
                   "--out", tmp] + (["--profile", profile] if profile else [])
            subprocess.run(cmd, check=True, capture_output=True)
            diffs = differing(ref_text, pathlib.Path(tmp) / "text" / sid)
            n = len(list(ref_text.iterdir()))
            if diffs:
                failed = True
                print(f"FAIL {sid}: {len(diffs)} of {n} pages differ, e.g. {diffs[:5]}")
            else:
                print(f"OK   {sid}: {n} pages identical")
            # The index reads page text from the same home: use the reference text.
            home = pathlib.Path(tmp) / f"idx-{sid}"
            (home / "text").mkdir(parents=True)
            os.symlink(ref_text, home / "text" / sid)
            cmd = [sys.executable, "-I", str(ROOT / "src/build_book_index.py"), str(pdf), sid,
                   "--out", str(home)] + (["--profile", profile] if profile else [])
            subprocess.run(cmd, check=True, capture_output=True)
            for made in sorted((home / "index" / sid).iterdir()):
                want = ref / "index" / sid / made.name
                old = want.read_text(encoding="utf-8").replace(
                    "generated by scripts/build_index.py", "generated by src/build_book_index.py",
                    1) if want.exists() else None
                if old != made.read_text(encoding="utf-8"):
                    failed = True
                    print(f"FAIL {sid}: index/{made.name} differs from {want}")
                else:
                    print(f"OK   {sid}: index/{made.name} identical")
        if not check_epubs(tmp):
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
