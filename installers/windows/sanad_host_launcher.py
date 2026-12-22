"""تطبيق Sanad Windows Server (Host) — يعمل في الخلفية مع أيقونة شريط المهام وواجهة الويب."""

from __future__ import annotations

import logging
import os
import secrets
import sqlite3
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path


def _setup_logging(log_dir: Path) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "host.log"
    # في تطبيقات PyInstaller (--noconsole) تكون sys.stdout و sys.stderr قيمتهما None
    # مما يسبب انهيار uvicorn عند فحص sys.stdout.isatty()
    if sys.stdout is None:
        sys.stdout = open(log_file, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(log_file, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8")],
        force=True,
    )
    return logging.getLogger("sanad.windows")


def bootstrap_host_env() -> tuple[Path, logging.Logger]:
    base_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Sanad"
    data_dir = base_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    log = _setup_logging(base_dir / "logs")

    env_file = base_dir / ".env"
    if not env_file.exists():
        env_file.write_text(
            "\n".join(
                [
                    "APP_ENV=prod",
                    f"DATABASE_URL=sqlite+aiosqlite:///{(data_dir / 'sanad.db').as_posix()}",
                    f"ENC_KEY={secrets.token_hex(32)}",
                    f"JWT_SECRET={secrets.token_hex(32)}",
                    f"PEPPER={secrets.token_hex(32)}",
                    "EMBEDDED_WORKER=true",
                    "AUTO_INIT_DB=true",
                    "PORT=8000",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

    # ضمان وجود PEPPER حتى للملفات القديمة
    os.environ.setdefault("PEPPER", secrets.token_hex(32))

    # تطبيق خيار مشاركة Web Client من قاعدة البيانات على عنوان الاستماع
    db_path = data_dir / "sanad.db"
    bind_host = "127.0.0.1"
    if db_path.exists():
        try:
            conn = sqlite3.connect(str(db_path))
            row = conn.execute(
                "SELECT value_json FROM settings WHERE key = 'sanad_host_config'"
            ).fetchone()
            conn.close()
            if row:
                import json

                cfg = json.loads(row[0])
                if cfg.get("web_client_sharing", True):
                    bind_host = "0.0.0.0"
        except Exception:
            bind_host = "127.0.0.1"
    os.environ.setdefault("HOST_BIND", bind_host)

    # تحديد مسار حزمة الويب المدمجة مع التطبيق
    exe_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    exe_dir = Path(sys.executable).resolve().parent
    for candidate in (
        exe_root / "web" / "dist",
        exe_dir / "web" / "dist",
        exe_dir / "_internal" / "web" / "dist",
    ):
        if candidate.is_dir():
            os.environ["SANAD_WEB_DIST"] = str(candidate)
            log.info("Resolved SANAD_WEB_DIST=%s", candidate)
            break

    os.chdir(str(base_dir))
    return base_dir, log


def start_embedded_server(log: logging.Logger) -> threading.Thread:
    def _run() -> None:
        try:
            import uvicorn
            from app.main import app as fastapi_app

            host = os.environ.get("HOST_BIND", "127.0.0.1")
            port = int(os.environ.get("PORT", "8000"))
            log.info("Starting Sanad Host on %s:%d", host, port)
            uvicorn.run(
                fastapi_app,
                host=host,
                port=port,
                log_config=None,
                use_colors=False,
                access_log=False,
            )
        except Exception:
            log.error("Fatal error starting Sanad Host:\n%s", traceback.format_exc())

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return t


def wait_until_ready(port: int, timeout_s: float = 20.0) -> bool:
    import urllib.request

    deadline = time.monotonic() + timeout_s
    url = f"http://127.0.0.1:{port}/healthz"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def main() -> None:
    base_dir, log = bootstrap_host_env()
    port = int(os.environ.get("PORT", "8000"))
    server_thread = start_embedded_server(log)

    def _open_when_ready() -> None:
        if wait_until_ready(port):
            webbrowser.open(f"http://127.0.0.1:{port}")
        else:
            log.error("Server did not become ready within timeout")

    threading.Thread(target=_open_when_ready, daemon=True).start()

    try:
        import pystray
        from PIL import Image

        img = None
        exe_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        exe_dir = Path(sys.executable).resolve().parent
        for cand in (
            exe_root / "sanad.ico",
            exe_dir / "sanad.ico",
            exe_dir / "_internal" / "sanad.ico",
            Path(__file__).resolve().parent / "sanad.ico",
        ):
            if cand.is_file():
                img = Image.open(cand)
                break
        if img is None:
            img = Image.new("RGB", (64, 64), color=(13, 13, 15))

        menu = pystray.Menu(
            pystray.MenuItem("فتح لوحة التحكم", lambda *_: webbrowser.open(f"http://127.0.0.1:{port}")),
            pystray.MenuItem("فتح مجلد السجلات", lambda *_: os.startfile(str(base_dir / "logs"))),
            pystray.MenuItem(
                "التحقق من التحديثات",
                lambda *_: webbrowser.open("https://github.com/DeloNest/Sanad/releases/latest"),
            ),
            pystray.MenuItem("إغلاق Sanad Server", lambda icon, *_: icon.stop()),
        )
        icon = pystray.Icon("SanadServer", img, "Sanad Server", menu)
        icon.run()
    except Exception:
        log.error("Tray icon error:\n%s", traceback.format_exc())
        while server_thread.is_alive():
            time.sleep(1.0)


if __name__ == "__main__":
    main()
