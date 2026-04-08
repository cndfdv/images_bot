from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

import aiosqlite


@dataclass(slots=True)
class UserRequest:
    mode: str
    user_id: int
    username: str | None
    full_name: str | None
    prompt_text: str | None
    photo_file_id: str | None
    raw_payload: dict[str, Any]
    status: str


class RequestLogger:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def init(self) -> None:
        db_dir = os.path.dirname(self.db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS user_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    username TEXT,
                    full_name TEXT,
                    prompt_text TEXT,
                    photo_file_id TEXT,
                    raw_payload TEXT NOT NULL,
                    status TEXT NOT NULL
                )
                """
            )
            await db.commit()

    async def save(self, request: UserRequest) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO user_requests (
                    created_at,
                    mode,
                    user_id,
                    username,
                    full_name,
                    prompt_text,
                    photo_file_id,
                    raw_payload,
                    status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    request.mode,
                    request.user_id,
                    request.username,
                    request.full_name,
                    request.prompt_text,
                    request.photo_file_id,
                    json.dumps(request.raw_payload, ensure_ascii=False),
                    request.status,
                ),
            )
            await db.commit()

    async def get_recent(self, limit: int = 10) -> list[dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """
                SELECT created_at, mode, user_id, username, full_name, prompt_text, photo_file_id, status
                FROM user_requests
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ) as cursor:
                rows = await cursor.fetchall()
        return [dict(row) for row in rows]

