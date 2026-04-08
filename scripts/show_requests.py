from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Show recent bot requests from SQLite.")
    parser.add_argument("--db", default="data/requests.db", help="Path to SQLite database")
    parser.add_argument("--limit", type=int, default=20, help="Number of records to show")
    args = parser.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        raise SystemExit(f"Database not found: {db_path}")

    with sqlite3.connect(db_path) as conn:
        cursor = conn.execute(
            """
            SELECT created_at, mode, user_id, username, prompt_text, photo_file_id, status
            FROM user_requests
            ORDER BY id DESC
            LIMIT ?
            """,
            (args.limit,),
        )
        rows = cursor.fetchall()

    if not rows:
        print("No requests found yet.")
        return

    for row in rows:
        created_at, mode, user_id, username, prompt_text, photo_file_id, status = row
        print(f"time={created_at}")
        print(f"mode={mode} status={status}")
        print(f"user_id={user_id} username={username}")
        print(f"prompt={prompt_text}")
        print(f"photo_file_id={photo_file_id}")
        print("-" * 60)


if __name__ == "__main__":
    main()

