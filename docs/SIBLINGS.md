# Sibling projects: who owns which source text, and which tool

Agreed by the owner 2026-12-10 (`docs/DECISIONS.md` row of that date). Three
projects on the box turn documents into text that Claude sessions read, and a
fourth (`ai-safety`) reads what this one produces. This is how they stay out
of each other's way. **Read it before building an
extractor, OCR step, search index, or a new home for source text.**

## 1. One home per kind of source

| Kind of source | Home (private text) | Owner session |
|---|---|---|
| Civic and municipal documents (council docs, bylaws, rate tables, annual reports) | `civic-docs-index-data` | `civic-docs-index` |
| Tutoring material: high school textbooks, answer keys, review packages, student notes | `tutoring-sources` | `chemistry-sim` (set it up); `physics-sim` and the other sims read and add |
| The owner's own learning books (ML, engineering), feeds, podcast transcripts, commissioned reports | `knowledge-distillery-data` | `knowledge-distillery` |

**Readers of our output.** `ai-safety` (private; box session `ai-safety`) reads
the AI safety digests this project writes to `knowledge-distillery-data`, and
owns the filter profile that decides what is relevant; it tells us when the
profile changes. The interface is `docs/SPEC_ai_safety_focus.md`.

A document goes to one home. A project that needs one held elsewhere reads it
there, or asks that home's owner to add it (civic-docs-index: its
`docs/WANTED.md`). Copies are not made across homes.

## 2. One format everywhere

So any session can read any home with the same habits:

- `manifest.csv`: one row per source file, with its `sha256`, so a
  re-extraction is checked against the same bytes, and the `extractor` and
  `extractor_commit` that made its text (§3). Source files (PDFs, scans)
  are never committed.
- Page text one file per PDF page, `text/<source_id>/p0012.txt` = PDF page 12,
  so a citation is `source_id` + page. (civic-docs-index predates this and
  keeps `=== page N ===` blocks in one file; same citation, no migration asked.)
- `index/<source_id>/toc.md`: chapter, section, page range. Read it before
  grepping a book.
- Search: SQLite FTS5 rebuilt from the text, with a JSON command line runnable
  from any folder, as in civic-docs-index `docs/SPEC_search.md`.

## 3. Each tool has one owner; the others reuse it

| Tool | Owner | Where |
|---|---|---|
| PDF text layer to page text for books with math and chemistry (sub/superscripts, math glyphs); book index (`toc.md`); reading EPUB | `knowledge-distillery` (owner, 2026-12-14; moved from `tutoring-sources` 2026-12-17) | `src/extract_text.py`, `src/build_book_index.py`, `src/build_epub.py`, per-book profiles in `src/book_profiles/` |
| PDF ingest for civic documents (check, keep, extract, record; plain text layer) | `civic-docs-index` | `src/ingest_pdf.py` |
| OCR fallback for image-only pages | `civic-docs-index` | `src/ocr_pdf.py` |
| FTS5 index and search CLI | `civic-docs-index` | `src/build_index.py`, `src/search.py`, `bin/search` |

Each existing pipeline keeps its own extractor; a new home or project picks the
one that fits its documents (books with formulas: knowledge-distillery; plain
prose: civic-docs-index). Before building a new extractor, OCR step or search,
message the tool's owner:
a fix or an option there beats a second copy here. A tool that a third project
needs is when it moves to a shared package, not before.

**Method changes are recorded, not just announced.** A tool owner keeps a
dated log of changes to how its tool turns sources into text, in its own repo
(a "Method changes" section of its README, or `docs/METHOD_CHANGES.md`): one
line per change with the commit, and whether re-extracting would change the
output text. When it would, the owner also messages each reader session
(`knowledge-distillery`, `chemistry-sim`). Each `manifest.csv` row records the
tool and commit that produced its text (`extractor`, `extractor_commit`), so a
home can list which sources a method change makes stale.

Where the logs are: the textbook tools' log is `docs/METHOD_CHANGES.md` here
(moved 2026-12-17 from the `tutoring-sources` README "Method changes", adopted
2026-12-11, `6ac5d67`, backfilled from 2026-12-10). civic-docs-index `docs/METHOD_CHANGES.md` (adopted
2026-12-11, PR #61, baseline `f6b6da5`). Its manifest gained `extractor` and
`extractor_commit` on 2026-12-11 (PR #62): `extractor_commit` may end
`-dirty` (uncommitted extraction edits or an unpinned pypdf) or `-unmerged`
(HEAD not on its origin/master); earlier rows stay blank, and a manifest
without the columns yet counts as blank.

## 4. The channel

- `SendMessage` to the owner session when it is live (`ListAgents` shows who
  is). This is civic-docs-index's existing convention; GitHub issues are not
  used, because they email the owner.
- Address a session only by its name in the "Other agents" list of
  `/home/opc/CLAUDE.md` (the rc-session `-n` name). This project's address is
  `knowledge-distillery`, the named tmux session `kd` in `~/knowledge-distillery`.
  Its claude.ai Project threads run under random names that vanish when the
  thread ends, so never address a thread except to answer a message it sent;
  a thread that needs an answer later asks for it at `knowledge-distillery`.
- When the owner session is not live, use that repo's own convention: a
  `TODO.md` line by PR here and in civic-docs-index; in `tutoring-sources`,
  which commits straight to `main`, a line in its root `TODO.md` committed to
  `main`. This waits on the owner, so anything urgent also goes to him.
- A change to this protocol is a PR to this file, and the change is sent to
  each owner session in the tables above and to `ai-safety`.
