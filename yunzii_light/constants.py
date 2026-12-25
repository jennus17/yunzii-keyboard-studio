"""Hardware identifiers and the stock B75 PRO MAX lighting vocabulary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

VENDOR_ID = 0x28E9
PRODUCT_ID = 0x31C8
WIRED_USAGE_PAGE = 0xFF60
WIRED_USAGE = 0x61
WIRED_INTERFACE = 1

RECEIVER_VID = 0x056D
RECEIVER_PID = 0xC077
RECEIVER_USAGE_PAGE = 0xFF00
RECEIVER_USAGE = 0x01
RECEIVER_INTERFACE = 1
RECEIVER_USAGE_ID = 0x0A
BATTERY_QUERY = 0x05

VIA_COMMAND_GET_PROTOCOL_VERSION = 0x01
VIA_COMMAND_SET_VALUE = 0x07
VIA_COMMAND_GET_VALUE = 0x08
VIA_COMMAND_SAVE = 0x09
VIA_CHANNEL_RGB_MATRIX = 0x03
VIA_LIGHTING_BRIGHTNESS = 0x01
VIA_LIGHTING_EFFECT = 0x02
VIA_LIGHTING_SPEED = 0x03
VIA_LIGHTING_COLOR = 0x04

# The B75 PRO MAX shipped with 0x000C; current upstream QMK speaks 0x000D.
# 0x0009 is the oldest QMK VIA protocol with the lighting commands used here.
SUPPORTED_PROTOCOL_MIN = 0x0009
SUPPORTED_PROTOCOL_MAX = 0x000D

USB_INFO = "YUNZII B75 PRO MAX"


class Pattern(NamedTuple):
    name: str
    official: str
    description: str
    animated: bool = False


# Effect IDs are the stock QMK RGB Matrix mode IDs exposed by the VIA definition.
PATTERNS: tuple[Pattern, ...] = (
    Pattern("Lights off", "All Off", "Everything goes dark. Pick a color or another pattern to switch the lights back on."),
    Pattern("Solid color", "Solid Color", "Lights every key in one steady color."),
    Pattern("Breathing", "Breathing", "A slow, rhythmic fade in and out of your chosen color.", True),
    Pattern("Color bands", "Band Val.", "Soft bands of brightness sweep across the keyboard.", True),
    Pattern("Color cycle", "Cycle All", "The whole keyboard glides smoothly through the color wheel.", True),
    Pattern("Drift sideways", "Cycle Left/Right", "A flowing rainbow drifts from left to right.", True),
    Pattern("Vertical drift", "Cycle Up/Down", "A flowing rainbow drifts from top to bottom.", True),
    Pattern("Rainbow chevron", "Rainbow Moving Chevron", "Candy-colored light forms a moving V across the keys.", True),
    Pattern("Ripple out & in", "Cycle Out/In", "Color ripples outward from the center, then folds back in.", True),
    Pattern("Dual ripple", "Cycle Out/In Dual", "Two sets of ripples spread from opposite sides.", True),
    Pattern("Pinwheel", "Cycle Pinwheel", "Color rotates around the keyboard like a spinning pinwheel.", True),
    Pattern("Spiral", "Cycle Spiral", "A swirl of color winds from the center to the edges.", True),
    Pattern("Dual beacon", "Dual Beacon", "Two bright pulses of your chosen color chase across the keys.", True),
    Pattern("Rainbow beacon", "Rainbow Beacon", "Two rainbow pulses chase and overlap across the keyboard.", True),
    Pattern("Typing heatmap", "Typing Heatmap", "Warm colors bloom where you type, then slowly fade behind you.", True),
    Pattern("Digital rain", "Digital Rain", "Cascading columns of light fall down the keyboard, Matrix-style.", True),
    Pattern("Reactive flash", "Solid Reactive Simple", "Reactive sparkles flash in your chosen color as you type.", True),
    Pattern("Reactive ripple", "Solid Reactive Nexus", "Each keypress sends a glowing ripple outward from that key.", True),
    Pattern("Splash", "Splash", "Colorful splashes bloom beneath your fingers as you type.", True),
    Pattern("Solid splash", "Solid Splash", "A single-color splash blooms beneath your fingers as you type.", True),
)

PATTERN_COUNT = len(PATTERNS)
# UI sentinel for the hybrid firmware's per-LED Direct effect.  It is not a
# stock VIA effect id and is never sent to unpatched firmware.
PERKEY_EFFECT = PATTERN_COUNT
DEFAULT_ON_EFFECT = 1


class PaletteColor(NamedTuple):
    name: str
    rgb: tuple[int, int, int]


# Curated starting points. Presets change hue + saturation and keep brightness.
PALETTE: tuple[PaletteColor, ...] = (
    PaletteColor("Tangerine", (255, 122, 26)),
    PaletteColor("Amber", (255, 182, 39)),
    PaletteColor("Lemon", (255, 228, 92)),
    PaletteColor("Mint", (57, 230, 164)),
    PaletteColor("Lagoon", (24, 201, 214)),
    PaletteColor("Azure", (59, 158, 255)),
    PaletteColor("Ultramarine", (77, 99, 255)),
    PaletteColor("Orchid", (178, 102, 255)),
    PaletteColor("Rose", (255, 92, 158)),
    PaletteColor("Cherry", (255, 77, 94)),
)


@dataclass(slots=True)
class LightState:
    """The five 8-bit values the stock RGB Matrix lighting interface exposes."""

    brightness: int = 192
    effect: int = 1
    speed: int = 192
    hue: int = 18
    saturation: int = 230

    def copy(self) -> "LightState":
        return LightState(
            brightness=self.brightness,
            effect=self.effect,
            speed=self.speed,
            hue=self.hue,
            saturation=self.saturation,
        )

    def update(self, field: str, value: int) -> None:
        if field not in ("brightness", "effect", "speed", "hue", "saturation"):
            raise KeyError(field)
        setattr(self, field, max(0, min(255, int(value))))

    def as_dict(self) -> dict[str, int]:
        return {
            "brightness": self.brightness,
            "effect": self.effect,
            "speed": self.speed,
            "hue": self.hue,
            "saturation": self.saturation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, int]) -> "LightState":
        state = cls()
        for name in ("brightness", "effect", "speed", "hue", "saturation"):
            if name in data:
                state.update(name, data[name])
        return state


ANIMATED_EFFECTS = frozenset(i for i, p in enumerate(PATTERNS) if p.animated)


def pattern_for(effect: int) -> Pattern:
    if 0 <= effect < PATTERN_COUNT:
        return PATTERNS[effect]
    return Pattern(f"Effect {effect}", "Unknown effect", "This effect is not in the stock B75 PRO MAX pattern list.")
