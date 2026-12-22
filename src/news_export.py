"""Back up news.db as text: one JSON-lines file per table, for git.

The database itself is not committed (git would keep a copy of every version).
`fetch_log` is left out: each digest already shows its run's results.

Usage:
    python src/news_export.py export [--db PATH] [--dir DIR] [--force]  # --force: rows were removed on purpose
    python src/news_export.py restore [--db PATH] [--dir DIR]   # into an empty database
"""

import argparse
import json
import os
import sys
from pathlib import Path

import news_fetch as nf

DEFAULT_DIR = nf.ROOT / "data/raw/private/news/export"
TABLES = ("items", "runs", "threads", "delivered")


def _read(path):
    return [json.loads(ln) for ln in path.read_text().split("\n") if ln] if path.exists() else []


class RowsLost(RuntimeError):
    pass


def check_nothing_lost(conn, dest):
    """Raise if the backup holds items or story issues the database lacks."""
    for table, key in (("items", "text_hash"), ("threads", "story")):
        have = {r[0] for r in conn.execute(f"SELECT {key} FROM {table}")}
        lost = [r for r in _read(Path(dest) / f"{table}.jsonl") if r[key] not in have]
        if lost:
            raise RowsLost(f"the backup in {dest} holds {len(lost)} {table} this database lacks; "
                           "restore it first (news_export.py restore), or run news_export.py export --force "
                           "if they were removed on purpose")


def export(conn, dest, force=False):
    """Write every table. Refuses to replace a backup that holds rows the database lacks, unless forced."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    if not force:
        check_nothing_lost(conn, dest)
    counts = {}
    for t in TABLES:
        rows = [dict(r) for r in conn.execute(f"SELECT * FROM {t} ORDER BY rowid")]
        tmp = dest / f"{t}.jsonl.tmp"
        tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        os.replace(tmp, dest / f"{t}.jsonl")
        counts[t] = len(rows)
    return counts


def restore(conn, src):
    src = Path(src)
    if not (src / "items.jsonl").exists():
        raise RuntimeError(f"no backup in {src}")
    if any(conn.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in TABLES):
        raise RuntimeError("the database is not empty; restore into a new one")
    counts = {}
    for t in TABLES:
        rows = _read(src / f"{t}.jsonl")
        for r in rows:
            conn.execute(f"INSERT INTO {t} ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", list(r.values()))
        counts[t] = len(rows)
    conn.commit()
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["export", "restore"])
    ap.add_argument("--db", default=nf.DEFAULT_DB)
    ap.add_argument("--dir", default=DEFAULT_DIR)
    ap.add_argument("--force", action="store_true", help="export: replace the backup even if it holds more")
    args = ap.parse_args(argv)
    conn = nf.connect(args.db)
    print(json.dumps(export(conn, args.dir, args.force) if args.cmd == "export" else restore(conn, args.dir)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
