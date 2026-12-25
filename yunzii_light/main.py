"""Command-line entry point for Yunzii Keyboard Studio."""

from __future__ import annotations

import argparse
import os
import sys
import tkinter as tk
from pathlib import Path

from . import APP_NAME, __version__
from .app import LightStudioApp
from .service import LightService
from .settings import MemorySettingsStore, SettingsStore, default_settings_path
from .startup import MemoryStartup, RegistryStartup
from .tray import TrayIcon
from .volume import WindowsMasterVolume


def _resource_path(relative: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / relative
    return Path(__file__).resolve().parent.parent / relative


def _prepare_windows() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Yunzii.LightStudio"
        )
    except Exception:
        pass


def _ensure_standard_streams() -> None:
    """Windowed PyInstaller builds have no console; keep argparse and errors safe."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def _load_icon(root: tk.Tk) -> None:
    icon_path = _resource_path("assets/icon.png")
    if not icon_path.exists():
        return
    try:
        icon = tk.PhotoImage(file=str(icon_path))
        root.iconphoto(True, icon)
        # Keep a reference alive for as long as Tk owns the window.
        root._light_studio_icon = icon  # type: ignore[attr-defined]
    except tk.TclError:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yunzii-keyboard-studio",
        description="Control the colors and patterns of a YUNZII B75 PRO MAX keyboard.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="preview the app with a simulated keyboard; never talks to USB hardware",
    )
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="start in the notification area when the system tray is available",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    _ensure_standard_streams()
    args = build_parser().parse_args(argv)
    _prepare_windows()
    try:
        root = tk.Tk(className="YunziiLightStudio")
    except tk.TclError as exc:
        print(f"{APP_NAME} needs a desktop display: {exc}", file=sys.stderr)
        return 1
    _load_icon(root)
    service = LightService(demo=args.demo)
    volume = WindowsMasterVolume() if sys.platform == "win32" else None
    try:
        if args.demo:
            # Demo mode is a safe sandbox: preferences changed during a demo
            # don't alter the real app's Windows startup or saved settings.
            settings_store = MemorySettingsStore()
            startup_manager = MemoryStartup()
        else:
            settings_store = SettingsStore(default_settings_path())
            startup_manager = RegistryStartup() if sys.platform == "win32" else None
        tray_factory = lambda enqueue: TrayIcon(enqueue, _resource_path("assets/icon.ico"))
        app = LightStudioApp(
            root,
            service,
            settings_store=settings_store,
            tray_factory=tray_factory,
            volume_provider=volume,
            startup_manager=startup_manager,
        )
    except Exception:
        service.close(timeout=0.2)
        if volume is not None:
            volume.close()
        root.destroy()
        raise
    try:
        app.start(start_hidden=args.minimized)
    except Exception:
        app.close()
        raise
    try:
        root.mainloop()
    except KeyboardInterrupt:
        app.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
