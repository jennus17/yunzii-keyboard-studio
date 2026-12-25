"""Persistent, per-user Light Studio preferences."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .display import DisplayConfig

SETTINGS_VERSION = 1


def default_settings_path() -> Path:
    base = os.environ.get("APPDATA")
    root = Path(base) if base else Path.home() / "AppData" / "Roaming"
    return root / "YunziiLightStudio" / "settings.json"


@dataclass(slots=True)
class AppSettings:
    # Closing the window stays in the tray; Quit is explicit from the tray.
    close_to_tray: bool = True
    minimize_to_tray: bool = False
    start_with_windows: bool = False
    start_minimized: bool = True
    show_volume: bool = True
    display: DisplayConfig = field(default_factory=DisplayConfig)

    def copy(self) -> "AppSettings":
        return AppSettings(
            close_to_tray=self.close_to_tray,
            minimize_to_tray=self.minimize_to_tray,
            start_with_windows=self.start_with_windows,
            start_minimized=self.start_minimized,
            show_volume=self.show_volume,
            display=self.display.copy(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": SETTINGS_VERSION,
            "close_to_tray": self.close_to_tray,
            "minimize_to_tray": self.minimize_to_tray,
            "start_with_windows": self.start_with_windows,
            "start_minimized": self.start_minimized,
            "show_volume": self.show_volume,
            "display": self.display.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: object) -> "AppSettings":
        result = cls()
        if not isinstance(data, dict):
            return result

        def flag(name: str) -> bool:
            value = data.get(name)
            return value if isinstance(value, bool) else getattr(result, name)

        result.close_to_tray = flag("close_to_tray")
        result.minimize_to_tray = flag("minimize_to_tray")
        result.start_with_windows = flag("start_with_windows")
        result.start_minimized = flag("start_minimized")
        result.show_volume = flag("show_volume")
        result.display = DisplayConfig.from_dict(data.get("display"))
        return result


class SettingsStore:
    """Small JSON store with atomic replacement and forgiving loads."""

    def __init__(self, path: str | os.PathLike[str] | None = None):
        self.path = Path(path) if path is not None else default_settings_path()

    def load(self) -> AppSettings:
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return AppSettings()
        return AppSettings.from_dict(data)

    def save(self, settings: AppSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        payload = json.dumps(settings.to_dict(), indent=2, ensure_ascii=False) + "\n"
        try:
            with temporary.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        except OSError:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise


class MemorySettingsStore(SettingsStore):
    """In-memory store used by tests and by apps that do not pass a store."""

    def __init__(self, settings: AppSettings | None = None):
        self.path = Path(":memory:")
        self._settings = (settings or AppSettings()).copy()

    def load(self) -> AppSettings:
        return self._settings.copy()

    def save(self, settings: AppSettings) -> None:
        self._settings = settings.copy()
