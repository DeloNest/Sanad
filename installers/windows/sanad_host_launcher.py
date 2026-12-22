"""نقطة تشغيل تطبيق Sanad Host المستقل على ويندوز (خادم + واجهة ويب + أيقونة شريط المهام)."""

from __future__ import annotations

import os
import secrets
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _bootstrap_env() -> Path:
    base_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Sanad"
    data_dir = base_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    env_file = base_dir / ".env"

    if not env_file.exists():
        env_file.write_text(
            "\n".join(
                [
                    "APP_ENV=prod",
                    f"DATABASE_URL=sqlite+aiosqlite:///{(data_dir / 'sanad.db').as_posix()}",
                    f"ENC_KEY={secrets.token_hex(32)}",
                    f"JWT_SECRET={secrets.token_hex(32)}",
                    "EMBEDDED_WORKER=true",
                    "AUTO_INIT_DB=true",
                    "HOST_BIND=0.0.0.0",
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

    # تحديد مسار حزمة الويب المدمجة مع التطبيق
    exe_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for candidate in [exe_root / "web" / "dist", Path(sys.executable).resolve().parent / "web" / "dist"]:
        if candidate.exists():
            os.environ["SANAD_WEB_DIST"] = str(candidate)
            break

    return base_dir


def _run_server() -> None:
    import uvicorn

    host = os.environ.get("HOST_BIND", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app.main:app", host=host, port=port, log_level="warning")


def _open_ui_once_ready() -> None:
    import urllib.request

    url = f"http://127.0.0.1:{os.environ.get('PORT', '8000')}"
    for _ in range(40):
        try:
            with urllib.request.urlopen(f"{url}/healthz", timeout=1) as resp:
                if resp.status == 200:
                    webbrowser.open(url)
                    return
        except Exception:
            time.sleep(0.3)


def main() -> None:
    _bootstrap_env()

    server_thread = threading.Thread(target=_run_server, daemon=True)
    server_thread.start()

    threading.Thread(target=_open_ui_once_ready, daemon=True).start()

    try:
        import pystray
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (64, 64), color=(13, 13, 15))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((8, 8, 56, 56), radius=14, fill=(244, 244, 246))
        draw.rounded_rectangle((22, 22, 42, 42), radius=6, fill=(13, 13, 15))

        port = os.environ.get("PORT", "8000")
        menu = pystray.Menu(
            pystray.MenuItem("فتح لوحة التحكم", lambda *_: webbrowser.open(f"http://127.0.0.1:{port}")),
            pystray.MenuItem(
                "التحقق من التحديثات",
                lambda *_: webbrowser.open("https://github.com/DeloNest/Sanad/releases/latest"),
            ),
            pystray.MenuItem("إغلاق Sanad Host", lambda icon, *_: icon.stop()),
        )
        icon = pystray.Icon("SanadHost", img, "Sanad Host", menu)
        icon.run()
    except Exception:
        while server_thread.is_alive():
            time.sleep(1.0)


if __name__ == "__main__":
    main()
