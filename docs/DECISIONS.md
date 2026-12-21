# Decisions Index

Append-only. **One ROW per locked decision** — when, what, why (including what
was rejected), and a pointer to where the argument lives in full. When a decision
locks, add a row; when one is superseded, strike it (`~~...~~`) or mark it
`SUPERSEDED <date>` in place and add the successor — don't delete history.

**What a row owes you:**

1. ⚠️ **EVERY ROW CARRIES A POINTER TO A DOC** — not only to code. Code moves;
   the argument has to live somewhere prose can hold it.
   `scripts/check_doc_citations.py` checks that every pointer resolves.
2. **The row is a self-contained summary** and may paraphrase the argument.
3. **The pointer is the authority.** When a row and its target disagree, the
   target wins and the row gets fixed.
4. **A row names the test that protects it**, or carries `[unverifiable]`.
   `scripts/check_decisions_log.py` enforces this on the merge gate (and that a
   superseded row is marked where it stands).

| When | Decision | Full reasoning |
|------|----------|----------------|
| 2026-11-30 | **The Gmail reader and the council email digest live here**, as the first standalone module. This replaces the server-ops decision of 2026-10-14, which came before this project existed. The OAuth token goes in the server-ops `gmail/` config folder, already denied to sessions; cron reads it, and the owner runs consent by hand. Raw mail stays outside git. Summaries come from a tool-less `claude -p`. Cron runs through server-ops stamp/health. job-search reads the output files only. Rejected: keeping it in server-ops (duplicates the digest stages, needs a second OAuth client), and a token under a knowledge-distillery config folder (no deny rule covers it). [unverifiable] | `docs/SPEC_email_source.md` |
| 2026-12-08 | **The textbook-to-reference converter is a module in knowledge-distillery**, not a separate repo, so textbook text can later feed the audio and report modules. Raw books and conversion live on the owner's laptop; only compact output may go to the box. Converted text is copyrighted and never enters this public repo. Rejected: its own repo like civic docs index (too niche to stand alone). [unverifiable] | `session-summary/archive/2026-12-08.md` |
| 2026-12-10 | **Sibling projects share homes, a format and tools** (`docs/SIBLINGS.md`): civic documents live in civic-docs-index, tutoring material in tutoring-sources, the owner's learning books and feeds here. One format (manifest with sha256, a text file per page, `toc.md`, FTS5 search CLI). Text extraction is owned by tutoring-sources (extraction owner SUPERSEDED 2026-12-14: moves here), OCR and search by civic-docs-index; others reuse them and ask before building their own. Channel: `SendMessage`, else a TODO line by PR. So the textbook converter becomes a layout plus reused tools, not new code. Rejected: putting the owner's learning books in tutoring-sources (it is scoped to the tutoring sites and has student-notes rules). [unverifiable] | `docs/SIBLINGS.md` |
| 2026-12-10 | **AI safety is the first feed focus.** The feed modules start with AI safety sources; the private `ai-safety` project is the main reader of the digests and owns the filter profile, and the two talk on the sibling channel. Other topics reuse the pipeline later. The unstarted `ai-safety-discourse` repos are folded in here and archived. AMENDED 2026-12-18: the news module starts with the Alberta breach story; AI safety follows on the same pipeline. [unverifiable] | `docs/SPEC_ai_safety_focus.md` |
| 2026-12-11 | **Sibling tool owners log method changes** (`docs/SIBLINGS.md` §3): each owner keeps a dated method-changes log in its own repo and messages readers when output text would change; every `manifest.csv` row records `extractor` and `extractor_commit`. Rejected for now: one central method log in `knowledge-distillery-data` (the owner may still pick it). [unverifiable] | `docs/SIBLINGS.md` |
| 2026-12-14 | **Textbook tools move to knowledge-distillery** (owner): extraction (`extract_text.py`), the book index (`build_index.py`) and the reading EPUB (`build_epub.py`) leave tutoring-sources and are generalized here, with book-specific tables as per-book profiles, because chemistry, physics and math sims and the owner's own books all need them. tutoring-sources stays the home of tutoring source text; civic-docs-index keeps OCR and search. The handover lands only when this repo's port re-extracts Nelson Chemistry 12 byte-identical to tutoring-sources at `84fb2b0`. Supersedes the extraction line of the 2026-12-10 siblings row. Rejected: keeping the tools with chemistry-sim/tutoring-sources (every sim would reuse a chemistry-tuned script from a repo scoped to tutoring). [unverifiable] | `docs/SIBLINGS.md` |
| 2026-12-18 | **The news module is general and starts with one story, the Government of Alberta data breach (Azur), tracked fact by fact.** Source tier sets status (A confirms, B reports, C claims, D is a lead only); a status only rises; contradictions are declared by hand in the story file; relevant items that match nothing are listed, not dropped. Keyword matching for now, checked against a plain Claude search at the owner's check-ins. AI safety becomes a later topic on the same pipeline: this amends the 2026-12-10 row. Rejected: AI safety first (the owner picked a live story to practise claim tracking). Cites `test_replay_reproduces_each_status_transition_in_order`. | `docs/SPEC_news.md` |
