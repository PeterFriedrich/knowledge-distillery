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
| `src/news_deliver.py` | Posts each story's changes to its GitHub issue |
| `src/news_export.py` | Backs up the database as text, and restores it |
| `src/news_run.py` | One full run of all of the above, then commit and push |
| `tests/test_news.py`, `tests/fixtures/news/` | Evals: a fixture timeline replayed with hand labels |
| `tests/test_news_deliver.py` | Guards for posting, backup and the full run |

Private data, in `knowledge-distillery-data` (`data/raw/private/`), never in
this repo: the database `news/news.db`, its text backup `news/export/` and the digests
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
National Observer, Canadian Press, CBC and BNN (their robots.txt files block AI
bots by name, National Observer's media-monitoring bots too; we treat that as a no even
though a generic agent is let in; Canadian Press copy still arrives through
outlets that carry it, such as CityNews Edmonton), CTV (no feed
found, and the same block), ransomlook (no API found), breachsense (rendered by JavaScript). Google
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
- An outlet's page also carries reader comments and other stories' headlines,
  which are not its reporting on that link. A source with `article` in
  `config/news/sources.toml` (Global, CityNews Edmonton) stores only that
  element. A page without it, such as a video page, keeps the feed's title and
  summary, logged as `no-article`. Any other feed source stores the whole page.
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

Sections, in order: what changed since the last digest (each fact's status now
against its status on the items held then, so an older article found late is
not a change by itself); contradictions (a new one is marked NEW); the status table; open questions (answered, partial,
open); unmatched items; Tier D leads; the last fetch run, with failures. Every
line that states something links its source. `--dry-run` prints and writes
nothing.

## Known limits

- An official quoted in a Tier B article (a deputy minister at a press
  conference) counts only as REPORTED.
- The relevance gate lets unrelated posts from an on-topic feed through (the
  privacy commissioner's other news). They show under Unmatched: noisy, but
  by design.
- Related headlines printed inside a Global article's own element are still
  stored with it.
- Keyword matching misses paraphrase. The owner's check-ins are the measure.
- The fixture timeline assumes hours where the source gives only a day.

## Delivery, backup and stopping (owner, 2026-12-22)

`src/news_run.py` does one full run: fetch, digest, post, back up, commit and
push to `knowledge-distillery-data`. Each step runs even if an earlier one
failed, except when `news.db` lacks items or story issues the backup holds: the
run then stops before fetching, because it would open every story's issue again.
Restore first (`news_export.py restore`).

- **Delivery: one GitHub issue per story in the private data repo**, opened by
  the first change; later changes are comments, so GitHub's email keeps one
  thread. `src/news_deliver.py` posts when a fact's status differs from the one
  last posted, or a question becomes answered. Unmatched items and leads alone
  post nothing. What was posted is recorded only after the post went out, so a
  failed post is retried. Each post ends in a hidden marker holding the
  statuses it reported, so a retry recognises a post that did go out but whose
  reply was lost, and posts only what changed since. One story's error
  doesn't stop the others. It refuses to post to a repo that isn't private.
- **Email comes from a bot comment.** GitHub sends no email for your own
  activity, and these posts are made as the owner. The account setting that
  changes this ("your own updates") covers every repo, so it stays off.
  Instead `.github/workflows/news-notify.yml` in the data repo answers each
  post, question or run failure with a short `github-actions[bot]` comment that
  mentions the owner, lists what changed and links the post. The owner
  confirmed that email on 2026-12-23. It recognises posts by text that
  `news_deliver.py` and `news_run.py` write, so changing that text means
  changing the workflow too. Not caught: if the workflow itself fails, nothing
  here reports it.
- **Failures:** any error, no source answering, or fewer than half of the last
  run's sources answering goes to one open "News run failed" issue, and the
  exit code is 1. A source whose page was empty, unparseable or listed no
  entries doesn't count as answering. A single failing source shows only in the
  digest. Not caught: a bot-check page served as an ordinary article page.
- **Backup:** `news.db` stays out of git. `src/news_export.py` writes it as
  JSON lines to `news/export/` (`restore` rebuilds it), and refuses to replace
  a backup that holds rows the database lacks. `fetch_log` is not backed up.
  After removing a row on purpose (a story whose issue was deleted on GitHub
  needs its `threads` row gone to get a new one), run `export --force`.
  The run commits only when the data repo is on `main`, and pushes whatever
  commits `main` has. If the remote has a conflicting change, the rebase is
  undone, the commit stays local and the failure is reported.
- **Stopping a story:** the owner closes its issue, and the next run stops
  fetching, digesting and posting it; reopening resumes and restarts the 30
  days. After 30 days without
  a change the issue asks whether to close it, and asks again every 30 days.
  Nothing closes itself.
- **Scheduling.** Daily at 13:00 UTC as the cron job `news-run`, under
  `stamp.sh`, without `|| gh issue create`, since it files its own failure
  issue (`server` prepared it 2026-12-23; the owner installs it). It runs
  whatever the main clone has checked out, uncommitted edits included, so leave
  that clone on an up-to-date master when you stop work.

## Later PRs

In order: snapshot diffs of official pages (soonest); an Azur watch for other
Canadian targets; fuzzy dedupe of wire copies; precision scoring written up
from the check-ins. AI safety follows as the next topic.
