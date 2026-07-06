"""資料存取層：SQLite（aiosqlite）連線、schema 與所有查詢。

資料表：
  tracked_users — 要記錄的人（功能 1）
  sessions      — 每一段語音停留，只存 join_at / leave_at 兩個時間點
"""
import os

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracked_users (
    guild_id INTEGER NOT NULL,
    user_id  INTEGER NOT NULL,
    enabled  INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (guild_id, user_id)
);

CREATE TABLE IF NOT EXISTS sessions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id   INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    channel_id INTEGER NOT NULL,
    join_at    INTEGER NOT NULL,       -- Unix 秒 (UTC)
    leave_at   INTEGER                 -- NULL 表示仍在頻道中
);

CREATE INDEX IF NOT EXISTS idx_sessions_lookup
    ON sessions (guild_id, user_id, join_at);
"""


class Database:
    def __init__(self, path: str):
        self.path = path
        self.conn: aiosqlite.Connection | None = None

    async def connect(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.executescript(SCHEMA)
        await self.conn.commit()

    async def close(self):
        if self.conn:
            await self.conn.close()

    # ------------------------------------------------------------------
    # tracked_users（功能 1：選擇要記錄的人）
    # ------------------------------------------------------------------
    async def add_tracked(self, guild_id: int, user_id: int):
        await self.conn.execute(
            "INSERT INTO tracked_users (guild_id, user_id, enabled) VALUES (?, ?, 1) "
            "ON CONFLICT(guild_id, user_id) DO UPDATE SET enabled=1",
            (guild_id, user_id),
        )
        await self.conn.commit()

    async def remove_tracked(self, guild_id: int, user_id: int):
        await self.conn.execute(
            "DELETE FROM tracked_users WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        )
        await self.conn.commit()

    async def is_tracked(self, guild_id: int, user_id: int) -> bool:
        async with self.conn.execute(
            "SELECT 1 FROM tracked_users WHERE guild_id=? AND user_id=? AND enabled=1",
            (guild_id, user_id),
        ) as cur:
            return await cur.fetchone() is not None

    async def list_tracked(self, guild_id: int) -> list[int]:
        async with self.conn.execute(
            "SELECT user_id FROM tracked_users WHERE guild_id=? AND enabled=1",
            (guild_id,),
        ) as cur:
            return [r["user_id"] for r in await cur.fetchall()]

    # ------------------------------------------------------------------
    # sessions（核心：語音進出紀錄）
    # ------------------------------------------------------------------
    async def open_session(self, guild_id: int, user_id: int, channel_id: int, join_at: int):
        await self.conn.execute(
            "INSERT INTO sessions (guild_id, user_id, channel_id, join_at) VALUES (?, ?, ?, ?)",
            (guild_id, user_id, channel_id, join_at),
        )
        await self.conn.commit()

    async def close_session(self, session_id: int, leave_at: int):
        await self.conn.execute(
            "UPDATE sessions SET leave_at=? WHERE id=?", (leave_at, session_id)
        )
        await self.conn.commit()

    async def close_open_sessions_for_user(self, guild_id: int, user_id: int, leave_at: int):
        """關閉某人所有未結束的 session（防止懸空紀錄）。"""
        await self.conn.execute(
            "UPDATE sessions SET leave_at=? "
            "WHERE guild_id=? AND user_id=? AND leave_at IS NULL",
            (leave_at, guild_id, user_id),
        )
        await self.conn.commit()

    async def get_all_open_sessions(self, guild_id: int):
        async with self.conn.execute(
            "SELECT * FROM sessions WHERE guild_id=? AND leave_at IS NULL",
            (guild_id,),
        ) as cur:
            return await cur.fetchall()

    async def get_sessions_in_range(self, guild_id: int, user_id: int, start_ts: int, end_ts: int):
        """回傳與 [start_ts, end_ts) 有重疊的 session（依 join_at 排序）。"""
        async with self.conn.execute(
            "SELECT * FROM sessions WHERE guild_id=? AND user_id=? "
            "AND join_at < ? AND (leave_at IS NULL OR leave_at > ?) "
            "ORDER BY join_at ASC",
            (guild_id, user_id, end_ts, start_ts),
        ) as cur:
            return await cur.fetchall()
