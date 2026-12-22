"""تطبيق Sanad Desktop لنظام Windows — نافذة سطح مكتب بدون شريط علوي تقليدي (Frameless) مع تحكم داخلي أنيق."""

from __future__ import annotations

import os
import traceback
import webbrowser

from sanad_host_launcher import bootstrap_host_env, start_embedded_server, wait_until_ready


class _WindowControlsApi:
    """واجهة جافاسكربت للتحكم بنافذة سطح المكتب من داخل التطبيق (تصغير / تكبير / إغلاق)."""

    def __init__(self) -> None:
        self._window = None
        self._maximized = False

    def bind(self, window: object) -> None:
        self._window = window

    def minimize(self) -> None:
        if self._window is not None:
            self._window.minimize()  # type: ignore[attr-defined]

    def toggle_maximize(self) -> bool:
        if self._window is None:
            return False
        if self._maximized:
            self._window.restore()  # type: ignore[attr-defined]
            self._maximized = False
        else:
            self._window.maximize()  # type: ignore[attr-defined]
            self._maximized = True
        return self._maximized

    def close(self) -> None:
        if self._window is not None:
            self._window.destroy()  # type: ignore[attr-defined]


def main() -> None:
    _, log = bootstrap_host_env()
    port = int(os.environ.get("PORT", "8000"))
    start_embedded_server(log)

    url = f"http://127.0.0.1:{port}"
    if not wait_until_ready(port, timeout_s=25.0):
        log.error("Embedded server failed to become ready for Desktop App")

    try:
        import webview

        api = _WindowControlsApi()
        win = webview.create_window(
            title="",
            url=url,
            width=1260,
            height=840,
            min_size=(920, 620),
            background_color="#0D0D0F",
            frameless=True,
            easy_drag=False,
            js_api=api,
        )
        api.bind(win)
        webview.start(gui="edgechromium")
    except Exception:
        log.error("Desktop WebView error, falling back to browser:\n%s", traceback.format_exc())
        webbrowser.open(url)


if __name__ == "__main__":
    main()
