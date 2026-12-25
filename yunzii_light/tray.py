"""System-tray icon adapter. Menu callbacks only enqueue; Tk is driven by app."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from . import APP_NAME

TRAY_COMMANDS = ("show", "lcd", "shortcuts", "settings", "quit")


class TrayIcon:
    """A pystray icon with a plain queue-friendly callback interface."""

    def __init__(
        self,
        enqueue: Callable[[str], None],
        icon_path: str | Path,
        *,
        pystray_module=None,
        pil_image_module=None,
    ):
        self._enqueue = enqueue
        self._icon_path = Path(icon_path)
        self._pystray = pystray_module
        self._image_module = pil_image_module
        self._icon = None
        self._stop_requested = False
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self._icon is not None and not self._stop_requested

    def _load_modules(self) -> None:
        if self._pystray is None:
            import pystray

            self._pystray = pystray
        if self._image_module is None:
            from PIL import Image

            self._image_module = Image

    def _menu(self):
        pystray = self._pystray
        MenuItem = pystray.MenuItem
        Menu = pystray.Menu

        def action(name: str):
            def callback(_icon, _item):
                self._enqueue(name)

            return callback

        return Menu(
            MenuItem("Open Keyboard Studio", action("show"), default=True),
            MenuItem("Customize LCD\u2026", action("lcd")),
            MenuItem("Fn shortcuts\u2026", action("shortcuts")),
            MenuItem("Settings\u2026", action("settings")),
            Menu.SEPARATOR,
            MenuItem("Quit Keyboard Studio", action("quit")),
        )

    def start(self) -> bool:
        if self._icon is not None:
            return not self._stop_requested
        try:
            self._stop_requested = False
            self.error = None
            self._load_modules()
            image = self._image_module.open(self._icon_path)
            image.load()
            icon = self._pystray.Icon("YunziiLightStudio", image, APP_NAME, self._menu())
            icon.run_detached()
            self._icon = icon
            return True
        except Exception as exc:
            self.error = str(exc)
            self._icon = None
            return False

    def notify(self, message: str, title: str = APP_NAME) -> bool:
        if not self.running:
            return False
        try:
            self._icon.notify(message, title)
            return True
        except Exception:
            return False

    def stop(self) -> None:
        icon = self._icon
        if icon is None:
            return
        self._stop_requested = True
        self._icon = None
        try:
            icon.stop()
        except Exception:
            pass
