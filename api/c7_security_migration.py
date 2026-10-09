"""Non-destructive migration for the retained C7 SQLite queue."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path


def migrate_queue(source: Path, destination: Path) -> bool:
    """Copy legacy queue state once; never delete or modify the source database."""
    if destination.exists() or not source.exists() or source.resolve() == destination.resolve():
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".migrating")
    if temporary.exists():
        temporary.unlink()
    source_connection = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    destination_connection = sqlite3.connect(str(temporary))
    try:
        source_connection.backup(destination_connection)
        destination_connection.execute("PRAGMA integrity_check")
        destination_connection.commit()
    finally:
        destination_connection.close()
        source_connection.close()
    temporary.replace(destination)
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    migrate_queue(args.source, args.destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
