"""Fact ledger for a tracked news story: keyword matching, tier rules, history.

The ledger is not stored. It is rebuilt by replaying every stored item in the
order its source stated it, so a late-found older article lands where it
belongs in the history, and the evals can replay a fixture timeline.

Rules (config/news/sources.toml has the tiers):
  - Tier A evidence can raise a fact to CONFIRMED, B to REPORTED, C to CLAIMED.
  - Tier D evidence is recorded as a lead and never changes a status.
  - A status only rises; weaker evidence later doesn't lower it.
  - When a fact that `reverses` another is stated by a Tier A source, the
    reversed fact becomes CONTRADICTED and stays so, if any source stated it.
  - Items stated before the story's `since` day are not part of it.
  - A relevant item that matches no fact is listed as unmatched, not dropped.

Usage (precision of the matcher against hand labels in a fixture file):
    python src/news_ledger.py --story config/news/stories/<id>.toml --labels tests/fixtures/news/<file>.toml
"""

import argparse
import re
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

RANK = {"UNKNOWN": 0, "CLAIMED": 1, "REPORTED": 2, "CONFIRMED": 3}
TIER_STATUS = {"A": "CONFIRMED", "B": "REPORTED", "C": "CLAIMED", "D": None}
TIER_ORDER = "ABCD"


def _compile(patterns):
    return [re.compile(p, re.I) for p in patterns]


def load_story(path):
    story = tomllib.loads(Path(path).read_text())
    story["_relevant"] = [_compile(g) for g in story["relevant"]]
    story["_hedges"] = _compile(story.get("hedges", []))
    ids = set()
    for f in story["fact"]:
        if f["id"] in ids:
            raise ValueError(f"duplicate fact id {f['id']}")
        ids.add(f["id"])
        f["_match"] = [_compile(g) for g in f["match"]]
        f["_exclude"] = _compile(f.get("exclude", []))
    for f in story["fact"]:
        for ref in f.get("reverses", []):
            if ref not in ids:
                raise ValueError(f"{f['id']} reverses unknown fact {ref}")
    for q in story.get("question", []):
        for ref in q.get("answered_by", []) + q.get("partial", []):
            if ref not in ids:
                raise ValueError(f"question {q['id']} names unknown fact {ref}")
    return story


def load_sources(path):
    cfg = tomllib.loads(Path(path).read_text())
    cfg["by_id"] = {}
    for s in cfg["source"]:
        if s["tier"] not in TIER_ORDER:
            raise ValueError(f"source {s['id']}: tier {s['tier']!r} is not A-D")
        cfg["by_id"][s["id"]] = s
    return cfg


def _domain_hit(domain, host, path):
    d_host, _, d_path = domain.partition("/")
    if not (host == d_host or host.endswith("." + d_host)):
        return False
    return not d_path or path.lstrip("/").lower().startswith(d_path.lower())


def source_for_url(sources, url, text=""):
    """(source_id, tier) for a URL. Unknown domains are Tier D."""
    parts = urlsplit(url)
    host, path = parts.hostname or "", parts.path
    for s in sources["source"]:
        if any(_domain_hit(d, host, path) for d in s.get("domains", [])):
            return s["id"], s["tier"]
    for s in sources["source"]:
        if any(_domain_hit(d, host, path) for d in s.get("syndicators", [])):
            if s.get("syndication_credit", "").lower() in text.lower():
                return s["id"], s["tier"]
    return "unknown", "D"


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def relevant(story, text):
    return all(any(p.search(text) for p in group) for group in story["_relevant"])


def match_facts(story, text):
    """{fact_id: [(sentence, hedged), ...]} for the sentences each fact matches."""
    hits = {}
    for sent in sentences(text):
        hedged = any(p.search(sent) for p in story["_hedges"])
        for f in story["fact"]:
            if any(p.search(sent) for p in f["_exclude"]):
                continue
            if all(any(p.search(sent) for p in group) for group in f["_match"]):
                hits.setdefault(f["id"], []).append((sent, hedged))
    return hits


def _when(item):
    return datetime.fromisoformat(item.get("stated_at") or item["seen_at"])


def _seen(item):
    """When this item's evidence last changed: a later, stronger copy (changed_at) counts."""
    return item.get("changed_at") or item.get("seen_at")


def replay(story, items):
    facts = {f["id"]: {"id": f["id"], "text": f["text"], "status": "UNKNOWN",
                       "hedged": False, "evidence": [], "first_seen": {}}
             for f in story["fact"]}
    defs = {f["id"]: f for f in story["fact"]}
    history, contradictions, unmatched, leads = [], [], [], []

    def move(fid, to, item, reason=""):
        at = item.get("stated_at") or item.get("seen_at")
        h = {"fact": fid, "from": facts[fid]["status"], "to": to, "at": at,
             "seen_at": _seen(item), "item_id": item["id"], "source_id": item["source_id"],
             "source_name": item.get("source_name", item["source_id"]), "tier": item["tier"],
             "url": item["url"], "reason": reason}
        facts[fid]["status"] = to
        facts[fid]["first_seen"].setdefault(to, at)
        history.append(h)

    floor = datetime.fromisoformat(story["since"] + "T00:00:00+00:00") if story.get("since") else None
    for item in sorted(items, key=_when):
        if floor and _when(item) < floor:
            continue
        text = "\n".join(x for x in (item.get("title"), item["text"]) if x)
        if not relevant(story, text):
            continue
        hits = match_facts(story, text)
        if not hits:
            unmatched.append(item)
            continue
        if item["tier"] == "D":
            leads.append(item)
        for f in story["fact"]:  # story order, so a replay is deterministic
            fid = f["id"]
            if fid not in hits:
                continue
            hedged = all(h for _, h in hits[fid])
            facts[fid]["evidence"].append({
                "item_id": item["id"], "source_id": item["source_id"],
                "source_name": item.get("source_name", item["source_id"]), "tier": item["tier"],
                "url": item["url"], "stated_at": item.get("stated_at"),
                "sentence": hits[fid][0][0], "hedged": hedged})
            if facts[fid]["status"] == "CONTRADICTED":
                continue
            target = TIER_STATUS[item["tier"]]
            if target and RANK[target] > RANK[facts[fid]["status"]]:
                move(fid, target, item)
                # Stated after an official reversal already on record: contradicted at once.
                by = next((g["id"] for g in story["fact"] if fid in g.get("reverses", [])
                           and any(e["tier"] == "A" for e in facts[g["id"]]["evidence"])), None)
                if by:
                    move(fid, "CONTRADICTED", item, reason=f"reversed by {by}")
                    contradictions.append({
                        "fact": fid, "by_fact": by, "item_id": item["id"],
                        "at": item.get("stated_at"), "seen_at": _seen(item),
                        "source_name": item.get("source_name", item["source_id"]),
                        "url": item["url"]})
                    continue
            if item["tier"] == "A":
                for old in defs[fid].get("reverses", []):
                    # A fact no source has stated can't be contradicted.
                    if facts[old]["status"] not in ("CONTRADICTED", "UNKNOWN"):
                        move(old, "CONTRADICTED", item, reason=f"reversed by {fid}")
                        contradictions.append({
                            "fact": old, "by_fact": fid, "item_id": item["id"],
                            "at": item.get("stated_at"), "seen_at": _seen(item),
                            "source_name": item.get("source_name", item["source_id"]),
                            "url": item["url"]})

    for f in facts.values():
        tier_a = [e for e in f["evidence"] if e["tier"] == "A"]
        f["hedged"] = f["status"] == "CONFIRMED" and bool(tier_a) and all(e["hedged"] for e in tier_a)
    return {"facts": facts, "history": history, "contradictions": contradictions,
            "unmatched": unmatched, "leads": leads}


def compare_labels(story, items):
    """Matcher vs hand labels: precision, recall and every disagreement."""
    tp = fp = fn = 0
    disagreements = []
    for item in items:
        text = "\n".join(x for x in (item.get("title"), item["text"]) if x)
        got = set(match_facts(story, text)) if relevant(story, text) else set()
        want = set(item["labels"])
        tp += len(got & want)
        fp += len(got - want)
        fn += len(want - got)
        if got != want:
            disagreements.append({"item_id": item["id"], "extra": sorted(got - want),
                                  "missing": sorted(want - got)})
    return {"precision": tp / (tp + fp) if tp + fp else 1.0,
            "recall": tp / (tp + fn) if tp + fn else 1.0,
            "disagreements": disagreements}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--story", required=True)
    ap.add_argument("--labels", required=True, help="TOML fixture with [[item]] text and labels")
    args = ap.parse_args(argv)
    story = load_story(args.story)
    items = tomllib.loads(Path(args.labels).read_text())["item"]
    report = compare_labels(story, items)
    print(f"precision {report['precision']:.2f}  recall {report['recall']:.2f}  "
          f"items {len(items)}  disagreements {len(report['disagreements'])}")
    for d in report["disagreements"]:
        print(f"  {d['item_id']}: extra {d['extra']} missing {d['missing']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
