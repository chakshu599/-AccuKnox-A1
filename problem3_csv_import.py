import csv
import os
import sqlite3
import sys
from typing import List, Tuple

DB_PATH = "users.db"
CSV_PATH = "users.csv"
TABLE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
"""
SAMPLE_CSV = """name,email
Alice Johnson,alice.johnson@example.com
Bob Smith,bob.smith@example.com
Carol Lee,carol.lee@example.com
David Kim,david.kim@example.com
Eva Martinez,eva.martinez@example.com
"""


def ensure_sample_csv(path: str) -> None:
    if not os.path.exists(path):
        with open(path, "w", newline="", encoding="utf-8") as f:
            f.write(SAMPLE_CSV)
        print(f"Created sample CSV file at '{path}'.")


def read_csv(path: str) -> List[Tuple[str, str]]:
    users: List[Tuple[str, str]] = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or "name" not in reader.fieldnames or "email" not in reader.fieldnames:
            raise ValueError("CSV must contain 'name' and 'email' columns.")
        for row in reader:
            name = (row.get("name") or "").strip()
            email = (row.get("email") or "").strip()
            if name and email:
                users.append((name, email))
    return users


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(TABLE_SCHEMA)
    conn.commit()


def import_users(conn: sqlite3.Connection, users: List[Tuple[str, str]]) -> Tuple[int, int]:
    inserted = 0
    skipped = 0
    for name, email in users:
        try:
            conn.execute(
                "INSERT INTO users (name, email) VALUES (?, ?)",
                (name, email),
            )
            inserted += 1
        except sqlite3.IntegrityError:
            skipped += 1
    conn.commit()
    return inserted, skipped


def display_users(conn: sqlite3.Connection, limit: int = 50) -> None:
    rows = conn.execute(
        "SELECT id, name, email, created_at FROM users ORDER BY id LIMIT ?",
        (limit,),
    ).fetchall()
    if not rows:
        print("No users found in the database.")
        return
    print(f"{'ID':<5} | {'Name':<25} | {'Email':<35} | {'Created At'}")
    print("-" * 80)
    for row in rows:
        uid, name, email, created_at = row
        print(f"{uid:<5} | {name:<25} | {email:<35} | {created_at}")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Import user data from a CSV file into SQLite.")
    parser.add_argument("--csv", default=CSV_PATH, help="Path to the input CSV file")
    parser.add_argument("--db", default=DB_PATH, help="Path to the SQLite database file")
    parser.add_argument("--create-sample", action="store_true", help="Create a sample CSV if it does not exist")
    parser.add_argument("--display", type=int, default=50, help="Number of users to display")
    args = parser.parse_args()

    if args.create_sample or not os.path.exists(args.csv):
        ensure_sample_csv(args.csv)

    if not os.path.exists(args.csv):
        print(f"CSV file '{args.csv}' not found. Use --create-sample to generate one.", file=sys.stderr)
        sys.exit(1)

    try:
        users = read_csv(args.csv)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"Failed to read CSV: {exc}", file=sys.stderr)
        sys.exit(1)

    if not users:
        print("No valid user records found in the CSV.")
        return

    print(f"Read {len(users)} user record(s) from '{args.csv}'.")

    conn = sqlite3.connect(args.db)
    try:
        init_db(conn)
        inserted, skipped = import_users(conn, users)
        print(f"Inserted {inserted} new user(s); skipped {skipped} duplicate(s) into '{args.db}'.")
        display_users(conn, args.display)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
