"""مشغّل نواة سند على ويندوز مع أيقونة شريط المهام (System Tray) بدون الحاجة لـ Docker."""

import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent / "server"
if not SERVER_DIR.is_dir():
    SERVER_DIR = Path.cwd()
PYTHON_EXE = Path(sys.executable).with_name("python.exe")


def start_core() -> subprocess.Popen[bytes]:
    env = os.environ.copy()
    env.setdefault("EMBEDDED_WORKER", "true")
    env.setdefault("AUTO_INIT_DB", "true")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        [str(PYTHON_EXE), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(SERVER_DIR),
        env=env,
        creationflags=creationflags,
    )


def main() -> None:
    proc = start_core()
    try:
        import pystray  # type: ignore[import-not-found]
        from PIL import Image, ImageDraw  # type: ignore[import-not-found]

        img = Image.new("RGB", (64, 64), color=(31, 30, 28))
        draw = ImageDraw.Draw(img)
        draw.rectangle([16, 16, 48, 48], outline=(250, 250, 247), width=4)

        def open_ui(_icon: object, _item: object) -> None:
            webbrowser.open("http://127.0.0.1:8000")

        def run_update(_icon: object, _item: object) -> None:
            upd = Path(__file__).resolve().parent / "update.ps1"
            if upd.is_file():
                subprocess.Popen(
                    ["powershell.exe", "-ExecutionPolicy", "Bypass", "-File", str(upd)]
                )
            else:
                webbrowser.open("https://github.com/DeloNest/Sanad/releases/latest")

        def quit_app(icon: object, _item: object) -> None:
            proc.terminate()
            icon.stop()  # type: ignore[attr-defined]

        menu = pystray.Menu(
            pystray.MenuItem("فتح واجهة سند", open_ui, default=True),
            pystray.MenuItem("تحديث سند (GitHub)", run_update),
            pystray.MenuItem("إيقاف سند", quit_app),
        )
        icon = pystray.Icon("Sanad", img, "سند — المساعد الشخصي الذكي", menu)
        icon.run()
    except ImportError:
        # في حال عدم توفر pystray نُبقي النواة تعمل بنظافة في الخلفية
        while proc.poll() is None:
            time.sleep(2)
    finally:
        if proc.poll() is None:
            proc.terminate()


if __name__ == "__main__":
    main()
