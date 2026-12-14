#!/usr/bin/env python3
"""Local check: src/extract_text.py reproduces each reference book's page text byte for byte.

Usage: .venv/bin/python -I tools/verify_textbook_port.py

Runs on the box only: it needs the source PDFs, which are never committed.
A missing PDF or reference folder is a failure, not a skip. References:
nelson-chem12 as tutoring-sources made it at 84fb2b0 (the port's target),
kleppmann-ddia-2017 as made on 2026-12-14 from the same code.
Exit 0 when every book matches.
"""
import filecmp
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOME = pathlib.Path.home()
BOOKS = [  # (source_id, pdf, reference home, profile)
    ("nelson-chem12", HOME / "tutoring-sources/pdfs/nelson-chem12.pdf",
     HOME / "tutoring-sources", "nelson"),
    ("kleppmann-ddia-2017", ROOT / "data/raw/private/pdfs/kleppmann-ddia-2017.pdf",
     ROOT / "data/raw/private", None),
]


def differing(a, b):
    """Files missing on one side or differing (text folders are flat)."""
    c = filecmp.dircmp(a, b)
    out = [f"only in {a}: {n}" for n in c.left_only] + [f"only in {b}: {n}" for n in c.right_only]
    _, mismatch, errors = filecmp.cmpfiles(a, b, c.common_files, shallow=False)
    return out + mismatch + errors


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
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
