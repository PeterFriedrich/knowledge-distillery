# TODO

The source of truth for what's left. Read first every session; update in place.

**Format contract** (`tools/todo_archive.py` depends on it): top-level items are
`- [ ]` / `- [x]` lines directly under `## Open work`; `###` sub-headings may
group them; closed items are moved to `docs/TODO_archive.md` by the tool, which
leaves a one-line stub under `## Done`. An open item can be stale — reproduce the
symptom and re-measure the stated cause before acting on it.

## Open work

- [ ] **First feed focus: AI safety (owner, 2026-12-10).** Build the first collect → filter → digest path for AI safety sources, with the private `ai-safety` project as the main reader and the owner of the filter profile. Plan and candidate sources: `docs/SPEC_ai_safety_focus.md`. Filter profile agreed 2026-12-11: `FILTER_PROFILE.md` on master of `PeterFriedrich/ai-safety` (private; PR #21); each digest entry names the `CANDIDATES.md` row it touches; ai-safety messages us when the profile changes. Next: propose the ingest module (check each candidate feed's URL and terms), then agree the digest folder with the ai-safety session. Done when one AI safety digest lands in `knowledge-distillery-data` and ai-safety has read it.

- [ ] **Decide what runs on the laptop vs the Oracle box, and how the feed is served.** Large or temporary work (TTS, raw audio, big downloads) probably runs on the owner's laptop; the box has ~6 GB free disk shared by every project. A GitHub Pages feed is public: on the free plan Pages publishes only from a public repo, so the "private" feed is unlisted at best, and audio committed to the repo is visible in its history. Narrating others' reports and serving them publicly is republishing. Options seen: unlisted Pages deployed through Actions (audio not in the repo), serving the feed from the box behind a token (a server-side port/tunnel decision for `server`), or narrating only redistributable reports. Owner, 2026-11-26: settle this during the laying-down work, by what actually fits. Done when the split and the feed route are a `docs/DECISIONS.md` row and the README's Constraints match.

- [ ] **Later, maybe: bring the extract, OCR and search machinery into knowledge-distillery, then wrap it as an MCP server (owner, 2026-12-13).** Text extraction has since moved here (`src/extract_text.py`, DECISIONS 2026-12-14, handed over 2026-12-17); `docs/SIBLINGS.md` §3 still gives OCR (`src/ocr_pdf.py`) and FTS5 search (`src/build_index.py`, `src/search.py`) to civic-docs-index. Moving them here would let one MCP server serve every Claude session the books and documents. Not started. Doing it first means revising the ownership rules in `docs/SIBLINGS.md` with the tutoring-sources and civic-docs-index sessions, and a plan to the owner (new module). Done when either a revised `docs/SIBLINGS.md` plus a `docs/DECISIONS.md` row moves the tools here, or the owner drops the idea.

- [ ] **`src/extract_text.py`: skip invisible text (render mode 3) as a profile option (from tutoring-sources' TODO, moved with the tools 2026-12-17).** iOS-scanned student notes carry a hidden OCR layer, and its wrong handwriting reads get mixed into page text; found by chemistry-sim 2026-12-12 before extracting `chem30-unit-b-electrochem-notes`. Skip spans with `type == 3` (`get_texttrace`) or an equivalent flag, but only when a profile asks: Nelson Chem 12 has hidden text layers (p0747), so a global skip breaks `tools/verify_textbook_port.py`. Done when a profile flag exists, a test shows hidden text dropped with it and kept without it, and the verify tool stays OK.

- [ ] **Nelson Chem 11: three unmapped Mathematical Pi glyphs and the bare appendix pages (from chemistry-sim's report, 2026-12-16).** Glyphs H20902, H6188 and H9267 have no mapping; chemistry-sim's guesses are unverified, so read their outlines first (crop p669 and p518) and map them in profile `nelson_chem11` or the shared `nelson` maps. Pages p0698–p0699 come out one word per line. Mapping a glyph changes Chem 11 page text: add a `docs/METHOD_CHANGES.md` line and tell chemistry-sim with the commit.

- [ ] **`src/build_book_index.py`: show an unknown printed page as `[?–149]` (chemistry-sim's suggestion, 2026-12-16).** Today it renders as `[––149]` / `[–––]`. Change `label` in `outline_toc`. This changes Chem 11's toc.md, so add a method-change line and tell chemistry-sim. Optional.

- [ ] **The owner's remaining books and their search (left from the converter item, closed 2026-12-17).** Kleppmann is in `knowledge-distillery-data` with text and toc.md. Still to do: learn the formats of the remaining books (text layer or scan; OCR is civic-docs-index's), and FTS5 search over `text/` from civic-docs-index (`docs/SIBLINGS.md` §3), asking its owner first. Converted text is copyrighted, so it never goes in this public repo.

### Waiting on the owner

- [ ] **Owner runs:** archive `PeterFriedrich/ai-safety-discourse` and `PeterFriedrich/ai-safety-discourse-data` on GitHub (Settings → Archive this repository); folded into this project 2026-12-10, nothing was built there · confirm: `gh api repos/PeterFriedrich/ai-safety-discourse --jq .archived` · no deadline · since 2026-12-10

- [ ] **Parked (owner, 2026-12-08): pick the email route for the Gmail reader.** Recommendation on the table: newsletters forward (Gmail filter) to a second, dedicated Gmail, read with Personal-mode OAuth `gmail.readonly`, so a leaked token exposes only forwarded mail. Fallback: IMAP app password on that second account (can also send mail). Rejected for cost: Cloudflare Email Routing and a mail server on the box (both need a paid domain). `docs/SPEC_email_source.md` gets updated once he picks · since 2026-12-01

- [ ] **Owner runs:** `copy the existing reportcast code (v0.2) into ~/knowledge-distillery/reportcast/ on the box, or push it to a branch named reportcast-v0.2 on PeterFriedrich/knowledge-distillery` — it isn't on the box or GitHub yet, and the project's first module can't be built without it · confirm: `ls ~/knowledge-distillery/reportcast/ || gh api repos/PeterFriedrich/knowledge-distillery/branches/reportcast-v0.2 --jq .name` · blocks all build work, no deadline · since 2026-11-26

- [ ] **`src/build_epub.py`: two silent drops, pre-existing in the ported code (found by /code-review on the step 3 PR, 2026-12-17).** (1) `page_items` treats a fill with opacity 0 as opaque (`(d.get("fill_opacity") or 1) > 0.9`), so text drawn before an invisible shape is dropped as hidden. (2) A row whose text equals the previous kept row is dropped (`plain == last`, and `last` spans blocks), so genuine repeats in a list or table vanish. Both break "no silent data drops"; fixing either changes Nelson EPUB output, so re-run `tools/verify_textbook_port.py` and record the change.

## Done

Closed items moved out of `## Open work` live in **`docs/TODO_archive.md`** — one line each below, reasoning there.

- [x] **Textbook-to-reference converter (proposed 2026-12-08; re-scoped 2026-12-10).** — CLOSED 2026-12-17 · `docs/TODO_archive.md`

- [x] **Land `docs/SIBLINGS.md` and settle its fallback channel (from chemistry-sim and civic-docs-index, 2026-12-10).** — 2026-12-10 · `docs/TODO_archive.md`
