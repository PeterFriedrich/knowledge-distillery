# Method changes

A dated line for every change to how the textbook tools turn a PDF into text,
an index or an EPUB: `src/extract_text.py`, `src/build_book_index.py`,
`src/build_epub.py` and the profiles in `src/book_profiles/`. Each line gives
the commit and whether rebuilding would change the output. When it would
change page text (`text/`), `toc.md`/`examples.md`, or the `text/` or
`manifest.csv` layout, also message each reader session (`chemistry-sim`) with
the commit and what changed. Rule: `docs/SIBLINGS.md` §3.

Newest first.

- 2026-12-18 `343e8bc`: `build_book_index.py` (outline toc) writes an unknown
  printed page as `?`, so `[––149]` becomes `[?–149]` and `[–––]` becomes
  `[?–?]`. Chem 11 toc.md changes on 54 of 135 lines, the marker only. Chem 12
  toc.md and examples.md and Kleppmann toc.md unchanged (verify tool); profile
  `nelson_chem12` keeps its own `–` fallback, which no Chem 12 page reaches.
  Page text and EPUBs unchanged.

- 2026-12-17 `5241e0b`: `build_epub.py` no longer drops a row equal to the
  previous kept row (it hit 262 rows in Chem 12 and 217 in Chem 11, all real
  text elsewhere on the page: diagram labels such as "H" or "(aq)", repeated
  "GO www.science.nelson.com" cues), and an opacity-0 fill no longer hides the
  text under it (no case in the three books). EPUB output changes: Nelson Unit 5
  on p0677, p0693 and p0729; Chapter 7 unchanged. Page text and index unchanged.

- 2026-12-17 `5892baa`: `extract_text.py` maps Mathematical Pi H9267 = ρ and
  H6188 = vector arrow (written as U+20D7 after its letter), and drops H20902,
  a brace; profile `nelson_chem11` drops EuropeanPi-Two `L54146`, also a
  brace. Chem 11 text changes on p0518, p0605 and p0669 only (four `\x02`
  become ρ or arrows; three brace-only lines become empty), and has no
  unmapped characters left. Chem 12 and Kleppmann unchanged (verify tool).
  `b346e6e`: `build_epub.py` resolves the arrow too, a small raised arrow is never
  a script mark, and a leaked U+FFFC counts as unmapped.
- 2026-12-17 `c6dc83c`: `extract_text.py` drops invisible text (render mode
  3, neither filled nor stroked) when the profile sets `SKIP_INVISIBLE_TEXT`;
  new profile `ios_scan` sets it, for iOS scans whose hidden OCR layer misreads
  handwriting. Output unchanged without that profile (Nelson keeps its hidden
  layers; verify tool identical). With `--profile ios_scan`, tutoring-sources'
  Chem 30 electrochem notes lose 38 misread lines on pp. 2–6 and nothing else.
  `2728ad4`: the run prints the pages that lost hidden text (with character
  counts) and any line mixing drawn and hidden spans, to check by hand.
- 2026-12-17: **the log moves here from tutoring-sources** (README "Method
  changes"), with the tools (`docs/DECISIONS.md` 2026-12-14). Lines up to
  2026-12-10 are copied from there; their commits are in tutoring-sources.
  `tools/verify_textbook_port.py` checks the port against tutoring-sources at
  `84fb2b0`.
- 2026-12-17 `d334136`: `build_epub.py` HTML-escapes the page label in page
  text and alt attributes. Nelson output unchanged (its footer numbers are
  digits).
- 2026-12-17 `a979d5f`: `build_epub.py` seeds the EPUB uid with
  `--first`/`--last` when given. Changes the identifier of partial builds only.
  Pages outside the PDF, and a heading with no page range, now exit with a
  message.
- 2026-12-17 `4668c95`: `build_epub.py` ported with `--home`, `--first` and
  profiles; Nelson's body font and margin column move to `nelson_chem12`. Two
  output changes, EPUB only: a page with no footer number is named from the
  PDF page label (Nelson p0642: "PDF page 642" → "Page 647"), and U+2010
  line-break hyphens rejoin when the word appears unbroken in the same build
  (Kleppmann). Without a profile, body text is the commonest font family and
  there are no sidebars.
- 2026-12-16 `87c4522`: `build_index.py` ported as `build_book_index.py`;
  Nelson Chem 12's style table moves to `nelson_chem12`. Its `toc.md` and
  `examples.md` change only in the generator name in the header comment.
  New: a book without a style profile gets `toc.md` from the PDF outline, with
  printed pages from PDF page labels or a profile's `PRINTED_PAGE`
  (`nelson_chem11`).
- 2026-12-14 `15db9b0`: `extract_text.py` ported with `--out` and profiles;
  Nelson's ArrowFont map and `⇌` spacing move to profile `nelson`. Page text
  unchanged: Nelson (820 pages) and Kleppmann (613) byte-identical.
- 2026-12-10 `8d02e88` (tutoring-sources): Nelson's ArrowFont glyph maps to `⇌` (`ARROW_GLYPHS`), with a space after it. Changes page text.
- 2026-12-10 `fd9559e` (tutoring-sources): `build_index.py` writes `index/<source_id>/` (`toc.md`, `examples.md`) from Nelson's type styles (`STYLE`). Page text unchanged.
- 2026-12-10 `57234ec` (tutoring-sources): extraction moves to PyMuPDF; superscripts and subscripts become `^{...}` and `_{...}`. Changes page text.
- 2026-12-10 `e4fc977` (tutoring-sources): Mathematical Pi glyph codes map to characters. Changes page text.
- 2026-12-10 `282f717` (tutoring-sources): first extraction script and the Nelson text layer (820 pages).
