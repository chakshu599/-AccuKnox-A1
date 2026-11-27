import argparse
import logging
import sqlite3
import sys
from typing import Any, Dict, List, Optional

import requests

DB_PATH = "books.db"
API_URL = "https://openlibrary.org/search.json"

TABLE_SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    openlibrary_key TEXT UNIQUE,
    title TEXT NOT NULL,
    author TEXT,
    publication_year INTEGER,
    isbn TEXT,
    publisher TEXT,
    search_query TEXT,
    fetch_timestamp TEXT DEFAULT CURRENT_TIMESTAMP
)
"""

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s",
)
log = logging.getLogger(__name__)


def column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    cur = conn.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cur.fetchall())


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(TABLE_SCHEMA)
    # Backwards-compatible migration for databases created before the
    # search_query column was added.
    if not column_exists(conn, "books", "search_query"):
        conn.execute("ALTER TABLE books ADD COLUMN search_query TEXT")
    conn.commit()


def fetch_books(query: str, limit: int = 20) -> List[Dict[str, Any]]:
    params = {"q": query, "limit": limit}
    try:
        response = requests.get(API_URL, params=params, timeout=20)
        response.raise_for_status()
    except requests.RequestException as exc:
        log.error("Network request failed: %s", exc)
        raise
    try:
        data = response.json()
    except ValueError as exc:
        log.error("Invalid JSON response from API: %s", exc)
        raise

    books: List[Dict[str, Any]] = []
    for doc in data.get("docs", []) or []:
        isbn_list = doc.get("isbn") or []
        publisher_list = doc.get("publisher") or []
        books.append(
            {
                "openlibrary_key": doc.get("key"),
                "title": doc.get("title"),
                "author": ", ".join(doc.get("author_name", []) or []),
                "publication_year": doc.get("first_publish_year"),
                "isbn": isbn_list[0] if isbn_list else None,
                "publisher": ", ".join(publisher_list) or None,
                "search_query": query,
            }
        )

    log.info(
        "Fetched %d book(s) for query '%s' (API reports %d total matches).",
        len(books),
        query,
        data.get("numFound", "unknown"),
    )
    return books


def store_books(
    conn: sqlite3.Connection, books: List[Dict[str, Any]]
) -> tuple[int, int]:
    inserted = 0
    skipped = 0
    for book in books:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO books
            (openlibrary_key, title, author, publication_year, isbn, publisher, search_query)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                book["openlibrary_key"],
                book["title"],
                book["author"],
                book["publication_year"],
                book["isbn"],
                book["publisher"],
                book["search_query"],
            ),
        )
        if cur.rowcount == 1:
            inserted += 1
        else:
            skipped += 1
    conn.commit()
    return inserted, skipped


def display_books(
    conn: sqlite3.Connection, query: str, limit: int = 50
) -> None:
    rows = conn.execute(
        "SELECT openlibrary_key, title, author, publication_year, isbn, publisher "
        "FROM books WHERE search_query = ? ORDER BY fetch_timestamp DESC LIMIT ?",
        (query, limit),
    ).fetchall()
    if not rows:
        print("No books found in the database for this query.")
        return
    print(f"\nStored books for query '{query}':")
    print(
        f"{'Key':<22} | {'Title':<46} | {'Author':<32} | {'Year':<6} | {'ISBN':<15} | {'Publisher'}"
    )
    print("-" * 140)
    for row in rows:
        key, title, author, year, isbn, publisher = row
        print(
            f"{str(key or ''):<22} | {str(title or '')[:44]:<46} | "
            f"{str(author or '')[:30]:<32} | {str(year or ''):<6} | "
            f"{str(isbn or ''):<15} | {publisher or ''}"
        )
    print(f"Total displayed: {len(rows)}\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch books from an API and store in SQLite."
    )
    parser.add_argument(
        "--query", default="python programming", help="Search query for the API"
    )
    parser.add_argument(
        "--limit", type=int, default=20, help="Max number of books to fetch"
    )
    parser.add_argument(
        "--db", default=DB_PATH, help="Path to the SQLite database file"
    )
    parser.add_argument(
        "--display", type=int, default=50, help="Number of books to display"
    )
    args = parser.parse_args()

    try:
        books = fetch_books(args.query, args.limit)
    except (requests.RequestException, ValueError) as exc:
        log.error("Failed to fetch books from API: %s", exc)
        sys.exit(1)

    if not books:
        print("No books returned by the API.")
        return

    conn = sqlite3.connect(args.db)
    try:
        init_db(conn)
        inserted, skipped = store_books(conn, books)
        log.info(
            "Inserted %d new book(s); skipped %d duplicate(s) into '%s'.",
            inserted,
            skipped,
            args.db,
        )
        print(
            f"Inserted {inserted} new book(s); skipped {skipped} duplicate(s) into '{args.db}'."
        )
        display_books(conn, args.query, args.display)
    except sqlite3.Error as exc:
        log.error("Database error: %s", exc)
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
