"""
SQLite 数据库管理

使用 aiosqlite 异步访问, WAL 模式减少写入竞争。

表结构见 IMPLEMENTATION_GUIDE.md §8

TODO: 实现完整的 Repository 层
"""
import aiosqlite
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "db" / "mycrew_desktop.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS chat_sessions (
    id TEXT PRIMARY KEY,
    model TEXT NOT NULL,
    source TEXT NOT NULL,
    title TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT REFERENCES chat_sessions(id),
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS skill_pool (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_name TEXT NOT NULL,
    task_id TEXT,
    tags TEXT NOT NULL,
    summary TEXT NOT NULL,
    token_before INTEGER,
    token_after INTEGER,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
    level TEXT NOT NULL,
    module TEXT NOT NULL,
    project_id TEXT,
    task_id TEXT,
    message TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_runs (
    id TEXT PRIMARY KEY,
    instruction_file TEXT NOT NULL,
    project_name TEXT NOT NULL,
    state TEXT NOT NULL,
    task_total INTEGER DEFAULT 0,
    task_completed INTEGER DEFAULT 0,
    started_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    finished_at DATETIME,
    output_dir TEXT
);
"""


class Database:
    def __init__(self, db_path: Path = DB_PATH):
        self._path = db_path
        self._conn: aiosqlite.Connection | None = None

    async def init(self):
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(str(self._path))
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.executescript(SCHEMA_SQL)
        await self._conn.commit()

    async def close(self):
        if self._conn:
            await self._conn.close()

    @property
    def conn(self) -> aiosqlite.Connection:
        assert self._conn is not None, "Database not initialized"
        return self._conn
