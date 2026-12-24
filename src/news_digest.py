"""Write the daily Markdown digest for each tracked story.

Rebuilds each story's ledger from the stored items (src/news_ledger.py) and
writes what changed since the last digest, new contradictions, the status
table, the open questions, items no fact matched, Tier D leads and the last
fetch run's results. Every line that states something links its source.

Usage:
    python src/news_digest.py [--db PATH] [--out DIR] [--since ISO] [--dry-run]
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

import news_fetch as nf
import news_ledger as nl

DEFAULT_OUT = nf.ROOT / "data/raw/private/news/digests"
LEAD_MAX = 10


def _day(iso):
    return iso[:10] if iso else "—"


def _after(iso, since):
    return bool(iso) and (since is None or datetime.fromisoformat(iso) > datetime.fromisoformat(since))


def _cite(name, url, when=None):
    label = f"{name}, {_day(when)}" if when else name
    if url.startswith("manual:"):
        return f"[{label}](#{url[7:]})"  # manual items have no URL; the anchor keeps the link form
    return f"[{label}]({url})"


def _status(f):
    return f"{f['status']} (may include)" if f["hedged"] else f["status"]


def _sources(f, limit=3):
    seen, out = set(), []
    # Firm wording before hedged: a source that later dropped its "may include" is cited for the firm statement.
    for e in sorted(f["evidence"], key=lambda e: (nl.TIER_ORDER.index(e["tier"]), e["hedged"], e["stated_at"] or "")):
        if e["source_id"] in seen:
            continue
        seen.add(e["source_id"])
        out.append(f"{_cite(e['source_name'], e['url'], e['stated_at'])} ({e['tier']})")
    more = len(seen) - limit
    return "; ".join(out[:limit]) + (f"; +{more} more" if more > 0 else "")


def answers(question, facts):
    return [facts[a] for a in question.get("answered_by", []) if facts[a]["status"] in ("CONFIRMED", "REPORTED")]


def current_state(story, ledger):
    state = {fid: _status(f) for fid, f in ledger["facts"].items()}
    state |= {f"q:{q['id']}": "answered" if answers(q, ledger["facts"]) else "open"
              for q in story.get("question", [])}
    return state


def change_lines(story, ledger, old):
    """What differs between `old` (a current_state) and now."""
    new, facts, lines = current_state(story, ledger), ledger["facts"], []
    by = {c["fact"]: c for c in ledger["contradictions"]}
    for fid, f in facts.items():
        was = old.get(fid, "UNKNOWN")
        if new[fid] == was:
            continue
        line = f"- **{f['text']}** {was} → {new[fid]}"
        if f["status"] == "CONTRADICTED" and fid in by:
            c = by[fid]
            line += f" by \"{facts[c['by_fact']]['text']}\" — {_cite(c['source_name'], c['url'], c['at'])}"
        elif f["evidence"]:
            line += f" — {_sources(f)}"
        lines.append(line)
    for q in story.get("question", []):
        key = f"q:{q['id']}"
        if new[key] != old.get(key, "open"):
            said = "; ".join(a["text"] for a in answers(q, facts))
            lines.append(f"- Question answered: **{q['text']}** {said}" if said
                         else f"- Question open again: **{q['text']}**")
    return lines


def state_at(story, items, since):
    """The state on the evidence held at `since`. An article first seen later can be dated before a
    stronger one already held, so the ledger's history alone would show steps that weren't news."""
    held = [i for i in items if not _after(nl._seen(i), since)] if since else []
    return current_state(story, nl.replay(story, held))


def render(story, ledger, old, since=None, now=None):
    """One story's digest. `old` is the state (current_state) the changes are counted from."""
    facts = ledger["facts"]
    text_of = {fid: f["text"] for fid, f in facts.items()}
    md = [f"## {story['title']}", "", f"_Digest {now or nf.utcnow()}; changes since {since or 'the start'}._", ""]

    md.append(f"### What changed since {since or 'the start'}")
    md += change_lines(story, ledger, old) or ["- Nothing new."]
    md.append("")

    md.append("### Contradictions")
    new = [c for c in ledger["contradictions"] if old.get(c["fact"]) != "CONTRADICTED"]
    md += [f"- {'**NEW** ' if c in new else ''}\"{text_of[c['fact']]}\" is contradicted by "
           f"\"{text_of[c['by_fact']]}\" — {_cite(c['source_name'], c['url'], c['at'])}"
           for c in ledger["contradictions"]] or ["- None."]
    md.append("")

    md.append("### Status")
    md.append("| Fact | Status | Claimed | Reported | Confirmed | Sources |")
    md.append("|---|---|---|---|---|---|")
    order = {"CONTRADICTED": 0, "CONFIRMED": 1, "REPORTED": 2, "CLAIMED": 3, "UNKNOWN": 4}
    for f in sorted(facts.values(), key=lambda f: order[f["status"]]):
        if f["status"] == "UNKNOWN" and not f["evidence"]:
            continue
        fs = f["first_seen"]
        md.append(f"| {f['text']} | {_status(f)} | {_day(fs.get('CLAIMED'))} | {_day(fs.get('REPORTED'))} "
                  f"| {_day(fs.get('CONFIRMED'))} | {_sources(f) or '—'} |")
    unknown = [f["text"] for f in facts.values() if f["status"] == "UNKNOWN" and not f["evidence"]]
    if unknown:
        md += ["", f"Not yet seen in any source: {'; '.join(unknown)}"]
    md.append("")

    md.append("### Open questions")
    for q in story.get("question", []):
        answered = answers(q, facts)
        partial = [facts[p] for p in q.get("partial", []) if facts[p]["evidence"]]
        if answered:
            state = "answered: " + "; ".join(f"{a['text']} ({_status(a)}, {_sources(a, 1)})" for a in answered)
        elif partial:
            state = "open, partial: " + "; ".join(f"{p['text']} ({_status(p)}, {_sources(p, 1)})" for p in partial)
        else:
            state = "open"
        md.append(f"- **{q['text']}** {state}")
    md.append("")

    md.append("### Unmatched (relevant items no fact matched; read these)")
    md += [f"- {_cite(i.get('source_name', i['source_id']), i['url'], i.get('stated_at'))} ({i['tier']}): "
           f"{(i.get('title') or i['text'])[:160].strip()}" for i in ledger["unmatched"]] or ["- None."]
    md.append("")

    md.append("### Leads (Tier D only; they never change a status)")
    leads = ledger["leads"][-LEAD_MAX:]
    md += [f"- {_cite(i.get('source_name', i['source_id']), i['url'], i.get('stated_at'))}: "
           f"{(i.get('title') or i['text'])[:160].strip()}" for i in leads] or ["- None."]
    md.append("")

    return "\n".join(md)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=nf.DEFAULT_DB)
    ap.add_argument("--sources", default=nf.DEFAULT_SOURCES)
    ap.add_argument("--stories", default=nf.DEFAULT_STORIES)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--since", help="ISO time; default is the last digest's run")
    ap.add_argument("--dry-run", action="store_true", help="print, don't write or record the run")
    args = ap.parse_args(argv)

    sources = nl.load_sources(args.sources)
    conn = nf.connect(args.db)
    items = nf.load_items(conn, sources)
    last_fetch = conn.execute("SELECT MAX(run_at) FROM fetch_log").fetchone()[0]
    fetch_rows = conn.execute("SELECT * FROM fetch_log WHERE run_at = ?", (last_fetch,)).fetchall() if last_fetch else []
    now = nf.utcnow()
    parts = [f"# News digest {now[:10]}", ""]
    stories = nf.open_stories(conn, args.stories)
    for story in stories:
        since = args.since or conn.execute("SELECT MAX(run_at) FROM runs WHERE story = ?",
                                           (story["id"],)).fetchone()[0]
        parts.append(render(story, nl.replay(story, items), state_at(story, items, since), since=since, now=now))
    if fetch_rows:
        parts += ["## Sources, last fetch run", "", "| Source | Result | URL | Detail |", "|---|---|---|---|"]
        parts += [f"| {r['source_id']} | {r['result']} | {r['url']} | {r['detail']} |" for r in fetch_rows]
    out = "\n".join(parts) + "\n"
    if args.dry_run:
        print(out)
        return 0
    dest = Path(args.out) / f"{now[:10]}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    # A second run on one day appends: the first run's changes are recorded in `runs`
    # and won't be reported again, so overwriting would lose them.
    with dest.open("a") as fh:
        fh.write(("\n---\n\n" if dest.stat().st_size else "") + out)
    for story in stories:
        conn.execute("INSERT INTO runs VALUES (?, ?, ?)", (now, story["id"], str(dest)))
    conn.commit()
    print(dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
