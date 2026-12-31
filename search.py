"""List and search only knowledge that the database marks approved or published."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path
from typing import Any


DEFAULT_DB = Path(__file__).parent / "data" / "vetsense.db"
FIELDS = (
    "content_id",
    "content_code",
    "title",
    "content_type",
    "audience",
    "region_relevance",
    "summary",
    "body",
    "visible_features",
    "limitations",
    "seek_vet_guidance",
    "version",
)


def search_approved(database: Path, query: str = "") -> list[dict[str, Any]]:
    """Return approved knowledge rows, optionally matching all query words.

    The only data source queried here is the approved_knowledge view. Draft and
    other non-approved rows are therefore not available to this search layer.
    """
    if not database.is_file():
        raise FileNotFoundError(f"Database not found: {database}")

    sql = f"SELECT {', '.join(FIELDS)} FROM approved_knowledge"
    words = query.split()
    parameters: list[str] = []
    if words:
        # Treat user text literally: SQL parameters protect query structure,
        # while escaping LIKE metacharacters prevents accidental wildcards.
        escaped_words = [
            word.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            for word in words
        ]
        sql += " WHERE " + " AND ".join(
            "lower(coalesce(content_code, '') || ' ' || coalesce(title, '') || ' ' || "
            "coalesce(content_type, '') || ' ' || coalesce(audience, '') || ' ' || "
            "coalesce(region_relevance, '') || ' ' || coalesce(summary, '') || ' ' || "
            "coalesce(body, '') || ' ' || coalesce(visible_features, '') || ' ' || "
            "coalesce(limitations, '') || ' ' || coalesce(seek_vet_guidance, '')) LIKE ? ESCAPE '\\'"
            for _ in words
        )
        parameters.extend(f"%{word}%" for word in escaped_words)
    sql += " ORDER BY title COLLATE NOCASE, content_id"

    with sqlite3.connect(database) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(sql, parameters)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="*", help="words to find; omit to list all approved content")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite database path")
    args = parser.parse_args()
    results = search_approved(args.db, " ".join(args.query))
    if not results:
        print("No approved content found.")
        return
    for item in results:
        print(f"[{item['content_code']}] {item['title']}")
        if item["summary"]:
            print(item["summary"])
        print()


if __name__ == "__main__":
    main()
