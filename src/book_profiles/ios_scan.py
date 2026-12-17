"""Profile for PDFs scanned on iOS (Notes, Files): drop the hidden OCR layer.

iOS lays an invisible text layer (render mode 3) over handwriting, and its
reads are wrong. Typed text in the same PDF is drawn and stays. Checked on
tutoring-sources chem30-unit-b-electrochem-notes (2026-12-17): hidden text only
on pp. 2-6, the handwritten fill-ins. `--profile ios_scan` for extraction;
src/build_epub.py ignores the flag and keeps hidden text.
"""
SKIP_INVISIBLE_TEXT = True
