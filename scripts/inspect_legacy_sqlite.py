import argparse
import json
from pathlib import Path

from app.migration.sqlite_inspector import inspect_sqlite_database


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect a legacy SQLite database read-only and print a data-quality report."
    )
    parser.add_argument("--source", required=True, type=Path, help="Path to the legacy SQLite file")
    args = parser.parse_args()
    print(json.dumps(inspect_sqlite_database(args.source), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
