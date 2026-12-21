"""أداة التحديث الآمن مع النسخ الاحتياطي التلقائي والـ Rollback التلقائي عند الفشل."""

import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path


def backup_sqlite(db_path: Path, backup_dir: Path) -> Path:
    """أخذ نسخة احتياطية نظيفة وآمنة (مع WAL Checkpoint) قبل أي تحديث أو Migration."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    dest = backup_dir / f"{db_path.stem}_{ts}.db"
    src_conn = sqlite3.connect(str(db_path))
    dst_conn = sqlite3.connect(str(dest))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return dest


def restore_sqlite(backup_file: Path, db_path: Path) -> None:
    """استعادة النسخة الاحتياطية مع حذف ملفات -wal و -shm لتفادي تلف SQLite."""
    for suffix in ("-wal", "-shm"):
        stale = Path(f"{db_path}{suffix}")
        if stale.exists():
            stale.unlink()
    shutil.copy2(backup_file, db_path)


def run_safe_update(db_path: Path, backup_dir: Path, migrate_cmd: list[str]) -> bool:
    """تنفيذ تحديث آمن مع استرجاع تلقائي فوري في حال فشل الترحيل."""
    backup_file = backup_sqlite(db_path, backup_dir)
    print(f"[Sanad Updater] Backup created: {backup_file}")
    proc = subprocess.run(migrate_cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"[Sanad Updater] Migration failed! Rolling back... Error:\n{proc.stderr}")
        restore_sqlite(backup_file, db_path)
        print("[Sanad Updater] Rollback completed successfully.")
        return False
    print("[Sanad Updater] Update & migration succeeded.")
    return True


if __name__ == "__main__":
    db = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/secretary.db")
    bdir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("backups")
    ok = run_safe_update(db, bdir, [sys.executable, "-m", "alembic", "upgrade", "head"])
    sys.exit(0 if ok else 1)
