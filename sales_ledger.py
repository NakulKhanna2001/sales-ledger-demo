"""Build a self-contained, auditable sales report from a CSV snapshot."""

import argparse
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from ledger import read_snapshot
from report import render


DEMO = Path(__file__).resolve().parent / "examples" / "sales.csv"


def write_report(path: Path, page: str) -> None:
    temp_name = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                prefix=".sales-ledger-", delete=False) as output:
            temp_name = output.name
            output.write(page)
        os.replace(temp_name, path)
    finally:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, nargs="?", default=DEMO,
                        help="full sales snapshot (default: bundled demo)")
    parser.add_argument("-o", "--output", type=Path, default=Path("sales-report.html"),
                        help="HTML report to create or replace (default: sales-report.html)")
    args = parser.parse_args()
    try:
        if args.output.exists() and args.csv.samefile(args.output):
            raise ValueError("choose a different output path; input and output refer to the same file")
        rows = read_snapshot(args.csv)
        write_report(args.output, render(rows, args.csv.name))
    except (OSError, ValueError) as error:
        print(f"Sales Ledger: {error}", file=sys.stderr)
        return 1
    unique = sum(row.duplicate_of is None for row in rows)
    print(f"Wrote {args.output} ({unique} events from {len(rows)} source rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
