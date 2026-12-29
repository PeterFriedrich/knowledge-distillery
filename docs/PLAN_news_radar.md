# Plan: a radar for new stories

**Status: proposed 2026-12-29, not approved, nothing built.** The owner decides
the open questions at the end. Asked for by the `security` session.

The news module (`docs/SPEC_news.md`) follows a story once someone writes a file
for it. The radar finds candidates. Everything it lists is a lead, not a fact.

## What the owner would get

1. **Canadian public-sector breaches**, daily when there is something new,
   grouped federal / provincial / municipal / schools and health. An item needs a
   breach word and a public body in the same headline or summary.
2. **Biggest security stories**, once a week, 10 at most, ranked by how many
   separate sites cover the same story.

Both arrive as one "News radar" issue in the private data repo: a comment per
list, emailed by the existing bot. **To pick a story, tick its box**; the next run
opens a tracking request, and a session drafts the story file (facts, questions,
`since`) for the owner to approve. Closing the issue stops the radar.

## Sources, checked 2026-12-29 with our fetcher

"Works" means: robots.txt allows our agent, no AI bot blocked by name (DECISIONS
2026-12-23), and the feed parsed. Terms of use were read only for ransomware.live.

| Use | Works | Doesn't |
|---|---|---|
| Breaches, news | Global tag feeds (`/tag/cyberattack/`, `/tag/data-breach/`); CityNews site search in Toronto, Vancouver, Montreal, Ottawa, Calgary, Halifax, Winnipeg, Kitchener, Edmonton; Black Press (abbynews.com, one paper tested) | Globe and Mail, Halifax Examiner, SooToday (Village Media), BetaKit: block AI bots by name |
| Breaches, official | Treasury Board news feed; B.C. government feed; Saskatchewan commissioner feed; index pages for the B.C., Manitoba and Nova Scotia commissioners | Ontario commissioner: blocks AI bots by name. Federal commissioner: resets the connection from this box, cause not found. Quebec, New Brunswick, Newfoundland commissioners and Ontario's newsroom: the page loads, but no usable news list was found |
| Breaches, attacker claims | ransomware.live by country (`/v2/countryvictims/CA`): 1,238 Canadian entries. Free for personal use, 1 request a minute | |
| Breaches, wide net | GDELT news search, Canada only: answered once with 19 results, then refused three times (HTTP 429). Unproven | |
| Weekly list | The Hacker News, The Record, SecurityWeek, Help Net Security, Infosecurity Magazine, Security Affairs, HackRead, Malwarebytes, Krebs, CISA advisories | BleepingComputer, Dark Reading, Ars Technica, TechCrunch, Wired, CSO, DataBreaches.net: block AI bots by name, ClaudeBot among them. CyberScoop blocks GPTBot, seclists.org (oss-security) CCBot. The Register answers with a bot check |

- **The commissioners are weak early warning.** Their pages hold decisions and
  joint statements, months after a breach. Kept for follow-up only.
- **The Cyber Centre feed is product advisories**, not breaches at public bodies.
- oss-security can be read at openwall.com instead, but it is a developers'
  mailing list and adds little to a "biggest stories" list. Left out.

## How many items to expect

- **Attacker claims: about 2 a week** naming a Canadian public body (about 25
  between Sept 15 and Dec 29, counted by hand from 44 that matched on sector or
  name). The site's own sector labels are unreliable.
- **News: a few a week** in a busy month like this one. Most headlines the
  searches return are general cyber news, so the public-body test does the work.
  Not measured over a longer period.
- **Weekly list: 10, by design.** In the last week the same stories did recur on
  two or three sites, so the ranking can work. Matching on product names, company
  names and CVE numbers is needed: plain shared words also match "Android" and
  "flaw". Several feeds hold only a day or two, so they must be read daily even
  for a weekly list.

## What will still be missed

- **Small towns, First Nations, small school divisions and clinics**: often no
  outlet we may read covers them, or only an attacker's claim appears.
- Quebec in French, unless French words and a French outlet are added.
- Breaches first reported by CBC, CTV, Canadian Press or a paper that blocks AI
  bots, until an outlet we read carries the story.
- Breaches nobody has made public.

## Rules kept

- No Tor, no leak sites; robots.txt obeyed; collected text only in the private repo.
- **An attacker-only item is marked "attacker claim, unconfirmed"** and never moves
  up by itself. Links to ransomware.live only, never to a gang's page.
- Public files, including tests and this plan, never name a small organisation as
  breached on an attacker's word alone.
- `security` reviews the attacker-claims part before it is built.

## Build order, one PR each

1. Breach radar from news and official feeds, with a "seen" table so an item is
   listed once. Replay the last month by hand and show the owner hits and noise
   before it posts anything.
2. Attacker claims, after `security` has reviewed the design.
3. Weekly list.
4. Tick-to-track.

## Decisions for the owner

1. **Attacker claims: include them?** Recommended: yes, in their own section of
   the private issue. They are the only signal for many small bodies, and some
   are false or recycled.
2. **How often: daily breaches and a weekly list?** Recommended: yes, silent on
   days with nothing new.
3. **BleepingComputer and the other blocked sites: keep our rule?** Recommended:
   keep it; nine other sites cover the same ground. `security` already reads
   BleepingComputer and seclists for its own scan, which is a separate decision.
4. **French coverage now or later?** Recommended: later.
5. **healthchecks.io check for `news-run`**: a run that never starts emails nobody.
   Recommended: add one. The owner creates the check; the ping is already in place.
