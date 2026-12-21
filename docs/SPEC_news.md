# News module: stories tracked fact by fact

Decided 2026-12-18 by the owner (`docs/DECISIONS.md` row of that date). First
story: the Government of Alberta data breach claimed by the Azur group,
December 2026. **Read before touching news fetch, ledger or digest.**

## Decision

- The news module is general: it follows stories the owner cares about. The
  Alberta breach is story one, chosen to practise tracking each fact from
  claimed to reported to confirmed. AI safety becomes a later topic on the
  same pipeline; this amends the 2026-12-10 "AI safety is the first feed
  focus" row (`docs/SPEC_ai_safety_focus.md`).
- Matching is by keyword for now. At check-ins the owner asks for, compare the
  ledger with a plain Claude search and list what the keywords missed; that
  list is also the precision check.
- Standard library only (`urllib`, `sqlite3`, `tomllib`, `xml.etree`).

## Files

| Path | What |
|---|---|
| `config/news/sources.toml` | Source registry: tier, domains, fetch kind, URL. A domain not listed is Tier D. |
| `config/news/stories/<id>.toml` | One story: `since`, the `relevant` gate, `hedges`, `[[fact]]` and `[[question]]` |
| `src/news_fetch.py` | Fetches sources into SQLite (`run`), or stores one item by hand (`add`) |
| `src/news_ledger.py` | Rebuilds each story's ledger from the stored items; `--labels` measures the matcher |
| `src/news_digest.py` | Writes the daily Markdown digest |
| `tests/test_news.py`, `tests/fixtures/news/` | Evals: a fixture timeline replayed with hand labels |

Private data, in `knowledge-distillery-data` (`data/raw/private/`), never in
this repo: the database `news/news.db` and the digests
`news/digests/YYYY-MM-DD.md` (a second run on one day appends to that day's
file). Fixtures in this repo are paraphrases of public
reporting, not copied article text.

## Source tiers

The tier of the **source** sets what a fact's status can become, not who is
speaking in it.

| Tier | Kind | Can make a fact |
|---|---|---|
| A | Official or primary (government pages, the privacy commissioner, CCCS, the minister's own posts) | CONFIRMED |
| B | Reliable reporting (Canadian Press, CBC, Global, BNN…) | REPORTED |
| C | Trackers of attacker claims (ransomware.live, WatchGuard) | CLAIMED |
| D | Aggregators and any unlisted domain | a lead only, never a status |

Fetch kinds: `feed` (RSS or Atom), `html_index` (an index page's matching
links), `page` (one page re-read every run), `ransomware_live` (its JSON API for
one group), `manual` (never fetched; added with `news_fetch.py add`), `none`
(listed only so its domains get a tier).
A `feed` or `html_index` link already stored is not fetched again; only `page`
sources are re-read. Entries are kept by headline: a Tier A headline passes on one of the story's
`follow` words, any other must pass the whole `relevant` test.

**Manual on purpose:** the minister's X posts (X can't be polled without a paid API),
National Observer (its robots.txt blocks named AI and media-monitoring bots;
we treat that as a no even though a generic agent is let in), CTV (no feed
found), ransomlook (no API found), breachsense (rendered by JavaScript). Google
News RSS is not used: its robots.txt disallows `/rss`. No Tor and no leak
sites, ever.

## Politeness

- robots.txt is read for our user agent and obeyed.
- Requests to one host are spaced by `delay_s` (5 s) or the host's
  Crawl-delay, whichever is longer.
- The user agent is generic (`news-digest/0.1 (personal, non-commercial)`):
  no project or owner name goes to outside sites.
- Every attempt is logged in `fetch_log`, and each run in `runs`.

## Storage

- One `items` row per distinct text. `text_hash` is taken on normalised
  text, so a syndicated wire copy found at another URL folds into the first
  row's `also_at` and keeps the best tier. A Canadian Press copy on a
  syndicator counts as CP only if the text carries the CP credit.
- A `page` source whose text changed becomes a new row, so a quiet edit to an
  official page shows up.
- Dates: a feed entry's own date; for an `html_index` link, the date printed
  just before it on the index (alberta.ca release pages carry none); else
  `page_date` (page metadata, then the first long-form date). An undated item
  takes its fetch time as first seen.

## Ledger rules

The ledger is never stored. It is rebuilt by replaying every item in the order
its source stated it, so a late-found older article lands in the right place
and the evals can replay a timeline.

- An item belongs to the story only if its whole text passes every group of
  `relevant` and it was stated on or after `since`.
- A fact matches a sentence when every `match` group hits within that sentence
  and no `exclude` pattern does. A sentence with a `hedges` pattern is hedged:
  an official "may include" shows as `CONFIRMED (may include)`.
- A status only rises. Weaker evidence later never lowers it.
- Contradictions are declared by hand: a fact with `reverses = "<id>"`, once
  stated by a Tier A source, marks the reversed fact CONTRADICTED, but only
  if some source had stated it.
- A relevant item that matches no fact goes to **Unmatched**. It is never
  dropped.
- Questions are answered by facts (`answered_by`, or `partial`).

## Digest

Sections, in order: what changed since the last digest; contradictions (a new
one is marked NEW); the status table; open questions (answered, partial,
open); unmatched items; Tier D leads; the last fetch run, with failures. Every
line that states something links its source. `--dry-run` prints and writes
nothing.

## Known limits

- An official quoted in a Tier B article (a deputy minister at a press
  conference) counts only as REPORTED.
- The relevance gate lets unrelated posts from an on-topic feed through (the
  privacy commissioner's other news). They show under Unmatched: noisy, but
  by design.
- Keyword matching misses paraphrase. The owner's check-ins are the measure.
- The fixture timeline assumes hours where the source gives only a day.

## Not decided yet

Needed before the first real run:

- **Delivery.** Recommended: the digest committed to
  `knowledge-distillery-data/news/digests/`, plus an issue in that private repo
  only on days with a status change or contradiction.
- **`news.db` in git.** Recommended: no, since a binary file keeps every
  version; commit the digests and back the database up some other way,
  because vanished articles can't be fetched again. How is open.
- **When a story stops being tracked.**
- **Scheduling.** Wait until it works by hand, then ask `server` for a daily
  timer.

## Later PRs

In order: snapshot diffs of official pages (soonest); an Azur watch for other
Canadian targets; fuzzy dedupe of wire copies; precision scoring written up
from the check-ins. AI safety follows as the next topic.
