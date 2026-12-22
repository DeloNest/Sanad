"""تطبيق Sanad Desktop لنظام Windows — نافذة سطح مكتب أصلية مستقلة (Edge WebView2) مع النواة المدمجة."""

from __future__ import annotations

import os
import traceback
import webbrowser

from sanad_host_launcher import bootstrap_host_env, start_embedded_server, wait_until_ready


def main() -> None:
    _, log = bootstrap_host_env()
    port = int(os.environ.get("PORT", "8000"))
    start_embedded_server(log)

    url = f"http://127.0.0.1:{port}"
    if not wait_until_ready(port, timeout_s=25.0):
        log.error("Embedded server failed to become ready for Desktop App")

    try:
        import webview

        webview.create_window(
            title="Sanad",
            url=url,
            width=1240,
            height=820,
            min_size=(920, 620),
            background_color="#0D0D0F",
        )
        webview.start(gui="edgechromium")
    except Exception:
        log.error("Desktop WebView error, falling back to browser:\n%s", traceback.format_exc())
        webbrowser.open(url)


if __name__ == "__main__":
    main()
