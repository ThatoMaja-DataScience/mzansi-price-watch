"""Command-line entry point.

    price-watch run                       # extract + transform + load for today (SAST)
    price-watch extract --date 2026-12-03
    price-watch transform --date 2026-12-03
    price-watch load --date 2026-12-03
    price-watch reload-all                # re-load every curated day in the lake
    price-watch demo --days 35            # synthetic history for CI / a first look
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

from price_watch import pipeline, synthetic
from price_watch.config import Settings
from price_watch.load import loader_from_settings
from price_watch.storage import lake_from_settings, raw_key

SAST = ZoneInfo("Africa/Johannesburg")


def _today_sast() -> date:
    return datetime.now(SAST).date()


def _print(result: pipeline.StepResult) -> None:
    counts = " ".join(f"{k}={v}" for k, v in result.counts.items())
    print(f"[{result.step}] {result.snapshot_date} {counts}")
    for note in result.notes:
        print(f"  ! {note}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="price-watch", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("run", "extract", "transform", "load"):
        p = sub.add_parser(name)
        p.add_argument("--date", type=date.fromisoformat, default=None,
                       help="snapshot date (YYYY-MM-DD); defaults to today in SAST")
        if name in ("transform", "load"):
            p.add_argument("--source", default="takealot")
    sub.add_parser("reload-all").add_argument("--source", default="takealot")
    demo = sub.add_parser("demo")
    demo.add_argument("--days", type=int, default=35)
    demo.add_argument("--end-date", type=date.fromisoformat, default=None)
    demo.add_argument("--no-load", action="store_true", help="only write to the lake")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env()

    if args.cmd == "run":
        for r in pipeline.run(settings, args.date or _today_sast()):
            _print(r)
    elif args.cmd == "extract":
        _print(pipeline.extract(settings, args.date or _today_sast()))
    elif args.cmd == "transform":
        _print(pipeline.transform(settings, args.date or _today_sast(), args.source))
    elif args.cmd == "load":
        _print(pipeline.load(settings, args.date or _today_sast(), args.source))
    elif args.cmd == "reload-all":
        lake = lake_from_settings(settings)
        loader_from_settings(settings).ensure_schema()  # dbt needs the tables even when empty
        for d in lake.list_dates("curated", args.source):
            _print(pipeline.load(settings, d, args.source, lake=lake))
    elif args.cmd == "demo":
        lake = lake_from_settings(settings)
        dates = set()
        for snapshot, page in synthetic.synthetic_pages(args.end_date or _today_sast(),
                                                        args.days):
            lake.put_json_gz(raw_key(page.source, snapshot, page.term, page.page),
                             page.envelope())
            dates.add(snapshot)
        for d in sorted(dates):
            pipeline.transform(settings, d, synthetic.SOURCE, lake=lake)
            if not args.no_load:
                pipeline.load(settings, d, synthetic.SOURCE, lake=lake)
        print(f"[demo] wrote {len(dates)} days of synthetic data "
              f"(source={synthetic.SOURCE}); run dbt with --vars '{{include_synthetic: true}}'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
