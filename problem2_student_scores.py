import json
import sqlite3
import sys
from typing import Any, Dict, List

import requests

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError as exc:
    print(f"matplotlib is required for visualization: {exc}", file=sys.stderr)
    sys.exit(1)

DB_PATH = "student_scores.db"
DEFAULT_API_URL = "https://jsonplaceholder.typicode.com/posts"
FALLBACK_SCORES = [
    {"name": "Alice", "score": 85},
    {"name": "Bob", "score": 72},
    {"name": "Charlie", "score": 90},
    {"name": "Diana", "score": 68},
    {"name": "Eve", "score": 77},
    {"name": "Frank", "score": 88},
    {"name": "Grace", "score": 94},
    {"name": "Hank", "score": 61},
    {"name": "Ivy", "score": 82},
    {"name": "Jack", "score": 79},
]
TABLE_SCHEMA = """
CREATE TABLE IF NOT EXISTS scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    score REAL NOT NULL,
    source TEXT DEFAULT 'api',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
"""


def fetch_scores(api_url: str) -> List[Dict[str, Any]]:
    response = requests.get(api_url, timeout=20)
    response.raise_for_status()
    data = response.json()
    scores = []
    if isinstance(data, list):
        for item in data:
            name = item.get("name") or item.get("title") or item.get("user") or "Unknown"
            score = item.get("score")
            if score is None:
                score = item.get("marks") or item.get("points")
            if score is None:
                continue
            scores.append({"name": str(name), "score": float(score)})
    return scores


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(TABLE_SCHEMA)
    conn.commit()


def store_scores(conn: sqlite3.Connection, scores: List[Dict[str, Any]], source: str) -> int:
    for score in scores:
        conn.execute(
            "INSERT INTO scores (name, score, source) VALUES (?, ?, ?)",
            (score["name"], score["score"], source),
        )
    conn.commit()
    return len(scores)


def calculate_average(scores: List[Dict[str, Any]]) -> float:
    if not scores:
        return 0.0
    return sum(s["score"] for s in scores) / len(scores)


def create_bar_chart(scores: List[Dict[str, Any]], output_path: str = "student_scores.png") -> None:
    names = [s["name"] for s in scores]
    values = [s["score"] for s in scores]
    average = calculate_average(scores)

    plt.figure(figsize=(10, 6))
    bars = plt.bar(names, values, color="#4a90e2", edgecolor="black")
    plt.axhline(y=average, color="red", linestyle="--", linewidth=2, label=f"Average: {average:.2f}")
    for bar, value in zip(bars, values):
        plt.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.5,
            f"{value}",
            ha="center",
            va="bottom",
            fontsize=9,
        )
    plt.xlabel("Student")
    plt.ylabel("Test Score")
    plt.title("Student Test Scores")
    plt.ylim(0, max(values + [average]) * 1.15 if values else 100)
    plt.xticks(rotation=45, ha="right")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close()
    print(f"Bar chart saved to '{output_path}'.")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Fetch student scores, compute average, and chart results.")
    parser.add_argument("--api-url", default=DEFAULT_API_URL, help="API endpoint returning score data")
    parser.add_argument("--db", default=DB_PATH, help="Path to the SQLite database file")
    parser.add_argument("--chart", default="student_scores.png", help="Output chart image path")
    parser.add_argument("--use-fallback", action="store_true", help="Use built-in sample data instead of the API")
    args = parser.parse_args()

    scores: List[Dict[str, Any]] = []
    source = "fallback"

    if not args.use_fallback:
        try:
            scores = fetch_scores(args.api_url)
            source = "api"
            if not scores:
                print("API returned no usable score data; using fallback sample data.")
                scores = FALLBACK_SCORES
                source = "fallback"
        except requests.RequestException as exc:
            print(f"API request failed: {exc}; using fallback sample data.", file=sys.stderr)
            scores = FALLBACK_SCORES
            source = "fallback"

    if not scores:
        scores = FALLBACK_SCORES
        source = "fallback"

    average = calculate_average(scores)
    print(f"Source: {source}")
    print(f"Number of scores: {len(scores)}")
    print(f"Average score: {average:.2f}")
    for s in scores:
        print(f"  {s['name']}: {s['score']}")

    conn = sqlite3.connect(args.db)
    try:
        init_db(conn)
        stored = store_scores(conn, scores, source)
        print(f"Stored {stored} score(s) in '{args.db}'.")
    finally:
        conn.close()

    create_bar_chart(scores, args.chart)


if __name__ == "__main__":
    main()
