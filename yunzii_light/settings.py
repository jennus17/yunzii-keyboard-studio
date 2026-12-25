"""Persistent, per-user Keyboard Studio preferences."""

from __future__ import annotations

import json
import os
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SETTINGS_VERSION = 3
RECENT_FILE_LIMIT = 6
RECENT_RECIPE_LIMIT = 12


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
    # LCD editor history is deliberately a small, local-only convenience.
    # Paths are absolute; recipes hold only view/transform values, never file
    # contents.  Recent first means the most recently opened file.
    lcd_recent_files: list[str] = field(default_factory=list)
    lcd_recipes: dict[str, dict[str, Any]] = field(default_factory=dict)

    def copy(self) -> "AppSettings":
        return AppSettings(
            close_to_tray=self.close_to_tray,
            minimize_to_tray=self.minimize_to_tray,
            start_with_windows=self.start_with_windows,
            start_minimized=self.start_minimized,
            show_volume=self.show_volume,
            lcd_recent_files=list(self.lcd_recent_files),
            lcd_recipes=deepcopy(self.lcd_recipes),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": SETTINGS_VERSION,
            "close_to_tray": self.close_to_tray,
            "minimize_to_tray": self.minimize_to_tray,
            "start_with_windows": self.start_with_windows,
            "start_minimized": self.start_minimized,
            "show_volume": self.show_volume,
            "lcd_recent_files": list(self.lcd_recent_files),
            "lcd_recipes": deepcopy(self.lcd_recipes),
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
        recent = data.get("lcd_recent_files")
        if isinstance(recent, list):
            result.lcd_recent_files = [
                item for item in recent if isinstance(item, str) and item
            ][:RECENT_FILE_LIMIT]
        recipes = data.get("lcd_recipes")
        if isinstance(recipes, dict):
            for key, value in list(recipes.items())[:RECENT_RECIPE_LIMIT * 3]:
                if not isinstance(key, str) or not isinstance(value, dict):
                    continue
                # Only JSON-like primitive settings are accepted. Unknown keys
                # are ignored by the LCD dialog, and oversized values cannot
                # inflate the settings file.
                clean: dict[str, Any] = {}
                for field_name, field_value in value.items():
                    if not isinstance(field_name, str) or len(field_name) > 32:
                        continue
                    if isinstance(field_value, (str, bool, int, float)) or field_value is None:
                        if isinstance(field_value, str) and len(field_value) > 400:
                            continue
                        clean[field_name] = field_value
                result.lcd_recipes[key] = clean
            # In normal use keys and recent order stay in sync. Keep the
            # persisted map small even if a corrupted file has stray entries.
            # Recipe keys use the same case-normalised form as the dialog.
            # Windows paths keep their display casing in the recent list, so
            # comparing the raw strings would drop every saved recipe on a
            # JSON round-trip.
            allowed = {
                os.path.normcase(os.path.abspath(item))
                for item in result.lcd_recent_files
            }
            result.lcd_recipes = {
                key: value for key, value in result.lcd_recipes.items() if key in allowed
            }
        # Version 1 stored preview-only keycap edits under "display". They were
        # never keyboard settings, so older files are loaded without that field.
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
