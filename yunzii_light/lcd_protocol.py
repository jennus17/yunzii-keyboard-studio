"""Packet builders for the YUNZII B75 PRO MAX's 160 x 96 LCD.

The screen shares the wired raw-HID endpoint with VIA lighting, but speaks a
different command language. These pure builders follow the protocol work in
the MIT-licensed ``b75lcd`` project by syauqi (see THIRD_PARTY_NOTICES.md).
Only screen/clock commands are exposed here: there is no path to the
bootloader, firmware, keymap, or other configuration.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass

LCD_WIDTH, LCD_HEIGHT = 160, 96
LCD_FRAME_BYTES = LCD_WIDTH * LCD_HEIGHT * 2
LCD_REPORT_LEN = 63
LCD_HEADER_LEN = 7
LCD_CHUNK = LCD_REPORT_LEN - LCD_HEADER_LEN

OP_ANNOUNCE, OP_DATA, OP_FINISH = 0x40, 0x41, 0x42
ALLOWED_OPS = frozenset({OP_ANNOUNCE, OP_DATA, OP_FINISH})

PK_TIME, PK_DATE = 0x09, 0x0A
PK_GO_HOME, PK_ADD_PIC, PK_TOGGLE_PIC, PK_DEL_PIC, PK_GO_GIF = 0x0B, 0x0C, 0x0D, 0x0E, 0x0F
PK_GUI_EVENT = 0x10
PK_GIF_LENGTH, PK_GIF_COUNT, PK_GIF_RATE = 0x11, 0x12, 0x13
ALLOWED_PK = frozenset(
    {
        PK_TIME,
        PK_DATE,
        PK_GO_HOME,
        PK_ADD_PIC,
        PK_TOGGLE_PIC,
        PK_DEL_PIC,
        PK_GO_GIF,
        PK_GUI_EVENT,
    }
)
GIF_ALLOWED_PK = frozenset({PK_GIF_LENGTH, PK_GIF_COUNT, PK_GIF_RATE})

GIF_PAGE = 1
GIF_MAX_FRAMES = 160
GIF_MAX_FPS = 60
GIF_BANK = 1024
# A report/echo round trip is normally much faster than a display settling
# pause. This conservative allowance is calibrated against the upstream
# b75lcd reference, where 4,581 GIF reports took about 19 seconds end to end.
# Keep it separate from required settle delays: retries and a busy display can
# still make a real transfer take longer than the estimate.
NOMINAL_REPORT_SECONDS = 0.002
# The display module uses a special erase exchange for its GIF bank. These two
# inner packets came from b75-tui's hardware-confirmed Clear GIF capture; they
# are not ordinary ``inner()`` packets, so keep the literal bytes intact.
CLEAR_GIF_ANNOUNCE_1 = bytes((0xA5, 0x5A, 0x12, 0x00, 0x01, 0x05, 0x10, 0x01, 0x00))
CLEAR_GIF_ANNOUNCE_2 = bytes((0xA5, 0x5A, 0x13, 0x00, 0x02, 0xC4, 0x01, 0x01, 0x00))
PAGES = {"home": PK_GO_HOME, "picture": PK_TOGGLE_PIC, "gif": PK_GO_GIF}


class ForbiddenLcdCommand(ValueError):
    """Raised when a frame isn't one of the whitelisted LCD operations."""


@dataclass(frozen=True, slots=True)
class LcdStep:
    """One 63-byte HID payload and how long to let the display settle after it."""

    frame: bytes
    label: str
    settle: float = 0.0


def estimate_transfer_seconds(
    steps: Sequence[LcdStep], *, report_seconds: float = NOMINAL_REPORT_SECONDS
) -> float:
    """Estimate an LCD transfer from its packets and required settling pauses.

    This is a nominal time for a responsive USB connection, not a countdown or
    a guarantee. It deliberately includes the complete packet sequence so it
    also accounts for the periodic multi-second pauses during a GIF upload.
    Busy replies, resends, and other software sharing the device add time.
    """
    if report_seconds < 0:
        raise ValueError("report_seconds must not be negative")
    return sum(max(0.0, step.settle) for step in steps) + len(steps) * report_seconds


def _check_op(op: int) -> None:
    if op not in ALLOWED_OPS:
        raise ForbiddenLcdCommand(f"LCD opcode 0x{op:02X} is not allowed")


def _check_inner(cmd: int, *, gif: bool = False) -> None:
    allowed = ALLOWED_PK | (GIF_ALLOWED_PK if gif else frozenset())
    if cmd not in allowed:
        raise ForbiddenLcdCommand(f"LCD command 0x{cmd:02X} is not allowed")


def crc16_modbus(data: bytes) -> int:
    """CRC-16/MODBUS (polynomial 0xA001, initial value 0xFFFF)."""
    value = 0xFFFF
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ 0xA001 if value & 1 else value >> 1
    return value


def inner(cmd: int, length: int, payload: bytes = b"", *, gif: bool = False) -> bytes:
    """Build an inner LCD packet: A5 5A cmd lenHi lenLo crcHi crcLo payload."""
    _check_inner(cmd, gif=gif)
    if not 0 <= int(length) <= 0xFFFF:
        raise ValueError("inner packet length must fit in 16 bits")
    header = bytes((cmd, (length >> 8) & 0xFF, length & 0xFF))
    crc = crc16_modbus(header)
    return b"\xA5\x5A" + header + bytes((crc >> 8, crc & 0xFF)) + bytes(payload)


def frame(
    op: int, offset: int = 0, payload: bytes = b"", length: int | None = None
) -> bytes:
    """Build one checksummed 63-byte outer frame for the screen channel."""
    _check_op(op)
    data = bytes(payload)
    if len(data) > LCD_CHUNK:
        raise ValueError("payload does not fit in one LCD frame")
    if not 0 <= offset <= 0xFFFF:
        raise ValueError("LCD frame offset must fit in 16 bits")
    buf = bytearray(LCD_REPORT_LEN)
    buf[0] = op
    buf[1] = offset & 0xFF
    buf[2] = offset >> 8
    buf[3] = len(data) if length is None else int(length)
    if not 0 <= buf[3] <= 0xFF:
        raise ValueError("LCD frame length must fit in one byte")
    buf[LCD_HEADER_LEN : LCD_HEADER_LEN + len(data)] = data
    checksum = sum(buf) & 0xFFFF
    buf[4] = checksum & 0xFF
    buf[5] = checksum >> 8
    return bytes(buf)


def _message(op: int, data: bytes, label: str, settle: float = 0.0) -> list[LcdStep]:
    data = bytes(data)
    count = max(1, -(-len(data) // LCD_CHUNK))
    steps: list[LcdStep] = []
    for index in range(count):
        offset = index * LCD_CHUNK
        tag = label if count == 1 else f"{label} @{offset}"
        steps.append(
            LcdStep(
                frame(op, offset, data[offset : offset + LCD_CHUNK]),
                tag,
                settle if index == count - 1 else 0.0,
            )
        )
    return steps


def _finish() -> list[LcdStep]:
    return [LcdStep(frame(OP_FINISH, 0, b"", LCD_CHUNK), "finish")]


def tx_time(now: dt.datetime | None = None, rounds: int = 1) -> list[LcdStep]:
    """Set the home-page clock and date to local time."""
    if rounds < 1:
        raise ValueError("rounds must be at least 1")
    stamp = now if now is not None else dt.datetime.now()
    hms = bytes((stamp.hour, stamp.minute, stamp.second))
    ymd = bytes((stamp.year % 100, stamp.isoweekday(), stamp.month, stamp.day))
    steps: list[LcdStep] = []
    for _ in range(rounds):
        steps += _message(OP_ANNOUNCE, inner(PK_TIME, 3), "time announce")
        steps += _message(OP_DATA, hms, f"time {stamp:%H:%M:%S}")
        steps += _finish()
        steps += _message(OP_ANNOUNCE, inner(PK_DATE, 4), "date announce")
        steps += _message(OP_DATA, ymd, f"date {stamp:%Y-%m-%d}")
        steps += _finish()
    return steps


def tx_page(page: str) -> list[LcdStep]:
    """Switch to the home, picture, or GIF page (no flash write)."""
    try:
        command = PAGES[page]
    except KeyError as exc:
        raise ValueError(f"unknown LCD page: {page!r}") from exc
    return _message(OP_ANNOUNCE, inner(command, 0), f"page {page}") + _finish()


def tx_clear_picture() -> list[LcdStep]:
    """Delete the picture currently on the screen (a flash write)."""
    return _message(OP_ANNOUNCE, inner(PK_DEL_PIC, 0), "delete picture") + _finish()


def tx_clear_gif() -> list[LcdStep]:
    """Erase the stored GIF animation (a flash write).

    The vendor's GIF-erase protocol is two announce/finish pairs with distinct
    nine-byte payloads and no settling delay between the four reports. It does
    not switch the visible LCD page. Validated against b75-tui's hardware
    captures and checksum fixtures.
    """
    return [
        LcdStep(frame(OP_ANNOUNCE, 0, CLEAR_GIF_ANNOUNCE_1), "clear gif announce 1"),
        *_finish(),
        LcdStep(frame(OP_ANNOUNCE, 0, CLEAR_GIF_ANNOUNCE_2), "clear gif announce 2"),
        *_finish(),
    ]


def tx_picture(pixels: bytes, replace: bool = False) -> list[LcdStep]:
    """Upload one RGB565 frame. By default append, which never deletes a picture."""
    if len(pixels) != LCD_FRAME_BYTES:
        raise ValueError(
            f"a picture needs exactly {LCD_FRAME_BYTES} bytes of RGB565, got {len(pixels)}"
        )
    steps: list[LcdStep] = []
    if replace:
        steps += tx_clear_picture()
    steps += _message(
        OP_ANNOUNCE, inner(PK_GUI_EVENT, 1, b"\x01"), "picture announce", settle=0.3
    )
    steps += _message(OP_DATA, inner(PK_ADD_PIC, len(pixels)), "picture length", settle=0.03)
    steps += _message(OP_DATA, pixels, "pixels")
    steps += _finish()
    return steps


def tx_gif(frames: list[bytes] | tuple[bytes, ...], fps: int) -> list[LcdStep]:
    """Upload an animation to the GIF page. This is a sizeable flash write."""
    if isinstance(fps, bool) or not isinstance(fps, int) or not 1 <= fps <= GIF_MAX_FPS:
        raise ValueError(f"fps must be from 1 to {GIF_MAX_FPS}")
    if not 1 <= len(frames) <= GIF_MAX_FRAMES:
        raise ValueError(f"need 1 to {GIF_MAX_FRAMES} frames, got {len(frames)}")
    for index, pixels in enumerate(frames):
        if len(pixels) != LCD_FRAME_BYTES:
            raise ValueError(
                f"frame {index} has {len(pixels)} bytes, need {LCD_FRAME_BYTES}"
            )

    mode = GIF_PAGE
    steps: list[LcdStep] = []
    steps += _message(
        OP_ANNOUNCE, inner(PK_GIF_COUNT, 2, bytes((mode, 0)), gif=True), "gif announce"
    )
    steps += _message(
        OP_DATA,
        inner(PK_GIF_RATE, 2, bytes((mode, 0)), gif=True),
        "gif setup",
        settle=0.03,
    )
    for index, pixels in enumerate(frames):
        steps += _message(
            OP_DATA,
            inner(PK_GUI_EVENT, 3, bytes((2, mode, index))),
            f"gif frame {index + 1} header",
            settle=3.0 if index % 16 == 0 else 0.03,
        )
        steps += _message(
            OP_DATA, inner(PK_GIF_LENGTH, len(pixels), gif=True), f"gif frame {index + 1} length"
        )
        # Offsets restart at zero for every 1024-byte bank.
        for bank in range(0, len(pixels), GIF_BANK):
            steps += _message(
                OP_DATA,
                pixels[bank : bank + GIF_BANK],
                f"gif frame {index + 1} bank {bank // GIF_BANK}",
                settle=0.03,
            )
    steps += _message(
        OP_DATA,
        inner(PK_GIF_COUNT, 2, bytes((mode, len(frames))), gif=True),
        "gif frame count",
        settle=0.03,
    )
    steps += _message(
        OP_DATA,
        inner(PK_GIF_RATE, 2, bytes((mode, fps)), gif=True),
        "gif fps",
        settle=0.03,
    )
    steps += _finish()
    return steps
