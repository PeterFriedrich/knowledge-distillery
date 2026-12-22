# First feed focus: AI safety

Decided 2026-12-10 by the owner. Nothing is built yet.

**Amended 2026-12-18:** the feed pipeline starts as a general news module
whose first story is the Alberta government breach (`docs/SPEC_news.md`). AI
safety becomes a later topic on that pipeline: its sources become a source
registry and its filter profile a story or topic file there.

## Decision

The first topic the feed modules collect, filter and digest is **AI safety**.
Other topics come later and reuse the same pipeline with their own source
list and filter profile.

## Who reads the digests

- **The owner**, as text or through reportcast as audio.
- **`ai-safety`** (private repo and box session): the owner's AI safety
  research and contribution project. It is the main downstream reader: new
  papers, lab framework changes, incidents and podcast episodes feed its
  research notes and candidate list.

## How the two projects talk

Both ways, on the sibling channel (`SendMessage` between live box sessions,
otherwise a `TODO.md` line in the other repo by PR; no GitHub issues):

1. **knowledge-distillery → ai-safety:** digests and per-item notes are
   written to `knowledge-distillery-data` (private), under `ai-safety/`
   (layout below). ai-safety reads them there; nothing is copied into its repo except
   the notes it writes itself. A digest that touches one of ai-safety's open
   candidates says which one.
2. **ai-safety → knowledge-distillery:** the filter profile, i.e. what counts
   as relevant. ai-safety owns the list of the owner's current questions and
   directions; this project reads it and does not keep its own copy. When
   ai-safety's direction changes, it tells this project.

**The `ai-safety/` section** (owner, 2026-12-22) holds everything relevant we
find, whether or not a digest found it:

- `ai-safety/README.md`: one row per item, with its link, why it matters, the
  profile topic, and where its full text and note are.
- `ai-safety/notes/`: summaries worth keeping, and later the digests.
- Full text stays in `text/<source_id>/` like every other source, so existing
  citations keep working.

This project writes there. ai-safety asks for additions by message. When the
owner asks about an AI safety post or episode, save its text and summary there
and add the row.

Public/private line: this repo is public, so it holds the pipeline and the
source list only. Item text, digests and anything from ai-safety's notes stay
in the private repos.

## Candidate sources (not yet checked)

Feed URLs, licences and whether full text or only a summary may be kept are
checked when the ingest module is built. Starting list:

- Podcasts: 80,000 Hours, AXRP, and similar interview shows (transcripts where
  published).
- Forums: Alignment Forum, LessWrong and EA Forum posts tagged AI safety.
- Lab and institute blogs: Anthropic, OpenAI, Google DeepMind safety, METR,
  UK AISI, Apollo, Redwood.
- Newsletters: e.g. the AI Safety Newsletter and Import AI (through the parked
  Gmail reader, `docs/SPEC_email_source.md`, or their RSS where offered).
- Papers: arXiv new submissions matching the filter profile.
- Later, if the owner wants: Discord servers he is in (carried over from
  `ai-safety-discourse`).

## ai-safety-discourse is folded in

Owner, 2026-12-10: the AI safety feed reader lives here, not in
`ai-safety-discourse` (public) and `ai-safety-discourse-data` (private). Both
were the bare project template with nothing built, so nothing moves; the owner
archives them on GitHub. Its one scope idea not already above, Discord
servers, is in the source list.

## Open

- Digest cadence (daily vs weekly) and length.
