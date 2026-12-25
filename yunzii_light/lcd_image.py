"""Prepare still pictures and animated GIFs for the keyboard's 160 x 96 LCD."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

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


def _fit_rgb(
    image: Image.Image, fit: FitMode = "fit", background: tuple[int, int, int] = (0, 0, 0)
) -> Image.Image:
    if fit not in FIT_MODES:
        raise ValueError(f"unknown fit mode: {fit!r}")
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
    # "crop" fills like a cover-fit, preserving the centre of the picture.
    scale = max(LCD_WIDTH / width, LCD_HEIGHT / height)
    resized = rgb.resize(
        (max(LCD_WIDTH, round(width * scale)), max(LCD_HEIGHT, round(height * scale))),
        Image.Resampling.LANCZOS,
    )
    left = (resized.width - LCD_WIDTH) // 2
    top = (resized.height - LCD_HEIGHT) // 2
    return resized.crop((left, top, left + LCD_WIDTH, top + LCD_HEIGHT))


def fit_image(
    image: Image.Image,
    fit: FitMode = "fit",
    rotation: int = 0,
    background: tuple[int, int, int] = (0, 0, 0),
) -> Image.Image:
    """Return a 160 x 96 RGB copy of a Pillow image, honouring EXIF rotation."""
    try:
        oriented = ImageOps.exif_transpose(image)
        flat = _flatten(oriented, background)
        rotated = _rotate(flat, rotation)
        return _fit_rgb(rotated, fit, background)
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
    path: str | Path, fit: FitMode = "fit", rotation: int = 0
) -> PreparedPicture:
    """Open a still image and prepare its LCD-sized RGB preview and RGB565 bytes."""
    file_path = Path(path)
    try:
        with Image.open(file_path) as source:
            source.load()
            source_size = source.size
            prepared = fit_image(source, fit, rotation)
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
    )


def _duration_ms(source: Any) -> int:
    try:
        value = int(source.info.get("duration", 100))
    except (TypeError, ValueError, AttributeError):
        value = 100
    return max(20, value)


def load_animation(
    path: str | Path,
    fit: FitMode = "fit",
    rotation: int = 0,
    fps: int | None = None,
    max_frames: int = GIF_MAX_FRAMES,
) -> PreparedAnimation:
    """Open an animated GIF and sample it to at most 160 LCD frames.

    When the source has more frames than fit in the keyboard's bank, frames are
    evenly sampled and the default playback rate is adjusted to keep the
    original overall duration. A supplied fps always wins (1–60).
    """
    file_path = Path(path)
    if not 1 <= max_frames <= GIF_MAX_FRAMES:
        raise ValueError(f"max_frames must be from 1 to {GIF_MAX_FRAMES}")
    if fps is not None and (isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= GIF_MAX_FPS):
        raise ImageProblem(f"GIF frame rate must be from 1 to {GIF_MAX_FPS} fps")
    try:
        with Image.open(file_path) as source:
            source_size = source.size
            frame_count = int(getattr(source, "n_frames", 1))
            if frame_count <= 1:
                raise ImageProblem("That GIF only has one frame. Use the picture tab for a still image.")
            keep = min(frame_count, max_frames)
            if keep == frame_count:
                wanted = list(range(frame_count))
            else:
                wanted = sorted({round(i * (frame_count - 1) / (keep - 1)) for i in range(keep)})
            wanted_set = set(wanted)
            durations: list[int] = []
            snapshots: dict[int, Image.Image] = {}
            for index in range(frame_count):
                source.seek(index)
                durations.append(_duration_ms(source))
                if index in wanted_set:
                    snapshots[index] = source.convert("RGBA").copy()
            total_duration = sum(durations)
            if fps is None:
                rate = round(len(wanted) * 1000 / max(1, total_duration))
                chosen_fps = max(1, min(GIF_MAX_FPS, rate))
            else:
                chosen_fps = int(fps)
            previews: list[Image.Image] = []
            encoded: list[bytes] = []
            for index in wanted:
                prepared = fit_image(snapshots[index], fit, rotation)
                previews.append(prepared)
                encoded.append(to_rgb565(prepared))
    except (UnidentifiedImageError, OSError, ValueError, TypeError) as exc:
        if isinstance(exc, ImageProblem):
            raise
        raise ImageProblem(f"Could not open that GIF: {exc}") from exc
    return PreparedAnimation(
        frames=tuple(previews),
        pixels=tuple(encoded),
        fps=chosen_fps,
        duration_ms=total_duration,
        source_frames=frame_count,
        source_size=source_size,
        title=file_path.name,
        fit=fit,
        rotation=rotation,
    )
