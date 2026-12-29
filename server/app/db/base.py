"""تهيئة قاعدة البيانات وإدارة الجلسات وضبط WAL والتجمع وتهيئة FTS5 التلقائية."""

import os
import sys
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import AsyncAdaptedQueuePool, NullPool, StaticPool

from app.config import settings

FTS5_INIT_STATEMENTS = (
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS events_fts USING fts5(
        content_norm,
        sender_norm,
        title_norm,
        content='',
        contentless_delete=1,
        tokenize='unicode61 remove_diacritics 2'
    )
    """,
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
        content_norm,
        content='',
        contentless_delete=1,
        tokenize='unicode61 remove_diacritics 2'
    )
    """,
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
        content_norm,
        source_norm,
        content='',
        contentless_delete=1,
        tokenize='unicode61 remove_diacritics 2'
    )
    """,
    """
    CREATE TRIGGER IF NOT EXISTS events_ad AFTER DELETE ON events BEGIN
        DELETE FROM events_fts WHERE rowid = old.rowid;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
        DELETE FROM memories_fts WHERE rowid = old.rowid;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE ON knowledge_chunks BEGIN
        DELETE FROM knowledge_fts WHERE rowid = old.rowid;
    END
    """,
)


class Base(DeclarativeBase):
    """الفئة الأساسية لجميع نماذج قاعدة البيانات."""

    pass


def ensure_db_dir_exists(url: str) -> None:
    """التأكد من وجود مجلد قاعدة البيانات تلقائياً."""
    if "sqlite" in url:
        clean_path = url.split(":///")[-1]
        if clean_path and clean_path != ":memory:":
            db_file = Path(clean_path)
            db_file.parent.mkdir(parents=True, exist_ok=True)


def _is_test_runtime() -> bool:
    """تحديد إن كان الكود يعمل داخل pytest لتجنب ربط اتصالات مجمعة بحلقات أحداث مغلقة."""
    return (
        settings.app_env == "test" or "PYTEST_CURRENT_TEST" in os.environ or "pytest" in sys.modules
    )


def create_engine_and_session(
    database_url: str | None = None,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """إنشاء المحرك وجلسات الاتصال غير المتزامنة مع تفعيل WAL وإعدادات SQLite المحسنة."""
    url = database_url or settings.database_url
    ensure_db_dir_exists(url)

    engine_kwargs: dict[str, Any] = {
        "echo": False,
        "future": True,
    }

    if ":memory:" in url:
        engine_kwargs["poolclass"] = StaticPool
    elif _is_test_runtime():
        engine_kwargs["poolclass"] = NullPool
    else:
        # في الإنتاج: تجمع اتصالات لإعادة استخدام اتصالات SQLite وعدم إعادة تشغيل PRAGMA في كل استعلام
        engine_kwargs["poolclass"] = AsyncAdaptedQueuePool
        engine_kwargs["pool_size"] = 5
        engine_kwargs["max_overflow"] = 10
        engine_kwargs["pool_pre_ping"] = True

    engine = create_async_engine(url, **engine_kwargs)

    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection: Any, connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=10000;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA cache_size=-16000;")
        cursor.execute("PRAGMA temp_store=MEMORY;")
        cursor.close()

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    return engine, session_factory


engine, async_session_factory = create_engine_and_session()


async def init_db(target_engine: AsyncEngine | None = None) -> None:
    """تهيئة الجداول وفهارس FTS5 والمشغلات بشكل حتمي وآمن عند بدء التشغيل."""
    # استيراد النماذج لضمان تسجيلها في Base.metadata
    import app.db.models  # noqa: F401

    eng = target_engine or engine
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for stmt in FTS5_INIT_STATEMENTS:
            await conn.execute(text(stmt.strip()))
        await _migrate_conversations(conn)


async def _migrate_conversations(conn: Any) -> None:
    """Additive migration: chat_messages.conversation_id + move legacy messages into one session."""
    if conn.dialect.name != "sqlite":
        return
    cols = await conn.execute(text("PRAGMA table_info(chat_messages)"))
    names = {row[1] for row in cols.fetchall()}
    if "conversation_id" not in names:
        _backup_sqlite_file()
        await conn.execute(text("ALTER TABLE chat_messages ADD COLUMN conversation_id VARCHAR"))
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_chat_messages_conversation_id "
                "ON chat_messages (conversation_id)"
            )
        )
    orphan = await conn.execute(
        text(
            "SELECT MIN(created_at), MAX(created_at), COUNT(*) FROM chat_messages WHERE conversation_id IS NULL"
        )
    )
    first, last, count = orphan.fetchone()
    if count:
        conv_id = "conv_legacy"
        await conn.execute(
            text(
                "INSERT OR IGNORE INTO conversations "
                "(id, title, category, pinned, archived, title_auto, created_at, updated_at) "
                "VALUES (:id, :title, NULL, 0, 0, 0, :c, :u)"
            ),
            {"id": conv_id, "title": "المحادثات السابقة", "c": first, "u": last},
        )
        await conn.execute(
            text("UPDATE chat_messages SET conversation_id = :id WHERE conversation_id IS NULL"),
            {"id": conv_id},
        )


def _backup_sqlite_file() -> None:
    """Copy the SQLite file before a schema change (never deletes data)."""
    try:
        import shutil
        from datetime import UTC, datetime

        url = settings.database_url
        if ":memory:" in url or "sqlite" not in url:
            return
        db_path = Path(url.split("///", 1)[-1])
        if db_path.exists():
            stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
            shutil.copy2(db_path, db_path.with_name(f"{db_path.name}.bak-{stamp}"))
    except Exception:  # noqa: BLE001
        pass


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """مزود جلسات قاعدة البيانات للـ FastAPI Dependencies."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
