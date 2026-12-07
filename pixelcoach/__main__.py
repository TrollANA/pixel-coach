"""CLI: python -m pixelcoach fetch|report"""
from __future__ import annotations

import argparse
import os
import webbrowser
from pathlib import Path

from .analysis import summarize
from .client import RiotClient
from . import report as rpt

QUEUES = {"solo": 420, "flex": 440}


def main() -> None:
    ap = argparse.ArgumentParser(prog="pixelcoach")
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="download recent ranked matches + timelines")
    f.add_argument("--count", type=int, default=30)
    f.add_argument("--queue", choices=QUEUES, help="only solo or flex")

    r = sub.add_parser("report", help="build report.html from cached matches")
    r.add_argument("--count", type=int, default=30)
    r.add_argument("--queue", choices=QUEUES)
    r.add_argument("--champion", help="e.g. MasterYi")
    r.add_argument("--role", help="TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY")
    r.add_argument("--no-open", action="store_true")

    args = ap.parse_args()
    client = RiotClient.from_env()
    riot_id = os.getenv("RIOT_ID", "2ManyPixels#NA1")
    puuid = client.account_by_riot_id(riot_id)["puuid"]
    queue = QUEUES.get(args.queue) if args.queue else None
    ids = client.match_ids(puuid, count=args.count, queue=queue)

    if args.cmd == "fetch":
        for i, mid in enumerate(ids, 1):
            client.match(mid)
            client.timeline(mid)
            print(f"[{i}/{len(ids)}] {mid}")
        print("Done. Run: python -m pixelcoach report")
        return

    games = []
    for mid in ids:
        g = summarize(client.match(mid), client.timeline(mid), puuid)
        if not g:
            continue
        if args.champion and g.champion.lower() != args.champion.lower():
            continue
        if args.role and g.role != args.role.upper():
            continue
        games.append(g)
    if not games:
        raise SystemExit("No games match those filters.")

    out = Path("report.html")
    out.write_text(rpt.build(games, client.ranked_entries(puuid), riot_id), encoding="utf-8")
    print(f"Wrote {out.resolve()} ({len(games)} games)")
    if not args.no_open:
        webbrowser.open(out.resolve().as_uri())


if __name__ == "__main__":
    main()
