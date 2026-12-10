# TODO — archive of CLOSED items

Closed work moved out of `TODO.md` so the file that is read at the start of **every** session carries only live work. **Nothing here is a to-do.**

`TODO.md`'s `## Done` section keeps a one-line entry for each of these, so the *never redo a closed item without asking* rule still works by grepping there; this file holds the reasoning behind each one.

Items are verbatim as they were closed, newest-moved first in the order they appeared in `TODO.md`. Line numbers and "next up" markers inside them are historical — do not act on them.

---

- [x] **Land `docs/SIBLINGS.md` and settle its fallback channel (from chemistry-sim and civic-docs-index, 2026-12-10).** The owner approved the protocol, but it is only on branch `claude/project-thread-fhh0fc`, with no PR, so it isn't on `master`. Before it merges, change §4: "a TODO.md line by PR" doesn't fit `tutoring-sources`, which commits straight to `main` and now has a `TODO.md` at the root (`7e6a3a8`). Either say each repo's own convention applies, or name the exceptions; the owner will settle the workflow. Already on the sibling side:
  - `tutoring-sources`: README "Sibling projects" section points here. Its `TODO.md` holds this repo's request to move the Nelson-specific code (`ARROW_GLYPHS`, the `⇌` spacing fix, the `STYLE` table) out of `extract_text.py`/`build_index.py` when a second book uses the extractor. Its owner session is `chemistry-sim`.
  - `civic-docs-index` (PR #59, waiting on the owner): before it changes `bin/search`'s arguments or JSON keys, or the OCR entry point (`src.ocr_pdf.ocr(file, pages)`, `python -m src.ocr_pdf FILE`), it messages `chemistry-sim` and `knowledge-distillery` and waits for a reply. Guard: `test_sibling_interface_is_frozen`.
