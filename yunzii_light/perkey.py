"""Per-key colour data and the B75 PRO MAX's physical LED layout.

The stock firmware only exposes one colour for the whole RGB Matrix.  The
optional hybrid firmware adds VialRGB's persistent Direct effect, which takes
one HSV triple per LED.  This module keeps the hardware coordinates out of the
UI and validates every value before it can reach the keyboard.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .constants import PERKEY_EFFECT
from .layout import KEYS

LED_COUNT = 85

# The vendor rgb_matrix layout is ordered by physical LED, not by keycap.
# Entries 0..82 are on keys, 83..84 are auxiliary/underglow emitters.  Enter
# and Left Shift each have a second emitter; those deliberate duplicates must
# be painted together with their sibling so a single key looks uniform.
_PRIMARY_LEDS = (
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12,
    13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27,
    28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42,
    43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55,
    57, 58, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72,
    73, 74, 75, 76, 77, 78, 79, 80, 81, 82,
)
_EXTRA_LEDS: dict[int, tuple[int, ...]] = {55: (56,), 58: (59,)}

KEY_LED_INDICES: tuple[tuple[int, ...], ...] = tuple(
    (primary,) + _EXTRA_LEDS.get(primary, ()) for primary in _PRIMARY_LEDS
)
EDITABLE_LEDS: frozenset[int] = frozenset(
    led for group in KEY_LED_INDICES for led in group
)
AUXILIARY_LEDS: tuple[int, ...] = (83, 84)

# Shared with art.draw_keyboard.  A pointer hits the *drawn keycap*, not the
# invisible parts of its layout cell (the margins and the gaps between caps).
KEY_PAD_X = 15.0
KEY_PAD_TOP = 11.0
KEY_INSET = 3.0
KEY_CORNER_RADIUS = 7.0

HSVColor = tuple[int, int, int]
ColorList = tuple[HSVColor, ...]


def _clean_label(index: int) -> str:
    label = KEYS[index][5]
    if not label:
        return "Space"
    matrix = KEYS[index][0]
    # KEYS is in reading order and includes the navigation column inside the
    # rows, so these are matrix positions, not positions in a bare key row.
    if matrix == "4,0":
        return "Left Shift"
    if matrix == "4,12":
        return "Right Shift"
    if matrix == "5,0":
        return "Left Ctrl"
    if matrix == "5,11":
        return "Right Ctrl"
    if matrix == "5,2":
        return "Left Alt"
    if matrix == "5,9":
        return "Right Alt"
    return {
        "↑": "Up arrow",
        "↓": "Down arrow",
        "←": "Left arrow",
        "→": "Right arrow",
    }.get(label, label)


KEY_NAMES: tuple[str, ...] = tuple(_clean_label(i) for i in range(len(KEYS)))


def blank_colors() -> list[HSVColor]:
    return [(0, 0, 0) for _ in range(LED_COUNT)]


def validate_colors(colors: Iterable[Sequence[int]]) -> ColorList:
    """Return an immutable, byte-safe 85-entry copy or raise a clear error."""
    try:
        values = list(colors)
    except TypeError as exc:
        raise ValueError("Per-key colours must be a list of 85 HSV triples") from exc
    if len(values) != LED_COUNT:
        raise ValueError(f"Per-key colours need {LED_COUNT} LEDs; got {len(values)}")
    result: list[HSVColor] = []
    for index, color in enumerate(values):
        try:
            raw = tuple(color)
        except TypeError as exc:
            raise ValueError(f"LED {index} is not an HSV triple") from exc
        if len(raw) != 3:
            raise ValueError(f"LED {index} is not an HSV triple")
        checked: list[int] = []
        for channel, value in zip(("hue", "saturation", "brightness"), raw):
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
                raise ValueError(f"LED {index} {channel} must be an integer from 0 to 255")
            checked.append(value)
        result.append((checked[0], checked[1], checked[2]))
    return tuple(result)


def paint_key(colors: Sequence[HSVColor], key_index: int, color: Sequence[int]) -> list[HSVColor]:
    """Return a new colour list with the chosen key's emitters all updated."""
    if isinstance(key_index, bool) or not isinstance(key_index, int) or not 0 <= key_index < len(KEYS):
        raise ValueError("No such key")
    checked = validate_colors(colors)
    triple = validate_colors([color] + [(0, 0, 0)] * 84)[0]
    result = list(checked)
    for led in KEY_LED_INDICES[key_index]:
        result[led] = triple
    return result


def clear_key(colors: Sequence[HSVColor], key_index: int) -> list[HSVColor]:
    return paint_key(colors, key_index, (0, 0, 0))


def fill_colors(colors: Sequence[HSVColor], color: Sequence[int]) -> list[HSVColor]:
    """Return a new colour list with every key (and its sibling LEDs) set."""
    checked = validate_colors(colors)
    triple = validate_colors([color] + [(0, 0, 0)] * 84)[0]
    result = list(checked)
    for led in EDITABLE_LEDS:
        result[led] = triple
    return result


def key_color(colors: Sequence[HSVColor], key_index: int) -> HSVColor:
    if not 0 <= key_index < len(KEY_LED_INDICES):
        raise ValueError("No such key")
    return tuple(colors[_PRIMARY_LEDS[key_index]])  # type: ignore[return-value]


def key_at_position(x: float, y: float) -> int | None:
    """Map a point in keyboard-grid units to a key index, for click/drag paint."""
    for index, (_matrix, kx, ky, kw, kh, _legend) in enumerate(KEYS):
        if kx <= x <= kx + kw and ky <= y <= ky + kh:
            return index
    return None


def key_box(
    index: int,
    *,
    left: float = 0.0,
    top: float = 0.0,
    unit: float = 1.0,
) -> tuple[float, float, float, float]:
    """Bounding box of the keycap that :func:`art.draw_keyboard` draws."""
    _matrix, x, y, width, height, _legend = KEYS[index]
    x1 = left + KEY_PAD_X + x * unit + KEY_INSET
    y1 = top + KEY_PAD_TOP + y * unit + KEY_INSET
    return (x1, y1, x1 + width * unit - KEY_INSET * 2, y1 + height * unit - KEY_INSET * 2)


def _inside_rounded_box(
    x: float, y: float, box: tuple[float, float, float, float], radius: float
) -> bool:
    x1, y1, x2, y2 = box
    if not (x1 <= x <= x2 and y1 <= y <= y2):
        return False
    # Only the four rounded corners need a curved boundary; everywhere else
    # the keycap is a plain rectangle.  Include the outline itself.
    cx = x1 + radius if x < x1 + radius else x2 - radius if x > x2 - radius else x
    cy = y1 + radius if y < y1 + radius else y2 - radius if y > y2 - radius else y
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius**2


def key_at_canvas_position(
    x: float,
    y: float,
    *,
    left: float,
    top: float,
    unit: float,
) -> int | None:
    """Return the key whose visible rounded keycap contains a canvas point."""
    for index in range(len(KEYS)):
        box = key_box(index, left=left, top=top, unit=unit)
        if _inside_rounded_box(x, y, box, KEY_CORNER_RADIUS):
            return index
    return None


PRESET_NAMES: tuple[str, ...] = (
    "Aurora", "Sunset", "Lagoon", "Rainbow", "Ember", "Sakura",
    "Ocean", "Neon", "Candy", "Forest", "Twilight", "Frost",
)


def preset_colors(name: str) -> list[HSVColor]:
    """Build a friendly starter gradient, one byte-safe HSV triple per LED."""
    if name not in PRESET_NAMES:
        raise ValueError(f"Unknown per-key preset: {name!r}")
    colors = blank_colors()
    for key_index, (_matrix, x, y, width, height, _legend) in enumerate(KEYS):
        nx = (x + width / 2.0) / 16.5
        ny = (y + height / 2.0) / 6.2
        if name == "Aurora":
            hue = int((134 + 74 * nx + 19 * ny) % 256)
            saturation = int(222 - 26 * ny)
            value = int(242 - 28 * ny + 9 * nx)
        elif name == "Sunset":
            hue = int((204 + 69 * nx + 13 * ny) % 256)
            saturation = int(215 + 20 * nx)
            value = 255
        elif name == "Lagoon":
            hue = int((112 + 78 * nx + 21 * ny) % 256)
            saturation = 235
            value = int(246 - 24 * ny)
        elif name == "Rainbow":
            hue = int((nx * 256.0) % 256)
            saturation = 228
            value = int(248 - 12 * ny)
        elif name == "Ember":
            hue = int((1 + 33 * nx + 4 * ny) % 256)
            saturation = int(246 - 26 * ny)
            value = int(202 + 44 * nx)
        elif name == "Sakura":
            hue = int((225 + 27 * nx + 10 * ny) % 256)
            saturation = int(132 - 24 * ny)
            value = int(250 + 4 * (1 - ny))
        elif name == "Ocean":
            hue = int((174 - 52 * nx + 12 * ny) % 256)
            saturation = int(238 - 18 * ny)
            value = int(240 - 16 * ny - 12 * nx)
        elif name == "Neon":
            hue = int((226 - 102 * nx + 16 * ny) % 256)
            saturation = int(250 - 8 * ny)
            value = int(244 + 11 * nx)
        elif name == "Candy":
            hue = int((246 + nx * 410 + ny * 16) % 256)
            saturation = int(164 - 30 * ny)
            value = int(250 + 3 * (1 - ny))
        elif name == "Forest":
            hue = int((106 - 54 * nx + 10 * ny) % 256)
            saturation = int(224 - 28 * ny)
            value = int(226 - 25 * ny - 5 * nx)
        elif name == "Twilight":
            hue = int((166 + 69 * nx + 8 * ny) % 256)
            saturation = int(238 - 30 * ny)
            value = int(214 + 30 * (1 - ny))
        else:  # Frost
            hue = int((141 + 33 * nx + 8 * ny) % 256)
            saturation = int(100 - 68 * nx)
            value = int(250 - 12 * ny)
        color = (max(0, min(255, hue)), max(0, min(255, saturation)), max(0, min(255, value)))
        for led in KEY_LED_INDICES[key_index]:
            colors[led] = color
    return colors


__all__ = [
    "AUXILIARY_LEDS",
    "EDITABLE_LEDS",
    "HSVColor",
    "KEY_CORNER_RADIUS",
    "KEY_INSET",
    "KEY_LED_INDICES",
    "KEY_NAMES",
    "KEY_PAD_TOP",
    "KEY_PAD_X",
    "LED_COUNT",
    "PERKEY_EFFECT",
    "PRESET_NAMES",
    "blank_colors",
    "clear_key",
    "fill_colors",
    "key_at_canvas_position",
    "key_at_position",
    "key_box",
    "key_color",
    "paint_key",
    "preset_colors",
    "validate_colors",
]
