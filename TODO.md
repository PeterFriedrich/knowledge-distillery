# TODO

The source of truth for what's left. Read first every session; update in place.

**Format contract** (`tools/todo_archive.py` depends on it): top-level items are
`- [ ]` / `- [x]` lines directly under `## Open work`; `###` sub-headings may
group them; closed items are moved to `docs/TODO_archive.md` by the tool, which
leaves a one-line stub under `## Done`. An open item can be stale — reproduce the
symptom and re-measure the stated cause before acting on it.

**Item IDs** (`tools/todo_ids.py`, checked by `tests/test_todo_ids.py`): each
item line starts `- [ ] **T-12. Title.**`. An ID is never reused or renumbered,
and the `## Done` stub keeps it. `python tools/todo_ids.py --next` gives the next
free one; `--assign` numbers items that have none (the check is off until a repo's
first ID). Sub-steps are cited as
"T-12 step 3". `Owner runs:` lines take no ID.

**By-hand actions** only the owner can do (a command a session's permissions
block, a settings change) go under `### Waiting on the owner`, the last group in
`## Open work`, one line each, so they can be collated across repos with
`grep -n '^- \[ \] \*\*Owner runs:'` (anchored, so this example doesn't match):
``- [ ] **Owner runs:** `<command or action>` — why · confirm: `<check>` · urgency · since YYYY-MM-DD``
The SessionStart hook lists the open ones; run each `confirm:` check and tick
the lines that pass.

## Open work

- [ ] **News radar: spot new stories (asked for by `security`, 2026-12-29).** Plan with source checks and five owner decisions: `docs/PLAN_news_radar.md`. Nothing is built until the owner answers; `security` reviews the attacker-claims part before it is built. Done when the first radar list has been posted, or the owner drops it.

- [ ] **Next: try to get transcripts for the 80,000 Hours podcast (owner, 2026-12-23).** Not checked yet: whether the feed or the episode pages carry full transcripts, how far back, and what the site's robots.txt and terms allow. Text is copyrighted, so it goes in git-ignored `data/raw/` or the private data repo, never here. Done when one episode's full transcript is saved, or this item says why it can't be.

- [ ] **News module: the later PRs (owner, 2026-12-18; daily timer live).** Spec: `docs/SPEC_news.md`. First real run done by hand 2026-12-23: 11 of 13 fetched sources worked, 22 items stored, issue #1 opened in `knowledge-distillery-data` with the Dec 14 statement shown as contradicted, backup pushed. A dry run straight after had nothing to post. Emails work through a bot comment (owner confirmed 2026-12-23). The daily timer runs at 13:00 UTC; the first run (2026-12-24) posted, emailed and pushed its backup, checked the same day. It has no `news-run` check on healthchecks.io, so a run that never starts emails nobody (owner to decide). The two sources that kept failing are rerouted (2026-12-23): Canadian Press is `manual`, with CityNews Edmonton added as an outlet that carries its copy, and Nova Scotia news is read from its index page. CBC and BNN are `manual` too (owner, 2026-12-23), so the outlets fetched automatically are Global, CityNews Edmonton and Western Standard. Later PRs, in order: snapshot diffs of official pages; an Azur watch for other Canadian targets; fuzzy wire dedupe; precision scoring written up from the check-ins.

- [ ] **First feed focus: AI safety (owner, 2026-12-10).** Build the first collect → filter → digest path for AI safety sources, with the private `ai-safety` project as the main reader and the owner of the filter profile. Plan and candidate sources: `docs/SPEC_ai_safety_focus.md`. Filter profile agreed 2026-12-11: `FILTER_PROFILE.md` on master of `PeterFriedrich/ai-safety` (private; PR #21); each digest entry names the `CANDIDATES.md` row it touches; ai-safety messages us when the profile changes. Next: propose the ingest module (check each candidate feed's URL and terms), then build it; digests go in `ai-safety/notes/` in `knowledge-distillery-data`, whose `ai-safety/README.md` lists every item kept (2026-12-22). Done when one AI safety digest lands in `knowledge-distillery-data` and ai-safety has read it.

- [ ] **Podcasts in: follow shows, get transcripts, digest what's new (raised with the owner 2026-12-22; scope not agreed).** First show: LessWrong (Curated & Popular), which reads out LessWrong posts. The owner wants summaries on demand, to work through the backlog on their phone: `src/lesswrong_episode.py` finds an episode by title words and saves the full post (2026-12-22). Second show: Speaking Municipally (Taproot Edmonton); its feed `https://feeds.transistor.fm/speaking-municipally` links a transcript for every episode since late November 2025 and 14 older ones, so it needs no tool. First summary given 2026-12-22; the owner wants its length to follow how much the episode holds. No regular digest: the owner requests episodes (2026-12-22). Not agreed: where summaries are kept, and other shows (AXRP is a candidate in `docs/SPEC_ai_safety_focus.md`; 80,000 Hours has its own item above). Next: the owner names a LessWrong episode; adjust that format from it. Done when the owner has used the LessWrong tool on a real episode.

- [ ] **Decide what runs on the laptop vs the Oracle box, and how the feed is served.** Large or temporary work (TTS, raw audio, big downloads) probably runs on the owner's laptop; the box has 109 GB free (2026-12-22), shared by every project. A GitHub Pages feed is public: on the free plan Pages publishes only from a public repo, so the "private" feed is unlisted at best, and audio committed to the repo is visible in its history. Narrating others' reports and serving them publicly is republishing. Options seen: unlisted Pages deployed through Actions (audio not in the repo), serving the feed from the box behind a token (a server-side port/tunnel decision for `server`), or narrating only redistributable reports. Owner, 2026-11-26: settle this during the laying-down work, by what actually fits. Done when the split and the feed route are a `docs/DECISIONS.md` row and the README's Constraints match.

- [ ] **Later, maybe: bring the extract, OCR and search machinery into knowledge-distillery, then wrap it as an MCP server (owner, 2026-12-13).** Text extraction has since moved here (`src/extract_text.py`, DECISIONS 2026-12-14, handed over 2026-12-17); `docs/SIBLINGS.md` §3 still gives OCR (`src/ocr_pdf.py`) and FTS5 search (`src/build_index.py`, `src/search.py`) to civic-docs-index. Moving them here would let one MCP server serve every Claude session the books and documents. Not started. Doing it first means revising the ownership rules in `docs/SIBLINGS.md` with the tutoring-sources and civic-docs-index sessions, and a plan to the owner (new module). Done when either a revised `docs/SIBLINGS.md` plus a `docs/DECISIONS.md` row moves the tools here, or the owner drops the idea.

- [ ] **The owner's remaining books and their search (left from the converter item, closed 2026-12-17).** Kleppmann is in `knowledge-distillery-data` with text and toc.md. Still to do: learn the formats of the remaining books (text layer or scan; OCR is civic-docs-index's), and FTS5 search over `text/` from civic-docs-index (`docs/SIBLINGS.md` §3), asking its owner first. Converted text is copyrighted, so it never goes in this public repo.

### Waiting on the owner

- [ ] **Owner runs:** archive `PeterFriedrich/ai-safety-discourse` and `PeterFriedrich/ai-safety-discourse-data` on GitHub (Settings → Archive this repository); folded into this project 2026-12-10, nothing was built there · confirm: `gh api repos/PeterFriedrich/ai-safety-discourse --jq .archived` · no deadline · since 2026-12-10

- [ ] **Parked (owner, 2026-12-08): pick the email route for the Gmail reader.** Recommendation on the table: newsletters forward (Gmail filter) to a second, dedicated Gmail, read with Personal-mode OAuth `gmail.readonly`, so a leaked token exposes only forwarded mail. Fallback: IMAP app password on that second account (can also send mail). Rejected for cost: Cloudflare Email Routing and a mail server on the box (both need a paid domain). `docs/SPEC_email_source.md` gets updated once he picks · since 2026-12-01

- [ ] **Owner runs:** `copy the existing reportcast code (v0.2) into ~/knowledge-distillery/reportcast/ on the box, or push it to a branch named reportcast-v0.2 on PeterFriedrich/knowledge-distillery` — it isn't on the box or GitHub yet, and the project's first module can't be built without it · confirm: `ls ~/knowledge-distillery/reportcast/ || gh api repos/PeterFriedrich/knowledge-distillery/branches/reportcast-v0.2 --jq .name` · blocks all build work, no deadline · since 2026-11-26

- [ ] **`src/build_epub.py`: leftovers from the silent-drops review (PR for `5241e0b`, 2026-12-17).** (1) Text drawn twice in the same place (overprint, fake bold) is joined into one row as "XX" when its lines overlap, and would print twice if it lands in separate blocks; none seen in Chem 12, Chem 11 or Kleppmann, so first find a book that does it. (2) Diagram labels outside `figure_regions` ("H", "CH3", "(aq)", "e–") show as loose paragraphs; the removed dedupe used to hide some of them at random. Widen the regions, don't drop text. (3) A span counts as hidden only if an opaque fill wholly `contains` its bbox; a white-out box a point smaller than the glyph box keeps the text. Each changes Nelson EPUB output: add to `OLD_EPUB_FIXES` in the verify tool and a METHOD_CHANGES line.

### Waiting on the owner

## Done

Closed items moved out of `## Open work` live in **`docs/TODO_archive.md`** — one line each below, reasoning there.

- [x] **`src/build_book_index.py`: show an unknown printed page as `[?–149]` (chemistry-sim's suggestion, 2026-12-16).** — CLOSED 2026-12-18 · `docs/TODO_archive.md`

- [x] **`src/build_epub.py`: two silent drops, pre-existing in the ported code (found by /code-review on the step 3 PR, 2026-12-17).** — CLOSED 2026-12-17 · `docs/TODO_archive.md`

- [x] **Nelson Chem 11: three unmapped Mathematical Pi glyphs and the bare appendix pages (from chemistry-sim's report, 2026-12-16).** — CLOSED 2026-12-17 · `docs/TODO_archive.md`

- [x] **`src/extract_text.py`: skip invisible text (render mode 3) as a profile option (from tutoring-sources' TODO, moved with the tools 2026-12-17).** — CLOSED 2026-12-17 · `docs/TODO_archive.md`

- [x] **Textbook-to-reference converter (proposed 2026-12-08; re-scoped 2026-12-10).** — CLOSED 2026-12-17 · `docs/TODO_archive.md`

- [x] **Land `docs/SIBLINGS.md` and settle its fallback channel (from chemistry-sim and civic-docs-index, 2026-12-10).** — 2026-12-10 · `docs/TODO_archive.md`
