"""Illustrated, animated preview of the 81-key B75 PRO MAX lighting.

This is intentionally a *stylised* live preview, not a pixel-accurate firmware
renderer. Colours come from the same HSV bytes sent over VIA; animation shapes
are lightweight interpretations of each stock mode so the UI stays responsive.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from .colorutil import hsv_to_rgb, mix_rgb
from .constants import PATTERNS, PERKEY_EFFECT, LightState
from .indicator_status import IndicatorState
from .layout import KEYS
from .perkey import KEY_PAD_TOP, KEY_PAD_X, key_box, key_color

DYN_TAG = "preview_dyn"

INPUT_BG = "#0C131F"
CASE_BG = "#121B2A"
CASE_EDGE = "#2A3A52"
PLATE_BG = "#0A111C"
OFF_LEGEND = "#68768C"


def rgb_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def _hex_rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def knob_angle_degrees(percent: float | None) -> float:
    """Pointer angle for the Windows master volume; rest/unknown points up-right."""
    if percent is None:
        return -62.0
    clamped = max(0.0, min(100.0, float(percent)))
    return 135.0 + 270.0 * clamped / 100.0


def blend(color_a: str, color_b: str, t: float) -> str:
    return rgb_hex(mix_rgb(_hex_rgb(color_a), _hex_rgb(color_b), max(0.0, min(1.0, t))))


def rounded_points(
    x1: float, y1: float, x2: float, y2: float, radius: float, steps: int = 5
) -> list[float]:
    radius = max(0.0, min(radius, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    points: list[float] = []
    corners = (
        (x2 - radius, y1 + radius, -90.0, 0.0),
        (x2 - radius, y2 - radius, 0.0, 90.0),
        (x1 + radius, y2 - radius, 90.0, 180.0),
        (x1 + radius, y1 + radius, 180.0, 270.0),
    )
    for cx, cy, start, end in corners:
        for step in range(steps + 1):
            angle = math.radians(start + (end - start) * step / steps)
            points.extend((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return points


def rounded(
    canvas: Any,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    *,
    fill: str,
    outline: str = "",
    width: float = 1,
    tag: str | tuple[str, ...] | None = None,
) -> int:
    tags = tag if isinstance(tag, tuple) else (() if tag is None else (tag,))
    options: dict[str, Any] = {
        "fill": fill,
        "outline": outline,
        "width": width,
    }
    if tags:
        options["tags"] = tags
    return canvas.create_polygon(rounded_points(x1, y1, x2, y2, radius), **options)


def _hsv(h_deg: float, saturation: int, value: float) -> tuple[int, int, int]:
    hue = int(round((h_deg % 360.0) * 256.0 / 360.0)) % 256
    return hsv_to_rgb(hue, max(0, min(255, int(saturation))), max(0, min(255, int(round(value)))))


def _hash01(value: float) -> float:
    return (math.sin(value * 12.9898 + 4.1414) * 43758.5453) % 1.0


def _beacon_centres(tt: float) -> tuple[tuple[float, float], tuple[float, float]]:
    return (
        (3.1 + 3.0 * math.sin(tt * 0.72), 2.8 + 1.6 * math.cos(tt * 0.54)),
        (13.3 - 3.1 * math.sin(tt * 0.72), 3.9 - 1.5 * math.cos(tt * 0.54)),
    )


def effect_rgb(state: LightState, x: float, y: float, t: float) -> tuple[tuple[int, int, int], float]:
    """Return (effective RGB, 0..1 intensity) for one key centre in grid units."""

    effect = state.effect
    val = float(state.brightness)
    sat = state.saturation
    hue0 = state.hue * 360.0 / 256.0
    if effect == 0 or val <= 0:
        return (0, 0, 0), 0.0
    tt = t * (0.30 + 1.35 * (state.speed / 255.0))

    if effect == 1:
        return _hsv(hue0, sat, val), 1.0

    if effect == 2:  # Breathing
        wave = 0.5 + 0.5 * math.sin(tt * 2.05 - 1.2)
        level = 0.20 + 0.80 * wave
        return _hsv(hue0, sat, val * level), level

    if effect == 3:  # Band Val.
        wave = 0.5 + 0.5 * math.sin(x * 0.92 - tt * 1.9 + y * 0.28)
        level = 0.28 + 0.72 * wave
        return _hsv(hue0 + x * 5.0 + y * 3.0, sat, val * level), level

    if effect == 4:  # Cycle All — one smoothly gliding hue with a gentle drift
        h = hue0 + tt * 40.0 + x * 2.8
        level = 0.86 + 0.14 * math.sin(x * 0.25 + tt * 0.8)
        return _hsv(h, sat, val * level), level

    if effect == 5:  # Cycle Left/Right
        h = hue0 + x * (300.0 / 16.5) + tt * 43.0
        level = 0.84 + 0.16 * math.sin((x + y * 0.6) * 0.35 + tt)
        return _hsv(h, sat, val * level), level

    if effect == 6:  # Cycle Up/Down
        h = hue0 + y * (300.0 / 6.5) + x * 4.0 - tt * 43.0
        level = 0.84 + 0.16 * math.sin((y + x * 0.35) * 0.8 - tt)
        return _hsv(h, sat, val * level), level

    if effect == 7:  # Rainbow Moving Chevron
        h = hue0 + abs(x - 8.25) * 13.5 + y * 8.0 - tt * 31.0
        level = 0.76 + 0.24 * (0.5 + 0.5 * math.sin(x * 0.55 + tt * 3.2))
        return _hsv(h, sat, val * level), level

    if effect == 8:  # Cycle Out/In
        dx = (x - 8.25) / 8.25
        dy = (y - 3.25) / 3.25
        radius = math.sqrt(dx * dx + dy * dy)
        phase = radius * 7.0 - tt * 2.6
        level = 0.23 + 0.77 * (0.5 + 0.5 * math.sin(phase)) ** 2
        return _hsv(hue0 + radius * 65.0 + phase * 5.0, sat, val * level), level

    if effect == 9:  # Cycle Out/In Dual
        d1 = math.hypot(x - 2.8, y - 3.2)
        d2 = math.hypot(x - 13.2, y - 3.2)
        d = min(d1, d2)
        phase = d * 1.55 - tt * 2.5
        level = 0.23 + 0.77 * (0.5 + 0.5 * math.sin(phase)) ** 2
        return _hsv(hue0 + phase * 46.0 + d * 12.0, sat, val * level), level

    if effect == 10:  # Cycle Pinwheel
        dx, dy = x - 8.25, y - 3.25
        angle = math.degrees(math.atan2(dy, dx))
        radius = math.hypot(dx, dy)
        spoke = 0.5 + 0.5 * math.cos(angle * 3.0 - tt * 2.4)
        level = 0.48 + 0.52 * spoke
        h = hue0 + angle * 0.9 + radius * 14.0 + tt * 38.0
        return _hsv(h, sat, val * level), level

    if effect == 11:  # Cycle Spiral
        dx, dy = x - 8.25, y - 3.25
        angle = math.degrees(math.atan2(dy, dx))
        radius = math.hypot(dx, dy)
        phase = angle + radius * 32.0 - tt * 46.0
        level = 0.56 + 0.44 * (0.5 + 0.5 * math.sin(math.radians(phase) * 2.4))
        return _hsv(hue0 + phase * 0.82, sat, val * level), level

    if effect == 12:  # Dual Beacon
        (ax, ay), (bx, by) = _beacon_centres(tt)
        glow_a = math.exp(-((x - ax) ** 2 + (y - ay) ** 2) / 5.2)
        glow_b = math.exp(-((x - bx) ** 2 + (y - by) ** 2) / 5.2)
        level = max(0.11, glow_a, glow_b)
        return _hsv(hue0 + (glow_b - glow_a) * 12.0, sat, val * level), level

    if effect == 13:  # Rainbow Beacon
        (ax, ay), (bx, by) = _beacon_centres(tt)
        glow_a = math.exp(-((x - ax) ** 2 + (y - ay) ** 2) / 5.0)
        glow_b = math.exp(-((x - bx) ** 2 + (y - by) ** 2) / 5.0)
        level = max(0.12, glow_a, glow_b)
        h = hue0 + x * 22.0 + y * 11.0 + tt * 48.0
        return _hsv(h, sat, val * level), level

    if effect == 14:  # Typing Heatmap — warm simulated typing hotspots
        centres = (
            (4.0 + 2.4 * math.sin(tt * 0.45), 2.4 + 1.4 * math.cos(tt * 0.61)),
            (11.1 + 2.3 * math.cos(tt * 0.37), 3.8 + 1.3 * math.sin(tt * 0.52)),
            (7.9 + 3.2 * math.sin(tt * 0.27 + 1.2), 1.5 + 0.6 * math.cos(tt * 0.41)),
        )
        glow = 0.0
        for k, (cx, cy) in enumerate(centres):
            d2 = (x - cx) ** 2 + (y - cy) ** 2
            glow = max(glow, math.exp(-d2 / (1.25 + k * 0.15) ** 2))
        level = 0.045 + 0.955 * glow
        s_eff = max(150, sat)
        return _hsv(5.0 + 36.0 * glow, s_eff, val * level), level

    if effect == 15:  # Digital Rain — falling columns with short glowing tails
        col = int(x // 1.05)
        offset = _hash01(col * 3.17 + 1.0)
        fall = (tt * 0.27 + offset) % 1.0
        head = -0.8 + fall * 8.2
        distance = head - y
        if distance >= 0:
            trail = math.exp(-((distance / 1.05) ** 2))
            head_glow = math.exp(-((distance / 0.32) ** 2))
        else:
            trail, head_glow = 0.0, 0.0
        twinkle = 0.045 + 0.055 * _hash01(col + int((tt * 1.4 + y * 0.13) * 2.0))
        level = max(twinkle, trail * (0.82 + 0.18 * (col % 2)))
        sat_eff = int(sat * (1.0 - 0.55 * head_glow))
        return _hsv(hue0 + col * 4.0 + distance * 4.0, sat_eff, val * level), level

    if effect in (16, 17, 18, 19):
        if effect == 16:  # Reactive Simple — sparkles flash in the chosen colour
            period = 0.72
            slot = int(tt // period)
            frac = tt / period - slot
            level = 0.055
            for k, (cx, cy, radius) in enumerate(
                (
                    (2.2 + _hash01(slot * 2.1 + 0.4) * 12.2, 1.0 + _hash01(slot * 3.3 + 1.7) * 4.6, 1.45),
                    (2.0 + _hash01(slot * 4.7 + 5.1) * 12.4, 1.0 + _hash01(slot * 5.9 + 8.6) * 4.6, 1.2),
                )
            ):
                d2 = (x - cx) ** 2 + (y - cy) ** 2
                level = max(level, 0.90 * math.exp(-d2 / radius ** 2) * (1.0 - frac) ** 0.8)
            return _hsv(hue0, sat, val * level), level

        if effect == 17:  # Reactive Nexus — an expanding ripple from a pressed key
            period = 2.1
            slot = int(tt // period)
            age = tt % period
            sources = ((2.3, 4.5), (6.1, 1.6), (13.2, 2.8), (9.8, 5.0), (4.7, 2.9), (11.8, 4.9))
            cx, cy = sources[slot % len(sources)]
            distance = math.hypot(x - cx, y - cy)
            radius = age * 5.4
            life = max(0.0, 1.0 - age / period) ** 0.65
            ring = math.exp(-(((distance - radius) / 0.85) ** 2)) * life
            core = math.exp(-((distance / 0.85) ** 2)) * math.exp(-age * 3.8)
            level = min(1.0, 0.055 + 0.945 * max(ring, core))
            return _hsv(hue0 + distance * 12.0 + age * 20.0, sat, val * level), level

        # Splash / Solid Splash — little blooms of colour beneath a simulated tap
        period = 1.65
        slot = int(tt // period)
        age = tt % period
        fraction = age / period
        level = 0.05
        splashes = (
            (2.6 + _hash01(slot * 1.9 + 0.8) * 11.6, 1.3 + _hash01(slot * 3.7 + 2.2) * 4.2),
            (2.6 + _hash01(slot * 4.3 + 6.4) * 11.6, 1.3 + _hash01(slot * 5.1 + 9.9) * 4.2),
            (2.9 + _hash01(slot * 6.7 + 3.1) * 10.8, 1.6 + _hash01(slot * 8.3 + 7.5) * 3.7),
        )
        glow_best = 0.0
        for k, (cx, cy) in enumerate(splashes):
            distance = math.hypot(x - cx, y - cy)
            radius = age * (2.6 + 1.0 * (k % 2))
            ring = math.exp(-(((distance - radius) / 1.15) ** 2))
            centre = 0.8 * math.exp(-((distance / (0.7 + age * 1.4)) ** 2))
            glow = max(ring, centre) * max(0.0, 1.0 - fraction) ** 0.8
            if glow > glow_best:
                glow_best = glow
        level = min(1.0, 0.05 + 0.95 * glow_best)
        if effect == 18:
            h = hue0 + 22.0 + (x - 8.25) * 22.0 + (y - 3.25) * 19.0 + k * 34.0 + age * 15.0
        else:
            h = hue0 + (x - 8.25) * 2.0
        return _hsv(h, sat, val * level), level

    # An effect outside the stock list: show a steady chosen colour as a fallback.
    return _hsv(hue0, sat, val), 1.0


def draw_keyboard(
    canvas: Any,
    left: float,
    top: float,
    unit: float,
    state: LightState,
    t: float = 0.0,
    *,
    lit: bool = True,
    tag: str = DYN_TAG,
    background: str = INPUT_BG,
    knob_percent: float | None = None,
    knob_muted: bool = False,
    indicators: IndicatorState | None = None,
    key_colors: Sequence[tuple[int, int, int]] | None = None,
    selected_key: int | None = None,
) -> None:
    """Draw the complete keyboard into *canvas*, tagged for easy replacement."""

    pad_x, pad_top, pad_bottom = KEY_PAD_X, KEY_PAD_TOP, 19.0
    grid_x = left + pad_x
    grid_y = top + pad_top
    case_w = 16.5 * unit + pad_x * 2
    case_h = 6.5 * unit + pad_top + pad_bottom
    right = left + case_w
    bottom = top + case_h
    colors: list[tuple[tuple[int, int, int], float]] = []
    avg_r = avg_g = avg_b = 0.0
    active = 0
    for index, (_matrix, x, y, w, h, _label) in enumerate(KEYS):
        if key_colors is not None and lit:
            # key_colors is indexed by physical LED, while this loop walks the
            # reading-order KEYS list.  Read each cap's primary emitter through
            # the same mapping used when painting it.
            rgb = hsv_to_rgb(*key_color(key_colors, index))
            level = max(rgb) / 255.0
        elif lit:
            rgb, level = effect_rgb(state, x + w / 2.0, y + h / 2.0, t)
        else:
            rgb, level = (0, 0, 0), 0.0
        colors.append((rgb, level))
        if max(rgb) > 0:
            avg_r += rgb[0]
            avg_g += rgb[1]
            avg_b += rgb[2]
            active += 1
    if active:
        average = (int(avg_r / active), int(avg_g / active), int(avg_b / active))
        avg_hex = rgb_hex(average)
        # Large, low-contrast halos give the stage a warm/cool ambient wash.
        rounded(canvas, left - 22, top - 11, right + 22, bottom + 19, 34,
                fill=blend(background, avg_hex, 0.07), tag=tag)
        rounded(canvas, left - 9, top - 3, right + 9, bottom + 11, 28,
                fill=blend(background, avg_hex, 0.12), tag=tag)

    # Case shadow, anodised case, and the recessed switch plate.
    rounded(canvas, left + 5, top + 8, right + 5, bottom + 8, 22, fill="#050910", tag=tag)
    rounded(canvas, left, top, right, bottom, 21,
            fill=CASE_BG, outline=CASE_EDGE, width=1.5, tag=tag)
    rounded(canvas, left + 7, top + 6, right - 7, bottom - 7, 15,
            fill=PLATE_BG, outline="#1E2E43", width=1, tag=tag)

    # Keyboard glow pass: softer lights sit behind all keycaps, so the colour
    # spills through the gaps rather than tinting the legends.
    if lit and active:
        for (rgb, _level), (_matrix, x, y, w, h, _label) in zip(colors, KEYS):
            if max(rgb) <= 0:
                continue
            x1, y1, x2, y2 = key_box(index, left=left, top=top, unit=unit)
            rounded(canvas, x1 - 6, y1 - 5, x2 + 6, y2 + 7, 10,
                    fill=blend(background, rgb_hex(rgb), 0.19), tag=tag)
            rounded(canvas, x1 - 2.5, y1 - 1.5, x2 + 2.5, y2 + 3.5, 8,
                    fill=blend(background, rgb_hex(rgb), 0.34), tag=tag)

    # Keycaps and legends.
    arrow_glyphs = {"↑", "↓", "←", "→"}
    for index, ((rgb, level), (_matrix, x, y, w, h, label)) in enumerate(zip(colors, KEYS)):
        x1, y1, x2, y2 = key_box(index, left=left, top=top, unit=unit)
        is_lit = lit and max(rgb) > 0
        if is_lit:
            rgb_hex_value = rgb_hex(rgb)
            strength = max(rgb) / 255.0
            tint = 0.15 + 0.25 * strength
            cap = blend("#0C1420", rgb_hex_value, min(0.62, tint))
            edge = blend(cap, rgb_hex_value, 0.48)
            sheen = blend(cap, "#FFFFFF", 0.075 + 0.035 * strength)
            legend = blend(rgb_hex_value, "#FFFFFF", 0.45 if level > 0.3 else 0.62)
            if strength < 0.10:
                # Very dim values keep the legends readable without faking glow.
                legend = blend(rgb_hex_value, "#96A4B8", 0.5)
        else:
            cap, edge, sheen, legend = "#111A28", "#243248", "#182438", OFF_LEGEND
        rounded(canvas, x1, y1 + 2.2, x2, y2 + 2.2, 7, fill="#050910", tag=tag)
        rounded(canvas, x1, y1, x2, y2, 7, fill=cap, outline=edge, width=1, tag=tag)
        # A slim top sheen and bottom lip make each keycap read as a 3-D cap.
        rounded(canvas, x1 + 2.5, y1 + 2.0, x2 - 2.5, y1 + (y2 - y1) * 0.47, 5,
                fill=sheen, tag=tag)
        rounded(canvas, x1 + 2.5, y2 - 3.2, x2 - 2.5, y2 - 1.2, 1.2,
                fill=blend(sheen, "#FFFFFF", 0.035), tag=tag)
        if label:
            if label in arrow_glyphs:
                font = ("Segoe UI Semibold", 12)
            elif len(label) == 1:
                font = ("Segoe UI Semibold", 10)
            elif len(label) <= 3:
                font = ("Segoe UI Semibold", 9)
            else:
                font = ("Segoe UI Semibold", 8)
            canvas.create_text((x1 + x2) / 2.0, (y1 + y2) / 2.0 - 0.4,
                               text=label, fill=legend, font=font, tags=(tag,))
        if selected_key is not None and index == selected_key:
            rounded(canvas, x1 - 2.3, y1 - 2.3, x2 + 2.3, y2 + 2.3, 8.5,
                    fill="", outline="#F6B486", width=2.4, tag=(tag, "selected_key"))

    # Rotary knob in the top-right recess.
    kx = grid_x + 15.03 * unit
    ky = grid_y + 0.55 * unit
    knob_r = 0.34 * unit
    canvas.create_oval(kx - knob_r - 2.5, ky - knob_r - 1.5, kx + knob_r + 3.5, ky + knob_r + 4.5,
                       fill="#050910", outline="", tags=(tag,))
    canvas.create_oval(kx - knob_r, ky - knob_r, kx + knob_r, ky + knob_r,
                       fill="#26364B", outline="#526B88", width=1.5, tags=(tag,))
    canvas.create_oval(kx - knob_r + 3.2, ky - knob_r + 3.2, kx + knob_r - 3.2, ky + knob_r - 3.2,
                       fill="#172334", outline="#344A63", width=1, tags=(tag,))
    canvas.create_oval(kx - knob_r + 6.2, ky - knob_r + 6.2, kx + knob_r - 6.2, ky + knob_r - 6.2,
                       fill="#101A28", outline="#24364C", width=1, tags=(tag,))
    indicator_angle = math.radians(knob_angle_degrees(knob_percent))
    indicator_color = "#6F8299" if knob_muted and knob_percent is not None else "#F2C39A"
    canvas.create_line(kx + math.cos(indicator_angle) * (knob_r - 8.0),
                       ky + math.sin(indicator_angle) * (knob_r - 8.0),
                       kx + math.cos(indicator_angle) * (knob_r - 3.2),
                       ky + math.sin(indicator_angle) * (knob_r - 3.2),
                       fill=indicator_color, width=2.5, capstyle="round", tags=(tag,))

    # Four status LEDs in the narrow strip between the main block and the
    # navigation column: CAPS, WIN (firmware Win Lock), 2.4G and BT. The strip
    # mirrors the real board's top-to-bottom order, with a dot above each
    # printed label. A true state is lit, false is an unlit LED and None is a
    # hollow ring, so an unreadable state is never presented as "off".
    indicators = indicators or IndicatorState()
    status_lights = (
        ("CAPS", indicators.caps_lock, "#4ED7AA"),
        ("WIN", indicators.win_locked, "#F5A45D"),
        ("2.4G", indicators.link_24g, "#59DB8D"),
        ("BT", indicators.bluetooth, "#5DA9FF"),
    )
    sx = grid_x + 15.25 * unit
    strip_top = grid_y + 1.29 * unit
    strip_bottom = grid_y + 4.08 * unit
    half_w = 10.5
    rounded(canvas, sx - half_w, strip_top, sx + half_w, strip_bottom, 8,
            fill="#080E17", outline="#1B2B3F", width=1, tag=tag)
    row_height = (strip_bottom - strip_top - 9.0) / 4.0
    for index, (label, value, colour) in enumerate(status_lights):
        indicator_tags = (tag, "status_indicator", f"status_{label}")
        centre_y = strip_top + 4.5 + row_height * (index + 0.5)
        dot_y = centre_y - 3.4
        radius = max(2.2, unit * 0.058)
        if value is True:
            glow = max(radius + 2.3, unit * 0.15)
            canvas.create_oval(sx - glow, dot_y - glow, sx + glow, dot_y + glow,
                               fill=blend("#080E17", colour, 0.24), outline="", tags=indicator_tags)
            canvas.create_oval(sx - radius, dot_y - radius, sx + radius, dot_y + radius,
                               fill=colour, outline=blend(colour, "#FFFFFF", 0.3),
                               width=0.8, tags=indicator_tags)
            label_fill = blend(colour, "#FFFFFF", 0.55)
        elif value is False:
            canvas.create_oval(sx - radius, dot_y - radius, sx + radius, dot_y + radius,
                               fill="#17263A", outline="#30445D", width=0.8, tags=indicator_tags)
            label_fill = "#7C8EA5"
        else:
            canvas.create_oval(sx - radius, dot_y - radius, sx + radius, dot_y + radius,
                               fill="#0A1623", outline="#6A839C", width=1.1, tags=indicator_tags)
            label_fill = "#5E748D"
        canvas.create_text(sx, centre_y + 5.4, text=label, fill=label_fill,
                           font=("Segoe UI Semibold", 6), tags=indicator_tags)


def pattern_markup(effect: int) -> tuple[str, str]:
    if effect == PERKEY_EFFECT:
        return (
            "Per-key colors",
            "Each key keeps its own color. Paint a new look and save it to the keyboard.",
        )
    pattern = PATTERNS[effect] if 0 <= effect < len(PATTERNS) else None
    if pattern is None:
        return f"Effect {effect}", "A lighting mode reported by the keyboard."
    return pattern.name, pattern.description
