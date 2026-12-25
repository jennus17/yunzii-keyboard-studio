"""Fn-layer shortcuts for the YUNZII B75 PRO MAX.

The stock firmware keeps Windows Fn bindings on layer 1 and macOS Fn bindings
on layer 3. These tables were read from this keyboard with VIA's dynamic
keymap commands. Only the Fn layers are exposed here; base typing layers and
the Fn key itself are never written.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from .protocol import ProtocolError, ViaError

WINDOWS_LAYER = 1
MAC_LAYER = 3
EDITABLE_LAYERS = (WINDOWS_LAYER, MAC_LAYER)
LAYER_NAMES = {WINDOWS_LAYER: "Windows", MAC_LAYER: "macOS"}
TRANSPARENT = 0x0001
HIGHEST_SAFE_LAYER = 3

# Stock bindings captured from the physical keyboard. Keeping the complete
# table means "Restore stock shortcuts" is an offline operation, not a guess.
STOCK_LAYER_1 = {
    (0, 1): 0x00BE, (0, 2): 0x00BD, (0, 3): 0x082B, (0, 4): 0x00B3,
    (0, 5): 0x00B1, (0, 6): 0x00B5, (0, 7): 0x00AC, (0, 8): 0x00AE,
    (0, 9): 0x00AB, (0, 10): 0x00A8, (0, 11): 0x00AA, (0, 12): 0x00A9,
    (1, 1): 0x7E01, (1, 2): 0x7E02, (1, 3): 0x7E03, (1, 4): 0x7E00,
    (1, 8): 0x7E17, (1, 9): 0x7E18, (1, 10): 0x7E19, (1, 13): 0x7820,
    (1, 14): 0x7E1A, (2, 0): 0x7E11, (2, 13): 0x7821, (2, 14): 0x7E1B,
    (3, 2): 0x7E09, (3, 13): 0x7823, (4, 13): 0x7827, (5, 1): 0x7E0B,
    (5, 6): 0x7E0C, (5, 11): 0x7E0D, (5, 12): 0x782A, (5, 13): 0x7828,
    (5, 14): 0x7829,
}
STOCK_LAYER_3 = {
    (0, 1): 0x00BE, (0, 2): 0x00BD, (0, 3): 0x00C1, (0, 4): 0x00C2,
    (0, 7): 0x00AC, (0, 8): 0x00AE, (0, 9): 0x00AB, (0, 10): 0x00A8,
    (0, 11): 0x00AA, (0, 12): 0x00A9, (1, 1): 0x7E01, (1, 2): 0x7E02,
    (1, 3): 0x7E03, (1, 4): 0x7E00, (1, 8): 0x7E17, (1, 9): 0x7E18,
    (1, 10): 0x7E19, (1, 13): 0x7820, (1, 14): 0x7E1A, (2, 0): 0x7E11,
    (2, 13): 0x7821, (2, 14): 0x7E1B, (3, 1): 0x7E0A, (3, 13): 0x7823,
    (4, 13): 0x7827, (5, 6): 0x7E0C, (5, 11): 0x7E0D, (5, 12): 0x782A,
    (5, 13): 0x7828, (5, 14): 0x7829,
}
STOCK_LAYERS = {WINDOWS_LAYER: STOCK_LAYER_1, MAC_LAYER: STOCK_LAYER_3}
EDITABLE_COORDS = frozenset(STOCK_LAYER_1) | frozenset(STOCK_LAYER_3)

# Human labels for the matrix positions that carry Fn actions. Coordinates are
# firmware positions, which is why Enter is (3,13), not the illustration slot.
KEY_LABELS = {
    (0, 1): "F1", (0, 2): "F2", (0, 3): "F3", (0, 4): "F4", (0, 5): "F5",
    (0, 6): "F6", (0, 7): "F7", (0, 8): "F8", (0, 9): "F9", (0, 10): "F10",
    (0, 11): "F11", (0, 12): "F12", (1, 1): "1", (1, 2): "2", (1, 3): "3",
    (1, 4): "4", (1, 8): "8", (1, 9): "9", (1, 10): "0", (1, 13): "Backspace",
    (1, 14): "Delete", (2, 0): "Tab", (2, 13): "\\", (2, 14): "End",
    (3, 1): "A", (3, 2): "S", (3, 13): "Enter", (4, 13): "↑", (5, 1): "Win",
    (5, 6): "Space", (5, 11): "Right Ctrl", (5, 12): "←", (5, 13): "↓",
    (5, 14): "→",
}


@dataclass(frozen=True)
class ShortcutAction:
    code: int
    name: str
    category: str


# Values from the vendor VIA definition and the printed shortcut sheet. The
# deliberately short picker omits reset and a few vendor F-key actions so a
# stray click cannot trigger something surprising.
ACTIONS = (
    ShortcutAction(0x7820, "Backlight on / off", "Lighting"),
    ShortcutAction(0x7821, "Cycle backlight effect", "Lighting"),
    ShortcutAction(0x7823, "Cycle backlight color", "Lighting"),
    ShortcutAction(0x7E11, "White light on / off", "Lighting"),
    ShortcutAction(0x7827, "Backlight brighter", "Lighting"),
    ShortcutAction(0x7828, "Backlight dimmer", "Lighting"),
    ShortcutAction(0x7829, "Blinking speed up", "Lighting"),
    ShortcutAction(0x782A, "Blinking speed down", "Lighting"),
    ShortcutAction(0x7E1A, "Screen on / off", "LCD"),
    ShortcutAction(0x7E17, "LCD: Home screen", "LCD"),
    ShortcutAction(0x7E18, "LCD: Picture screen", "LCD"),
    ShortcutAction(0x7E19, "LCD: GIF screen", "LCD"),
    ShortcutAction(0x7E1B, "Clock: 12H / 24H", "LCD"),
    ShortcutAction(0x7E01, "Bluetooth host 1", "Connection"),
    ShortcutAction(0x7E02, "Bluetooth host 2", "Connection"),
    ShortcutAction(0x7E03, "Bluetooth host 3", "Connection"),
    ShortcutAction(0x7E00, "2.4 GHz wireless host", "Connection"),
    ShortcutAction(0x7E09, "Switch to macOS", "System"),
    ShortcutAction(0x7E0A, "Switch to Windows", "System"),
    ShortcutAction(0x7E0B, "Lock Windows key", "System"),
    ShortcutAction(0x7E0D, "Show battery level", "System"),
    ShortcutAction(0x00BD, "System brightness up", "Media"),
    ShortcutAction(0x00BE, "System brightness down", "Media"),
    ShortcutAction(0x00A8, "Audio mute", "Media"),
    ShortcutAction(0x00A9, "Volume up", "Media"),
    ShortcutAction(0x00AA, "Volume down", "Media"),
    ShortcutAction(0x00AB, "Next track", "Media"),
    ShortcutAction(0x00AC, "Previous track", "Media"),
    ShortcutAction(0x00AE, "Play / pause", "Media"),
    ShortcutAction(0x00B1, "Open mail", "Media"),
    ShortcutAction(0x00B3, "Open My Computer", "Media"),
    ShortcutAction(0x00B5, "Open browser home", "Media"),
    ShortcutAction(0x00C1, "Mac: Mission Control", "Media"),
    ShortcutAction(0x00C2, "Mac: Launchpad", "Media"),
)
ACTION_BY_CODE = {action.code: action for action in ACTIONS}
# These two stock values are uncommon QMK codes; display them honestly instead
# of guessing a misleading friendly name.
FALLBACK_NAMES = {
    0x082B: "F3 shortcut (0x082B)",
    0x7E0C: "Reset keyboard (0x7E0C)",
}

ShortcutMap = dict[int, dict[tuple[int, int], int]]
Change = tuple[int, int, int, int]  # layer, row, column, keycode


def action_name(code: int) -> str:
    action = ACTION_BY_CODE.get(code)
    if action is not None:
        return action.name
    if code == TRANSPARENT or code == 0:
        return "Not assigned"
    return FALLBACK_NAMES.get(code, f"Keycode 0x{code:04X}")


def key_label(row: int, col: int) -> str:
    return KEY_LABELS.get((row, col), f"matrix {row},{col}")


def shortcut_label(row: int, col: int) -> str:
    return f"Fn + {key_label(row, col)}"


def stock_shortcuts() -> ShortcutMap:
    return {layer: dict(values) for layer, values in STOCK_LAYERS.items()}


def normalize_snapshot(raw: Any) -> ShortcutMap:
    """Turn event-safe nested lists back into the internal tuple-keyed map."""
    if isinstance(raw, dict) and "windows" in raw:
        raw = {
            WINDOWS_LAYER: raw.get("windows", []),
            MAC_LAYER: raw.get("macos", []),
        }
    result: ShortcutMap = {}
    for layer in EDITABLE_LAYERS:
        values: dict[tuple[int, int], int] = {}
        source = raw.get(layer, raw.get(str(layer), {})) if isinstance(raw, dict) else {}
        items = source.items() if isinstance(source, dict) else source
        for item in items:
            if isinstance(item, (list, tuple)):
                if len(item) == 2 and isinstance(item[0], (list, tuple)):
                    coord, code = item
                    row, col = int(coord[0]), int(coord[1])
                elif len(item) == 3:
                    row, col, code = (int(part) for part in item)
                else:
                    continue
            else:
                continue
            if (row, col) in EDITABLE_COORDS and 0 <= int(code) <= 0xFFFF:
                values[(row, col)] = int(code)
        result[layer] = values
    return result


def event_snapshot(snapshot: ShortcutMap) -> dict[str, list[list[int]]]:
    """JSON/queue-safe representation used by the service's events."""
    return {
        "windows": [[r, c, snapshot[WINDOWS_LAYER].get((r, c), TRANSPARENT)]
                    for r, c in sorted(EDITABLE_COORDS)],
        "macos": [[r, c, snapshot[MAC_LAYER].get((r, c), TRANSPARENT)]
                  for r, c in sorted(EDITABLE_COORDS)],
    }


def bindings(snapshot: ShortcutMap, layer: int) -> list[tuple[tuple[int, int], int]]:
    return [
        (coord, int(snapshot.get(layer, {}).get(coord, TRANSPARENT)))
        for coord in sorted(EDITABLE_COORDS, key=lambda rc: (rc[0], rc[1]))
        if snapshot.get(layer, {}).get(coord, TRANSPARENT) not in (0, TRANSPARENT)
    ]


def validate_changes(changes: Iterable[Change]) -> list[Change]:
    normalized: list[Change] = []
    seen: set[tuple[int, int, int]] = set()
    for change in changes:
        if len(change) != 4:
            raise ValueError("Each shortcut change needs layer, row, column and keycode")
        layer, row, col, code = change
        if isinstance(layer, bool) or isinstance(row, bool) or isinstance(col, bool) or isinstance(code, bool):
            raise ValueError("Shortcut fields must be integers")
        layer, row, col, code = int(layer), int(row), int(col), int(code)
        if layer not in EDITABLE_LAYERS or (row, col) not in EDITABLE_COORDS:
            raise ValueError("Only existing Fn shortcut positions can be changed")
        if not 0 <= code <= 0xFFFF:
            raise ValueError("A keycode is a 16-bit value")
        if code not in (0, TRANSPARENT, *ACTION_BY_CODE):
            raise ValueError("That action isn't in the shortcut picker")
        key = (layer, row, col)
        if key in seen:
            raise ValueError("A shortcut position may only appear once in a change set")
        seen.add(key)
        normalized.append((layer, row, col, code))
    return normalized


def read_shortcuts(device: Any) -> ShortcutMap:
    layer_count = int(device.get_layer_count())
    if layer_count <= HIGHEST_SAFE_LAYER:
        raise ProtocolError(
            f"This keyboard exposes {layer_count} layers; Windows/macOS Fn layers were not found"
        )
    snapshot: ShortcutMap = {}
    for layer in EDITABLE_LAYERS:
        snapshot[layer] = {
            (row, col): int(device.get_keycode(layer, row, col))
            for row, col in sorted(EDITABLE_COORDS)
        }
    return snapshot


def write_shortcuts(device: Any, changes: Iterable[Change]) -> ShortcutMap:
    """Apply changes, verify every readback, and roll back on any failure."""
    normalized = validate_changes(changes)
    if not normalized:
        return read_shortcuts(device)
    original: dict[tuple[int, int, int], int] = {}
    read_layer_count = int(device.get_layer_count())
    if read_layer_count <= HIGHEST_SAFE_LAYER:
        raise ProtocolError("Windows/macOS Fn layers were not found on this keyboard")
    for layer, row, col, _code in normalized:
        original[(layer, row, col)] = int(device.get_keycode(layer, row, col))
    written: list[tuple[int, int, int, int]] = []
    try:
        for layer, row, col, code in normalized:
            if original[(layer, row, col)] == code:
                continue
            device.set_keycode(layer, row, col, code)
            written.append((layer, row, col, original[(layer, row, col)]))
        for layer, row, col, code in normalized:
            actual = int(device.get_keycode(layer, row, col))
            if actual != code:
                raise ProtocolError(
                    f"The shortcut did not stick at layer {layer}, row {row}, column {col}"
                )
    except (ViaError, ValueError, RuntimeError) as exc:
        for layer, row, col, previous in reversed(written):
            try:
                device.set_keycode(layer, row, col, previous)
            except Exception:
                pass
        if isinstance(exc, ViaError):
            raise
        raise ProtocolError(f"Could not update the shortcut: {exc}") from exc
    return read_shortcuts(device)
