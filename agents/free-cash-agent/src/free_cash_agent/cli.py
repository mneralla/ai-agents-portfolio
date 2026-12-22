"""Command line entry point.

free-cash                 # weekly run, dry-run (reads only, prints report)
free-cash --apply         # also adds Gmail labels
free-cash --backfill      # first run: search all mail history, not just the last 8 days
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import date
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from .agent import FreeCashAgent
from .classifier import default_classifier
from .report import render


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="free-cash", description=__doc__.split("\n\n")[0])
    p.add_argument("--apply", action="store_true", help="write Gmail labels (default: dry-run)")
    p.add_argument("--backfill", action="store_true", help="search all history, not just recent mail")
    p.add_argument("--days", type=int, default=8, help="incremental window in days (default 8)")
    p.add_argument(
        "--today", type=date.fromisoformat, default=None, help="override today's date (YYYY-MM-DD)"
    )
    p.add_argument("--out", type=Path, default=None, help="also write the report to this file")
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def load_env() -> None:
    """Load .env from the current working directory (or its parents), if present."""
    load_dotenv(find_dotenv(usecwd=True))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    load_env()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)

    from .gmail_client import GmailMailbox

    dry_run = not args.apply
    mailbox = GmailMailbox.connect(
        credentials_file=Path(os.environ.get("GMAIL_CREDENTIALS_FILE", "credentials.json")),
        token_file=Path(os.environ.get("GMAIL_TOKEN_FILE", "token.json")),
        dry_run=dry_run,
    )
    agent = FreeCashAgent(mailbox, default_classifier(), dry_run=dry_run)
    result = agent.run(today=args.today or date.today(), days=args.days, backfill=args.backfill)

    report = render(result)
    print(report)
    if args.out:
        args.out.write_text(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
