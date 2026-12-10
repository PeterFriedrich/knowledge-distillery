# TODO

The source of truth for what's left. Read first every session; update in place.

**Format contract** (`tools/todo_archive.py` depends on it): top-level items are
`- [ ]` / `- [x]` lines directly under `## Open work`; `###` sub-headings may
group them; closed items are moved to `docs/TODO_archive.md` by the tool, which
leaves a one-line stub under `## Done`. An open item can be stale — reproduce the
symptom and re-measure the stated cause before acting on it.

## Open work

- [ ] **Decide what runs on the laptop vs the Oracle box, and how the feed is served.** Large or temporary work (TTS, raw audio, big downloads) probably runs on the owner's laptop; the box has ~6 GB free disk shared by every project. A GitHub Pages feed is public: on the free plan Pages publishes only from a public repo, so the "private" feed is unlisted at best, and audio committed to the repo is visible in its history. Narrating others' reports and serving them publicly is republishing. Options seen: unlisted Pages deployed through Actions (audio not in the repo), serving the feed from the box behind a token (a server-side port/tunnel decision for `server`), or narrating only redistributable reports. Owner, 2026-11-26: settle this during the laying-down work, by what actually fits. Done when the split and the feed route are a `docs/DECISIONS.md` row and the README's Constraints match.

- [ ] **Textbook-to-reference converter (proposed 2026-12-08; re-scoped 2026-12-10).** Turn the owner's ML/engineering textbooks into page text a Claude Code session can search. Re-scoped by `docs/SIBLINGS.md`: no converter of our own. Books go to `knowledge-distillery-data` in the tutoring-sources layout, extracted with tutoring-sources' `scripts/extract_text.py`, OCR and search from civic-docs-index. The earlier Docling/Marker plan (session-summary 2026-12-08) is dropped unless those tools fail on a book; ask their owners first. Build starts once the owner names the formats and links his laptop. Converted text is copyrighted, so it never goes in this public repo.

### Waiting on the owner

- [ ] **Parked (owner, 2026-12-08): pick the email route for the Gmail reader.** Recommendation on the table: newsletters forward (Gmail filter) to a second, dedicated Gmail, read with Personal-mode OAuth `gmail.readonly`, so a leaked token exposes only forwarded mail. Fallback: IMAP app password on that second account (can also send mail). Rejected for cost: Cloudflare Email Routing and a mail server on the box (both need a paid domain). `docs/SPEC_email_source.md` gets updated once he picks · since 2026-12-01

- [ ] **Owner runs:** `copy the existing reportcast code (v0.2) into ~/knowledge-distillery/reportcast/ on the box, or push it to a branch named reportcast-v0.2 on PeterFriedrich/knowledge-distillery` — it isn't on the box or GitHub yet, and the project's first module can't be built without it · confirm: `ls ~/knowledge-distillery/reportcast/ || gh api repos/PeterFriedrich/knowledge-distillery/branches/reportcast-v0.2 --jq .name` · blocks all build work, no deadline · since 2026-11-26

## Done
