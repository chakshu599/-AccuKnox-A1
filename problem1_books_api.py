import sqlite3
import sys
from typing import Any, Dict, List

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
    fetch_timestamp TEXT DEFAULT CURRENT_TIMESTAMP
)
"""


def fetch_books(query: str, limit: int = 20) -> List[Dict[str, Any]]:
    params = {"q": query, "limit": limit}
    response = requests.get(API_URL, params=params, timeout=20)
    response.raise_for_status()
    data = response.json()
    books = []
    for doc in data.get("docs", []):
        books.append(
            {
                "openlibrary_key": doc.get("key"),
                "title": doc.get("title"),
                "author": ", ".join(doc.get("author_name", []) or []),
                "publication_year": doc.get("first_publish_year"),
                "isbn": (doc.get("isbn") or [None])[0],
                "publisher": ", ".join(doc.get("publisher", []) or []),
            }
        )
    return books


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(TABLE_SCHEMA)
    conn.commit()


def store_books(conn: sqlite3.Connection, books: List[Dict[str, Any]]) -> int:
    inserted = 0
    for book in books:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO books
                (openlibrary_key, title, author, publication_year, isbn, publisher)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    book["openlibrary_key"],
                    book["title"],
                    book["author"],
                    book["publication_year"],
                    book["isbn"],
                    book["publisher"],
                ),
            )
            inserted += cur.rowcount
    conn.commit()
    return inserted


def display_books(conn: sqlite3.Connection, limit: int = 50) -> None:
    rows = conn.execute(
        "SELECT openlibrary_key, title, author, publication_year, isbn, publisher "
        "FROM books ORDER BY fetch_timestamp DESC LIMIT ?",
        (limit,),
    ).fetchall()
    if not rows:
        print("No books found in the database.")
        return
    print(f"{'Key':<20} | {'Title':<40} | {'Author':<30} | {'Year':<6} | {'ISBN':<15} | {'Publisher'}")
    print("-" * 140)
    for row in rows:
        key, title, author, year, isbn, publisher = row
        print(
            f"{str(key or '')[:18]:<20} | {str(title or '')[:38]:<40} | "
            f"{str(author or '')[:28]:<30} | {str(year or ''):<6} | "
            f"{str(isbn or '')[:13]:<15} | {publisher or ''}"
        )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Fetch books from an API and store in SQLite.")
    parser.add_argument("--query", default="python programming", help="Search query for the API")
    parser.add_argument("--limit", type=int, default=20, help="Max number of books to fetch")
    parser.add_argument("--db", default=DB_PATH, help="Path to the SQLite database file")
    parser.add_argument("--display", type=int, default=50, help="Number of books to display")
    args = parser.parse_args()

    try:
        books = fetch_books(args.query, args.limit)
    except requests.RequestException as exc:
        print(f"Failed to fetch books from API: {exc}", file=sys.stderr)
        sys.exit(1)

    if not books:
        print("No books returned by the API.")
        return

    print(f"Fetched {len(books)} books for query '{args.query}'.")

    conn = sqlite3.connect(args.db)
    try:
        init_db(conn)
        inserted = store_books(conn, books)
        print(f"Inserted {inserted} new book(s) into '{args.db}'.")
        display_books(conn, args.display)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
