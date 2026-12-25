"""Conversions shared by the RGB Matrix protocol, sliders and preview art."""

from __future__ import annotations

import colorsys

from .constants import PaletteColor


def clamp_byte(value: int | float) -> int:
    return max(0, min(255, int(round(value))))


def hsv_to_rgb(hue: int, saturation: int, value: int) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb((hue % 256) / 256.0, saturation / 255.0, value / 255.0)
    return (clamp_byte(r * 255), clamp_byte(g * 255), clamp_byte(b * 255))


def rgb_to_hsv(r: int, g: int, b: int) -> tuple[int, int, int]:
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return (int(round(h * 256)) % 256, clamp_byte(s * 255), clamp_byte(v * 255))


def state_rgb(hue: int, saturation: int, brightness: int) -> tuple[int, int, int]:
    """Effective key color (brightness included), used for swatches + hex."""
    return hsv_to_rgb(hue, saturation, brightness)


def state_hex(hue: int, saturation: int, brightness: int) -> str:
    r, g, b = state_rgb(hue, saturation, brightness)
    return f"#{r:02X}{g:02X}{b:02X}"


def parse_hex(text: str) -> tuple[int, int, int]:
    """Parse #RRGGBB or #RGB into RGB bytes. Raises ValueError for bad input."""
    raw = text.strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in raw):
        raise ValueError("Enter a 6-digit hex color such as #FF8A3D")
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def hex_to_hsv(text: str) -> tuple[int, int, int]:
    r, g, b = parse_hex(text)
    return rgb_to_hsv(r, g, b)


def palette_hsv(color: PaletteColor) -> tuple[int, int]:
    hue, saturation, _ = rgb_to_hsv(*color.rgb)
    return hue, saturation


def shade(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return (
        clamp_byte(rgb[0] * factor),
        clamp_byte(rgb[1] * factor),
        clamp_byte(rgb[2] * factor),
    )


def mix_rgb(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        clamp_byte(a[0] + (b[0] - a[0]) * t),
        clamp_byte(a[1] + (b[1] - a[1]) * t),
        clamp_byte(a[2] + (b[2] - a[2]) * t),
    )


def relative_luminance(rgb: tuple[int, int, int]) -> float:
    channels = []
    for value in rgb:
        srgb = value / 255.0
        channels.append(srgb / 12.92 if srgb <= 0.04045 else ((srgb + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

