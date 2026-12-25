"""Preview-only keycap customisations.

The B75 PRO MAX's built-in status LCD is managed by its firmware and is not
edited by Light Studio. These options describe how the *on-screen* keycaps are
drawn; nothing in this module is sent to the keyboard or changed in firmware.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .layout import KEY_COUNT, KEYS

MAX_LEGEND_LENGTH = 10

# name, hex. Order is also the order used by the editor's swatch grid.
DISPLAY_COLORS: tuple[tuple[str, str], ...] = (
    ("Coral", "#FF8A5B"),
    ("Amber", "#FFC857"),
    ("Citrus", "#D9F26B"),
    ("Mint", "#63E6BE"),
    ("Aqua", "#5CC8FF"),
    ("Iris", "#9D97FF"),
    ("Rose", "#FF8FB3"),
    ("Ivory", "#F4E9D8"),
    ("Slate", "#64748B"),
    ("Violet", "#C58BFF"),
)
DISPLAY_COLOR_BY_HEX = {value: name for name, value in DISPLAY_COLORS}
_HEX_DIGITS = set("0123456789ABCDEF")


def normalize_legend(text: object) -> str:
    """Keep a legend on one line and within the keycap's 10-character budget."""
    if text is None:
        return ""
    clean = str(text).replace("\r", " ").replace("\n", " ").strip()
    return clean[:MAX_LEGEND_LENGTH]


def normalize_display_color(value: object) -> str | None:
    """Return an uppercase #RRGGBB colour, None for the original keycap, or raise."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("A display colour must be #RRGGBB or None.")
    candidate = value.strip().upper()
    if len(candidate) != 7 or not candidate.startswith("#") or any(c not in _HEX_DIGITS for c in candidate[1:]):
        raise ValueError("A display colour must be #RRGGBB or None.")
    return candidate


@dataclass(frozen=True, slots=True)
class KeyOverride:
    legend: str | None = None
    color: str | None = None

    def is_empty(self) -> bool:
        return self.legend is None and self.color is None


@dataclass(slots=True)
class DisplayConfig:
    """Overrides keyed by stable position in ``layout.KEYS`` (zero based)."""

    keys: dict[int, KeyOverride] = field(default_factory=dict)

    def copy(self) -> "DisplayConfig":
        return DisplayConfig({index: KeyOverride(item.legend, item.color) for index, item in self.keys.items()})

    def is_empty(self) -> bool:
        return not self.keys

    def has_customization(self, index: int) -> bool:
        item = self.keys.get(index)
        return item is not None and not item.is_empty()

    def label_for(self, index: int, default: str) -> str:
        item = self.keys.get(index)
        if item is None or item.legend is None:
            return default
        return item.legend

    def color_for(self, index: int) -> str | None:
        item = self.keys.get(index)
        return None if item is None else item.color

    def set_legend(self, index: int, text: object, default: str) -> str:
        """Set or clear an override. Returns the normalised text shown in the Entry."""
        self._validate_index(index)
        clean = normalize_legend(text)
        old = self.keys.get(index, KeyOverride())
        legend = None if clean == default else clean
        new = KeyOverride(legend=legend, color=old.color)
        if new.is_empty():
            self.keys.pop(index, None)
        else:
            self.keys[index] = new
        return clean

    def set_color(self, index: int, color: object) -> str | None:
        self._validate_index(index)
        normalized = normalize_display_color(color)
        old = self.keys.get(index, KeyOverride())
        new = KeyOverride(legend=old.legend, color=normalized)
        if new.is_empty():
            self.keys.pop(index, None)
        else:
            self.keys[index] = new
        return normalized

    def clear_key(self, index: int) -> None:
        self._validate_index(index)
        self.keys.pop(index, None)

    def clear(self) -> None:
        self.keys.clear()

    @staticmethod
    def _validate_index(index: int) -> None:
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < KEY_COUNT:
            raise IndexError("Display key index is out of range.")

    def to_dict(self) -> dict[str, Any]:
        entries: dict[str, Any] = {}
        for index in sorted(self.keys):
            item = self.keys[index]
            if item.is_empty():
                continue
            data: dict[str, Any] = {}
            if item.legend is not None:
                data["legend"] = item.legend
            if item.color is not None:
                data["color"] = item.color
            if data:
                entries[str(index)] = data
        return {"keys": entries}

    @classmethod
    def from_dict(cls, data: object) -> "DisplayConfig":
        result = cls()
        if not isinstance(data, dict):
            return result
        raw_keys = data.get("keys")
        if not isinstance(raw_keys, dict):
            return result
        for raw_index, raw_item in raw_keys.items():
            try:
                index = int(raw_index)
            except (TypeError, ValueError):
                continue
            if isinstance(raw_index, bool) or not 0 <= index < KEY_COUNT or not isinstance(raw_item, dict):
                continue
            default = KEYS[index][5]
            legend: str | None = None
            if isinstance(raw_item.get("legend"), str):
                clean = normalize_legend(raw_item["legend"])
                legend = None if clean == default else clean
            color: str | None = None
            try:
                color = normalize_display_color(raw_item.get("color"))
            except ValueError:
                pass
            item = KeyOverride(legend=legend, color=color)
            if not item.is_empty():
                result.keys[index] = item
        return result
