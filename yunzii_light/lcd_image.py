"""Prepare still pictures and animated GIFs for the keyboard's 160 x 96 LCD.

Everything in this module is local image processing: nothing here writes to
the device.  The prepared frames use RGB565, the format the display controller
actually accepts.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageOps, UnidentifiedImageError

from .lcd_protocol import (
    GIF_MAX_FPS,
    GIF_MAX_FRAMES,
    LCD_FRAME_BYTES,
    LCD_HEIGHT,
    LCD_WIDTH,
)

FitMode = str
FIT_MODES = ("fit", "crop", "stretch")
FIT_LABELS = {
    "fit": "Fit · keep the whole picture",
    "crop": "Fill · crop the edges",
    "stretch": "Stretch · use the full screen",
}
ROTATIONS = (0, 90, 180, 270)
GIF_TIMING_MODES = ("uniform", "source")
BRIGHTNESS_RANGE = (-100, 100)
GAMMA_RANGE = (0.5, 2.0)
ZOOM_RANGE = (1.0, 3.0)
DEFAULT_ZOOM = 1.0
DEFAULT_FOCUS = 0.5
DEFAULT_BRIGHTNESS = 0
DEFAULT_GAMMA = 1.0


class ImageProblem(ValueError):
    """An image can't be opened or prepared for the LCD."""


@dataclass(frozen=True)
class PreparedPicture:
    image: Image.Image
    pixels: bytes
    title: str
    source_size: tuple[int, int]
    fit: FitMode
    rotation: int
    compare_image: Image.Image
    zoom: float = DEFAULT_ZOOM
    focus_x: float = DEFAULT_FOCUS
    focus_y: float = DEFAULT_FOCUS
    brightness: int = DEFAULT_BRIGHTNESS
    gamma: float = DEFAULT_GAMMA


@dataclass(frozen=True)
class PreparedAnimation:
    frames: tuple[Image.Image, ...]
    pixels: tuple[bytes, ...]
    fps: int
    duration_ms: int
    source_frames: int
    source_size: tuple[int, int]
    title: str
    fit: FitMode
    rotation: int
    compare_frames: tuple[Image.Image, ...]
    frame_indices: tuple[int, ...] = ()
    timing: str = "uniform"
    trim_start: int = 0
    trim_end: int = 0
    frame_delays_ms: tuple[int, ...] = ()
    playback_duration_ms: int = 0
    source_durations_ms: tuple[int, ...] = ()
    zoom: float = DEFAULT_ZOOM
    focus_x: float = DEFAULT_FOCUS
    focus_y: float = DEFAULT_FOCUS
    brightness: int = DEFAULT_BRIGHTNESS
    gamma: float = DEFAULT_GAMMA


def _number(value: Any, name: str, bounds: tuple[float, float]) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    number = float(value)
    low, high = bounds
    if not low <= number <= high:
        raise ValueError(f"{name} must be between {low:g} and {high:g}")
    return number


def _flatten(image: Image.Image, background: tuple[int, int, int]) -> Image.Image:
    if image.mode in ("RGBA", "LA") or (
        image.mode == "P" and "transparency" in image.info
    ):
        rgba = image.convert("RGBA")
        backdrop = Image.new("RGBA", rgba.size, tuple(background) + (255,))
        return Image.alpha_composite(backdrop, rgba).convert("RGB")
    return image.convert("RGB")


def _rotate(image: Image.Image, rotation: int) -> Image.Image:
    if rotation not in ROTATIONS:
        raise ValueError("rotation must be 0, 90, 180, or 270 degrees")
    if rotation == 0:
        return image
    # A positive UI rotation is clockwise; Pillow's positive angles go CCW.
    return image.rotate(-rotation, expand=True, resample=Image.Resampling.BICUBIC)


def adjust_rgb(image: Image.Image, brightness: float = 0, gamma: float = 1.0) -> Image.Image:
    """Apply the user-facing brightness percentage and midtone gamma.

    Brightness is a percentage around the original (0 = unchanged, +100 =
    twice as bright, -100 = black).  Gamma lifts or lowers midtones: 1.0 is
    neutral, >1 is brighter in the midtones without clipping white.  Both are
    applied after cropping, to the 160 x 96 picture the LCD will receive.
    """
    bright = _number(brightness, "brightness", BRIGHTNESS_RANGE)
    tone = _number(gamma, "gamma", GAMMA_RANGE)
    rgb = image.convert("RGB")
    adjusted = rgb
    if bright:
        adjusted = ImageEnhance.Brightness(adjusted).enhance(1.0 + bright / 100.0)
    if abs(tone - 1.0) > 1e-9:
        table = [max(0, min(255, round(255 * ((value / 255.0) ** (1.0 / tone)))))
                 for value in range(256)]
        adjusted = adjusted.point(table * 3)
    return adjusted


def _fit_rgb(
    image: Image.Image,
    fit: FitMode = "fit",
    background: tuple[int, int, int] = (0, 0, 0),
    zoom: float = DEFAULT_ZOOM,
    focus_x: float = DEFAULT_FOCUS,
    focus_y: float = DEFAULT_FOCUS,
) -> Image.Image:
    if fit not in FIT_MODES:
        raise ValueError(f"unknown fit mode: {fit!r}")
    zoom_value = _number(zoom, "zoom", ZOOM_RANGE)
    fx = _number(focus_x, "focus_x", (0.0, 1.0))
    fy = _number(focus_y, "focus_y", (0.0, 1.0))
    if tuple(background) != (0, 0, 0):
        background = (0, 0, 0)
    rgb = image.convert("RGB")
    width, height = rgb.size
    if width < 1 or height < 1:
        raise ValueError("image has no pixels")
    target = (LCD_WIDTH, LCD_HEIGHT)
    if fit == "stretch":
        return rgb.resize(target, Image.Resampling.LANCZOS)
    if fit == "fit":
        scale = min(LCD_WIDTH / width, LCD_HEIGHT / height)
        new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
        resized = rgb.resize(new_size, Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", target, background)
        canvas.paste(resized, ((LCD_WIDTH - new_size[0]) // 2, (LCD_HEIGHT - new_size[1]) // 2))
        return canvas
    # Fill/cover, then zoom within the cover crop.  focus_x/y are the centre of
    # the visible window (0 = far left/top, 1 = far right/bottom).
    scale = max(LCD_WIDTH / width, LCD_HEIGHT / height) * zoom_value
    resized = rgb.resize(
        (max(LCD_WIDTH, round(width * scale)), max(LCD_HEIGHT, round(height * scale))),
        Image.Resampling.LANCZOS,
    )
    left = round((resized.width - LCD_WIDTH) * fx)
    top = round((resized.height - LCD_HEIGHT) * fy)
    return resized.crop((left, top, left + LCD_WIDTH, top + LCD_HEIGHT))


def fit_image(
    image: Image.Image,
    fit: FitMode = "fit",
    rotation: int = 0,
    background: tuple[int, int, int] = (0, 0, 0),
    zoom: float = DEFAULT_ZOOM,
    focus_x: float = DEFAULT_FOCUS,
    focus_y: float = DEFAULT_FOCUS,
    brightness: float = DEFAULT_BRIGHTNESS,
    gamma: float = DEFAULT_GAMMA,
) -> Image.Image:
    """Return a 160 x 96 RGB copy of a Pillow image, honouring EXIF rotation."""
    try:
        oriented = ImageOps.exif_transpose(image)
        flat = _flatten(oriented, background)
        rotated = _rotate(flat, rotation)
        fitted = _fit_rgb(rotated, fit, background, zoom, focus_x, focus_y)
        return adjust_rgb(fitted, brightness, gamma)
    except (OSError, ValueError, TypeError) as exc:
        if isinstance(exc, ImageProblem):
            raise
        raise ImageProblem(f"Could not prepare that picture: {exc}") from exc


def to_rgb565(image: Image.Image) -> bytes:
    """Convert a 160 x 96 image to big-endian RGB565 for the LCD protocol."""
    rgb = image.convert("RGB")
    if rgb.size != (LCD_WIDTH, LCD_HEIGHT):
        raise ValueError(f"LCD images must be {LCD_WIDTH} x {LCD_HEIGHT}, got {rgb.size}")
    source = rgb.tobytes()
    output = bytearray(LCD_FRAME_BYTES)
    out = 0
    for index in range(0, len(source), 3):
        red, green, blue = source[index], source[index + 1], source[index + 2]
        output[out] = (red & 0xF8) | (green >> 5)
        output[out + 1] = ((green & 0x1C) << 3) | (blue >> 3)
        out += 2
    return bytes(output)


def from_rgb565(pixels: bytes) -> Image.Image:
    """Decode RGB565 into a Pillow image (useful for previews and verification)."""
    if len(pixels) != LCD_FRAME_BYTES:
        raise ValueError(f"need {LCD_FRAME_BYTES} RGB565 bytes, got {len(pixels)}")
    output = bytearray(LCD_WIDTH * LCD_HEIGHT * 3)
    out = 0
    for index in range(0, len(pixels), 2):
        value = (pixels[index] << 8) | pixels[index + 1]
        red = (value >> 11) & 0x1F
        green = (value >> 5) & 0x3F
        blue = value & 0x1F
        output[out] = (red << 3) | (red >> 2)
        output[out + 1] = (green << 2) | (green >> 4)
        output[out + 2] = (blue << 3) | (blue >> 2)
        out += 3
    return Image.frombytes("RGB", (LCD_WIDTH, LCD_HEIGHT), bytes(output))


def load_picture(
    path: str | Path,
    fit: FitMode = "fit",
    rotation: int = 0,
    *,
    zoom: float = DEFAULT_ZOOM,
    focus_x: float = DEFAULT_FOCUS,
    focus_y: float = DEFAULT_FOCUS,
    brightness: float = DEFAULT_BRIGHTNESS,
    gamma: float = DEFAULT_GAMMA,
) -> PreparedPicture:
    """Open a still image and prepare its LCD-sized RGB preview and RGB565 bytes."""
    file_path = Path(path)
    try:
        with Image.open(file_path) as source:
            source.load()
            source_size = source.size
            prepared = fit_image(
                source, fit, rotation, zoom=zoom, focus_x=focus_x,
                focus_y=focus_y, brightness=brightness, gamma=gamma,
            )
            compare = fit_image(source, fit, rotation, zoom=zoom, focus_x=focus_x,
                                focus_y=focus_y)
    except (UnidentifiedImageError, OSError, ValueError, TypeError) as exc:
        if isinstance(exc, ImageProblem):
            raise
        raise ImageProblem(f"Could not open that picture: {exc}") from exc
    return PreparedPicture(
        image=prepared,
        pixels=to_rgb565(prepared),
        title=file_path.name,
        source_size=source_size,
        fit=fit,
        rotation=rotation,
        compare_image=compare,
        zoom=float(zoom),
        focus_x=float(focus_x),
        focus_y=float(focus_y),
        brightness=int(brightness),
        gamma=float(gamma),
    )


def _duration_ms(source: Any) -> int:
    try:
        value = int(source.info.get("duration", 100))
    except (TypeError, ValueError, AttributeError):
        value = 100
    return max(20, value)


def _even_sample(indices: list[int], keep: int) -> list[int]:
    """Pick ``keep`` indices spread across ``indices`` (first and last kept)."""
    if keep >= len(indices):
        return list(indices)
    if keep == 1:
        return [indices[len(indices) // 2]]
    return sorted({indices[round(i * (len(indices) - 1) / (keep - 1))] for i in range(keep)})


def _trimmed_duration(durations: list[int], start: int, end: int) -> int:
    return sum(durations[start : end + 1])


def load_animation(
    path: str | Path,
    fit: FitMode = "fit",
    rotation: int = 0,
    fps: int | None = None,
    max_frames: int = GIF_MAX_FRAMES,
    *,
    start_frame: int | None = None,
    end_frame: int | None = None,
    timing: str = "uniform",
    zoom: float = DEFAULT_ZOOM,
    focus_x: float = DEFAULT_FOCUS,
    focus_y: float = DEFAULT_FOCUS,
    brightness: float = DEFAULT_BRIGHTNESS,
    gamma: float = DEFAULT_GAMMA,
) -> PreparedAnimation:
    """Prepare an animated GIF for the LCD's single-rate animation bank.

    ``start_frame``/``end_frame`` are inclusive source-frame bounds.
    ``timing='uniform'`` is the original predictable behaviour: evenly sample
    the trimmed range to ``max_frames`` and play those frames at one adjustable
    FPS.  ``timing='source'`` instead approximates the GIF's per-frame delays
    by repeating frames at one fixed rate the display controller understands;
    total playback stays close to the trimmed section's duration.  In source
    mode the derived FPS is chosen automatically (``fps`` is ignored).
    """
    file_path = Path(path)
    if not 1 <= max_frames <= GIF_MAX_FRAMES:
        raise ValueError(f"max_frames must be from 1 to {GIF_MAX_FRAMES}")
    if fps is not None and (isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= GIF_MAX_FPS):
        raise ImageProblem(f"GIF frame rate must be from 1 to {GIF_MAX_FPS} fps")
    if timing not in GIF_TIMING_MODES:
        raise ImageProblem(f"unknown GIF timing mode: {timing!r}")
    # Validate the look before loading every frame so errors are immediate.
    try:
        _number(zoom, "zoom", ZOOM_RANGE)
        _number(focus_x, "focus_x", (0.0, 1.0))
        _number(focus_y, "focus_y", (0.0, 1.0))
        _number(brightness, "brightness", BRIGHTNESS_RANGE)
        _number(gamma, "gamma", GAMMA_RANGE)
    except (ValueError, TypeError) as exc:
        raise ImageProblem(str(exc)) from exc
    try:
        with Image.open(file_path) as source:
            source_size = source.size
            frame_count = int(getattr(source, "n_frames", 1))
            if frame_count <= 1:
                raise ImageProblem("That GIF only has one frame. Use the picture tab for a still image.")
            start = 0 if start_frame is None else int(start_frame)
            end = frame_count - 1 if end_frame is None else int(end_frame)
            if isinstance(start_frame, bool) or isinstance(end_frame, bool) or start < 0 or end >= frame_count or start > end:
                raise ImageProblem(f"GIF trim range must be between frames 0 and {frame_count - 1}")
            durations: list[int] = []
            for index in range(frame_count):
                source.seek(index)
                durations.append(_duration_ms(source))
            selected = list(range(start, end + 1))
            duration_ms = _trimmed_duration(durations, start, end)
            if timing == "source":
                # Retain one representative per display slot, then fill each
                # slot's real duration with repeated frames at one integer FPS.
                base = _even_sample(selected, min(len(selected), max_frames))
                effective: list[int] = []
                for position, index in enumerate(base):
                    next_index = base[position + 1] if position + 1 < len(base) else end + 1
                    effective.append(sum(durations[index:next_index]))
                candidates: list[tuple[float, int, tuple[int, ...]]] = []
                for candidate_rate in range(1, GIF_MAX_FPS + 1):
                    counts = tuple(max(1, round(effective_ms * candidate_rate / 1000))
                                   for effective_ms in effective)
                    if sum(counts) <= max_frames:
                        error = sum(
                            (counts[i] * 1000.0 / candidate_rate - effective[i]) ** 2
                            for i in range(len(effective))
                        )
                        candidates.append((error, -candidate_rate, counts))
                wanted = base
                if candidates:
                    error, neg_rate, counts = min(candidates)
                    chosen_fps = -neg_rate
                    playback_sequence = [
                        index for index, count in zip(base, counts) for _ in range(count)
                    ]
                else:
                    # Very long individual GIF delays cannot be reproduced
                    # literally within the small hardware bank. Keep the
                    # animation uploadable instead of failing: show one copy
                    # of each retained frame at 1 FPS.
                    chosen_fps = 1
                    playback_sequence = list(base)
            else:
                keep = min(len(selected), max_frames)
                wanted = _even_sample(selected, keep)
                playback_sequence = list(wanted)
                if fps is None:
                    rate = round(len(wanted) * 1000 / max(1, duration_ms))
                    chosen_fps = max(1, min(GIF_MAX_FPS, rate))
                else:
                    chosen_fps = int(fps)
            wanted_set = set(wanted)
            snapshots: dict[int, Image.Image] = {}
            for index in wanted_set:
                source.seek(index)
                snapshots[index] = source.convert("RGBA").copy()
    except (UnidentifiedImageError, OSError, ValueError, TypeError) as exc:
        if isinstance(exc, ImageProblem):
            raise
        raise ImageProblem(f"Could not open that GIF: {exc}") from exc
    prepared_by_index: dict[int, tuple[Image.Image, bytes, Image.Image]] = {}
    for index in wanted:
        source_frame = snapshots[index]
        final = fit_image(source_frame, fit, rotation, zoom=zoom, focus_x=focus_x,
                          focus_y=focus_y, brightness=brightness, gamma=gamma)
        baseline = fit_image(source_frame, fit, rotation, zoom=zoom, focus_x=focus_x,
                             focus_y=focus_y)
        prepared_by_index[index] = (final, to_rgb565(final), baseline)
    previews = tuple(prepared_by_index[index][0] for index in playback_sequence)
    encoded = tuple(prepared_by_index[index][1] for index in playback_sequence)
    compares = tuple(prepared_by_index[index][2] for index in playback_sequence)
    delay_ms = max(1, round(1000 / chosen_fps))
    delays = tuple(delay_ms for _ in playback_sequence)
    return PreparedAnimation(
        frames=previews,
        pixels=encoded,
        fps=chosen_fps,
        duration_ms=duration_ms,
        source_frames=frame_count,
        source_size=source_size,
        title=file_path.name,
        fit=fit,
        rotation=rotation,
        compare_frames=compares,
        frame_indices=tuple(playback_sequence),
        timing=timing,
        trim_start=start,
        trim_end=end,
        frame_delays_ms=delays,
        playback_duration_ms=round(len(playback_sequence) * 1000 / chosen_fps),
        source_durations_ms=tuple(durations),
        zoom=float(zoom),
        focus_x=float(focus_x),
        focus_y=float(focus_y),
        brightness=int(brightness),
        gamma=float(gamma),
    )
