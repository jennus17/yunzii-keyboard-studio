"""Minimal, deliberately narrow VIA lighting, keymap and battery support.

The B75 PRO MAX exposes a 64-byte raw-HID report on wired USB, with report ID
0. VIA commands start at report byte 0 (matching QMK's ``raw_hid_receive``).
hidapi's Windows API requires a report ID prefix on writes and removes it on
reads; ``HidTransport`` handles that boundary. The lighting channel, the
harmless save command, and VIA's dynamic-keymap read/write commands are
implemented here.

Nothing in this module can flash firmware, reset a keymap, or erase EEPROM.
Keymap writes are offered only through the guarded helpers in ``shortcuts.py``.
"""

from __future__ import annotations

import time
from typing import Any

from . import perkey
from .constants import (
    BATTERY_QUERY,
    PRODUCT_ID,
    RECEIVER_INTERFACE,
    RECEIVER_PID,
    RECEIVER_USAGE,
    RECEIVER_USAGE_ID,
    RECEIVER_USAGE_PAGE,
    RECEIVER_VID,
    SUPPORTED_PROTOCOL_MAX,
    SUPPORTED_PROTOCOL_MIN,
    VENDOR_ID,
    VIA_CHANNEL_RGB_MATRIX,
    VIA_COMMAND_GET_PROTOCOL_VERSION,
    VIA_COMMAND_GET_VALUE,
    VIA_COMMAND_SAVE,
    VIA_COMMAND_SET_VALUE,
    VIA_LIGHTING_BRIGHTNESS,
    VIA_LIGHTING_COLOR,
    VIA_LIGHTING_EFFECT,
    VIA_LIGHTING_SPEED,
    WIRED_USAGE,
    WIRED_USAGE_PAGE,
    LightState,
)

# The report ID is not part of this size. hidapi expects one extra zero byte
# on writes (handled by HidTransport), but returns unnumbered reports as-is.
REPORT_SIZE = 64
VIA_PAYLOAD_SIZE = REPORT_SIZE
VIA_COMMAND_GET_KEYCODE = 0x04
VIA_COMMAND_SET_KEYCODE = 0x05
VIA_COMMAND_GET_LAYER_COUNT = 0x11

# VialRGB uses the same VIA get/set envelope, but its own subcommands start
# at 0x40 in report byte 1 (there is no lighting-channel byte).  These are
# implemented by the optional yunzii_hybrid firmware, not by stock firmware.
VIALRGB_PROTOCOL_VERSION = 1
VIALRGB_GET_INFO = 0x40
VIALRGB_GET_MODE = 0x41
VIALRGB_SET_MODE = 0x41
VIALRGB_DIRECT_FASTSET = 0x42
VIALRGB_GET_NUMBER_LEDS = 0x43
VIALRGB_GET_DIRECT_COLORS = 0x45
VIALRGB_DIRECT_CHUNK = 9

# VialRGB IDs are stable across its firmware versions.  Stock VIA exposes the
# raw QMK animation order instead, so only the hybrid path translates through
# this table.  The values mirror the curated PATTERNS order in constants.py.
_PATTERN_TO_VIALRGB: tuple[int, ...] = (
    0, 2, 6, 8, 13, 14, 15, 16, 17, 18,
    19, 20, 21, 22, 29, 30, 31, 37, 39, 41,
)
_VIALRGB_TO_PATTERN: dict[int, int] = {
    vial_id: pattern for pattern, vial_id in enumerate(_PATTERN_TO_VIALRGB)
}
_VIALRGB_TO_PATTERN[1] = perkey.PERKEY_EFFECT  # Direct: per-key colours


class ViaError(RuntimeError):
    """Base class for problems talking to the keyboard."""


class DeviceUnavailable(ViaError):
    """The interface could not be opened (unplugged, busy, or no driver)."""


class HidBackendUnavailable(DeviceUnavailable):
    """The hidapi Python backend itself could not be imported."""


class TransportTimeout(ViaError):
    """No matching HID reply arrived before the deadline."""


class TransportDisconnected(ViaError):
    """The HID handle failed while the keyboard was in use."""


class ProtocolError(ViaError):
    """The keyboard returned an invalid or unhandled VIA reply."""


class UnsupportedProtocol(ViaError):
    """The device answered VIA but not with a protocol generation we know."""

    def __init__(self, version: int):
        self.version = version
        super().__init__(
            f"VIA protocol 0x{version:04X} is not supported "
            f"(expected 0x{SUPPORTED_PROTOCOL_MIN:04X}–0x{SUPPORTED_PROTOCOL_MAX:04X})"
        )


def _load_hid() -> Any:
    try:
        import hid  # type: ignore[import-not-found]
    except Exception as exc:  # pragma: no cover - depends on the host install
        raise HidBackendUnavailable(
            "The hidapi package is not installed. Run: pip install -r requirements.txt"
        ) from exc
    return hid


def _open_hid_device(module: Any, path: Any) -> Any:
    """Open an enumerated hidapi device by its path.

    hidapi 0.16 takes no arguments in ``device()`` and opens the path with a
    separate ``open_path()`` call. Passing a path to the constructor does not
    open the handle, so commands would fail with "not open".
    """
    device: Any = None
    try:
        device = module.device()
        device.open_path(path)
        return device
    except Exception as exc:
        if device is not None:
            try:
                device.close()
            except Exception:
                pass
        raise DeviceUnavailable(
            f"Could not open the keyboard's HID interface: {describe_hid_error(exc)}"
        ) from exc


def _as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return -1


def _matches(info: dict[str, Any], vid: int, pid: int, page: int, usage: int) -> bool:
    if _as_int(info.get("vendor_id")) != vid or _as_int(info.get("product_id")) != pid:
        return False
    # Hidapi's documented keys are usage_page/usage. Interface numbers are not
    # stable across every OS, so the usage pair is the authoritative selector.
    if _as_int(info.get("usage_page")) != page or _as_int(info.get("usage")) != usage:
        return False
    return True


def list_wired_interfaces(hid_module: Any | None = None) -> list[dict[str, Any]]:
    """Return every wired raw-HID collection for the B75 PRO MAX."""
    module = hid_module or _load_hid()
    try:
        entries = module.enumerate(VENDOR_ID, PRODUCT_ID)
    except Exception as exc:
        raise DeviceUnavailable(f"Could not enumerate USB devices: {exc}") from exc
    return [e for e in entries if _matches(e, VENDOR_ID, PRODUCT_ID, WIRED_USAGE_PAGE, WIRED_USAGE)]


def list_receivers(hid_module: Any | None = None) -> list[dict[str, Any]]:
    """Find the I-CHIP 2.4 GHz dongle's read-only battery collection (FF00:01)."""
    module = hid_module or _load_hid()
    try:
        entries = module.enumerate(RECEIVER_VID, RECEIVER_PID)
    except Exception:
        return []
    result: list[dict[str, Any]] = []
    for entry in entries:
        if _as_int(entry.get("vendor_id")) != RECEIVER_VID or _as_int(entry.get("product_id")) != RECEIVER_PID:
            continue
        if _as_int(entry.get("usage_page")) != RECEIVER_USAGE_PAGE:
            continue
        if _as_int(entry.get("usage")) != RECEIVER_USAGE:
            continue
        iface = entry.get("interface_number")
        if iface is not None and _as_int(iface) not in (-1, RECEIVER_INTERFACE):
            continue
        result.append(entry)
    return result


class HidTransport:
    """A tiny adapter around one hidapi device handle."""

    def __init__(self, path: Any, *, hid_module: Any | None = None):
        self.path = path
        module = hid_module or _load_hid()
        self._device = _open_hid_device(module, path)
        self._closed = False
        self.timeout_ms = 350
        # hidapi-python routes a zero timeout through hid_read(), which is
        # blocking unless the handle has been put in nonblocking mode. That
        # mode lets the LCD sender discard stale reports without a 1 ms wait
        # before every packet of a multi-thousand-packet GIF upload.
        self._nonblocking = False
        try:
            setter = getattr(self._device, "set_nonblocking", None)
            if callable(setter):
                setter(1)
                self._nonblocking = True
        except Exception:
            # A platform wrapper without this optional optimization still
            # works: read_report(0) below then uses a finite 1 ms wait.
            self._nonblocking = False

    def exchange(self, request: bytes, timeout_ms: int | None = None) -> bytes:
        """Write one VIA report and read the first reply with the same command.

        ``request`` is report data (64 bytes, command first). The zero report
        ID is added only for the hidapi write buffer and is not sent as data.
        """
        if self._closed:
            raise TransportDisconnected("The HID handle is closed")
        if timeout_ms is None:
            timeout_ms = self.timeout_ms
        report = bytes(request)
        if len(report) > REPORT_SIZE:
            raise ValueError("A VIA report is at most 64 bytes")
        report = report.ljust(REPORT_SIZE, b"\x00")
        command = report[0]
        # hidapi.h: data[0] is always the report ID, followed by report data.
        # For this unnumbered endpoint that is [0x00] + 64 data bytes.
        packet = b"\x00" + report
        try:
            self._device.write(packet)
        except Exception as exc:
            raise TransportDisconnected(f"Writing to the keyboard failed: {exc}") from exc

        deadline = time.monotonic() + max(0.0, timeout_ms / 1000.0)
        while True:
            remaining_ms = max(1, int((deadline - time.monotonic()) * 1000))
            try:
                reply = self._device.read(REPORT_SIZE, remaining_ms)
            except Exception as exc:
                raise TransportDisconnected(f"Reading from the keyboard failed: {exc}") from exc
            if not reply:
                raise TransportTimeout("The keyboard did not answer the lighting request")
            reply_bytes = bytes(reply)
            if not reply_bytes:
                raise TransportTimeout("The keyboard returned an empty HID report")
            # Replies on this endpoint normally omit the report ID; tolerate
            # platforms that keep an initial zero report ID.
            if reply_bytes[0] == command:
                return reply_bytes
            if time.monotonic() >= deadline:
                raise TransportTimeout("Only unrelated HID reports arrived")

    def write_report(self, report: bytes) -> None:
        """Write one unnumbered raw-HID report, padded to the 64-byte endpoint.

        This low-level method is shared with the LCD command language, whose
        packets are 63 bytes rather than VIA-shaped 64-byte requests.
        """
        if self._closed:
            raise TransportDisconnected("The HID handle is closed")
        report_bytes = bytes(report)
        if len(report_bytes) > REPORT_SIZE:
            raise ValueError("A raw-HID report is at most 64 bytes")
        report_bytes = report_bytes.ljust(REPORT_SIZE, b"\x00")
        try:
            self._device.write(b"\x00" + report_bytes)
        except Exception as exc:
            raise TransportDisconnected(f"Writing to the keyboard failed: {exc}") from exc

    def read_report(self, timeout_ms: int = 100) -> bytes:
        """Read one raw report, returning b'' on timeout; strip a zero report ID."""
        if self._closed:
            raise TransportDisconnected("The HID handle is closed")
        if timeout_ms <= 0 and self._nonblocking:
            # With hidapi's nonblocking flag set, timeout zero calls hid_read()
            # and returns EAGAIN-style emptiness immediately.
            wait_ms = 0
        else:
            # Without the flag, zero would wait forever in hid_read(). Keep
            # every other wait finite and at least one millisecond.
            wait_ms = max(1, int(timeout_ms))
        try:
            reply = self._device.read(REPORT_SIZE, wait_ms)
        except Exception as exc:
            raise TransportDisconnected(f"Reading from the keyboard failed: {exc}") from exc
        if not reply:
            return b""
        reply_bytes = bytes(reply)
        if len(reply_bytes) > REPORT_SIZE and reply_bytes[0] == 0:
            reply_bytes = reply_bytes[1:]
        return reply_bytes

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._device.close()
        except Exception:
            pass

    def __enter__(self) -> "HidTransport":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


def _reply_payload(reply: bytes) -> bytes:
    if not reply:
        return b""
    # A report ID of zero is the only nonzero-command ambiguity; real VIA
    # replies start with a command (1, 7, 8, 9 or the 0xFF unhandled marker).
    if reply[0] == 0 and len(reply) > 1:
        return bytes(reply[1:])
    return bytes(reply)


def _build_via_request(command: int, data: bytes = b"") -> bytes:
    payload = bytes((command,)) + bytes(data)
    if len(payload) > VIA_PAYLOAD_SIZE:
        raise ValueError("VIA message is too long")
    return payload.ljust(VIA_PAYLOAD_SIZE, b"\x00")


class ViaDevice:
    """VIA lighting primitives for the RGB Matrix channel (3)."""

    def __init__(self, transport: Any):
        self.transport = transport
        self.protocol_version: int | None = None
        self.perkey_capable = False
        self.vialrgb_version: int | None = None
        self.perkey_colors: perkey.ColorList | None = None

    def _exchange(self, command: int, data: bytes = b"") -> bytes:
        reply = _reply_payload(self.transport.exchange(_build_via_request(command, data)))
        if not reply:
            raise ProtocolError("The keyboard returned an empty VIA payload")
        if reply[0] == 0xFF:
            raise ProtocolError("The keyboard did not recognise this VIA command")
        if reply[0] != command:
            raise ProtocolError(
                f"Unexpected VIA reply 0x{reply[0]:02X} for command 0x{command:02X}"
            )
        return reply

    def handshake(self) -> int:
        reply = self._exchange(VIA_COMMAND_GET_PROTOCOL_VERSION)
        if len(reply) < 3:
            raise ProtocolError("The protocol-version reply was too short")
        version = (reply[1] << 8) | reply[2]
        if not SUPPORTED_PROTOCOL_MIN <= version <= SUPPORTED_PROTOCOL_MAX:
            raise UnsupportedProtocol(version)
        self.protocol_version = version
        # Stock firmware answers the RGB Matrix channel instead.  Only the
        # 0x0009 family can carry the VialRGB extension we build for this
        # keyboard; other versions simply skip the optional probe.
        if 0x0009 <= version <= 0x000C:
            self.probe_perkey()
        return version

    def _get_value(self, value_id: int) -> tuple[int, int]:
        reply = self._exchange(
            VIA_COMMAND_GET_VALUE, bytes((VIA_CHANNEL_RGB_MATRIX, value_id, 0, 0, 0))
        )
        if len(reply) < 4:
            raise ProtocolError("A VIA lighting reply was too short")
        if reply[1] != VIA_CHANNEL_RGB_MATRIX or reply[2] != value_id:
            raise ProtocolError("The VIA lighting reply did not match the request")
        return reply[3], reply[4] if len(reply) > 4 else 0

    def _set_value(self, value_id: int, value_data: bytes) -> None:
        reply = self._exchange(
            VIA_COMMAND_SET_VALUE,
            bytes((VIA_CHANNEL_RGB_MATRIX, value_id)) + value_data,
        )
        if len(reply) < 3 or reply[1] != VIA_CHANNEL_RGB_MATRIX or reply[2] != value_id:
            raise ProtocolError("The VIA lighting command was not acknowledged")

    def get_state(self) -> LightState:
        if self.perkey_capable:
            mode_id, speed, hue, saturation, value = self._vialrgb_get_mode()
            return LightState(
                brightness=value,
                effect=_VIALRGB_TO_PATTERN.get(mode_id, mode_id),
                speed=speed,
                hue=hue,
                saturation=saturation,
            )
        brightness, _ = self._get_value(VIA_LIGHTING_BRIGHTNESS)
        effect, _ = self._get_value(VIA_LIGHTING_EFFECT)
        speed, _ = self._get_value(VIA_LIGHTING_SPEED)
        hue, saturation = self._get_value(VIA_LIGHTING_COLOR)
        return LightState(
            brightness=brightness,
            effect=effect,
            speed=speed,
            hue=hue,
            saturation=saturation,
        )

    def set_brightness(self, value: int) -> None:
        if self.perkey_capable:
            mode_id, speed, hue, saturation, _old = self._vialrgb_get_mode()
            self._vialrgb_write_mode(mode_id, speed, hue, saturation, self._byte(value))
            return
        self._set_value(VIA_LIGHTING_BRIGHTNESS, bytes((self._byte(value),)))

    def set_effect(self, value: int) -> None:
        if value == perkey.PERKEY_EFFECT and not self.perkey_capable:
            raise ProtocolError("Per-key colors need the optional hybrid firmware")
        if self.perkey_capable:
            if value == perkey.PERKEY_EFFECT:
                if self.perkey_colors is None:
                    raise ProtocolError("No saved per-key colors are available")
                self.apply_perkey_colors(self.perkey_colors)
                return
            if not 0 <= value < len(_PATTERN_TO_VIALRGB):
                raise ValueError(
                    f"Per-key effect {value} must be saved through apply_perkey_colors()"
                )
            _old_mode, speed, hue, saturation, brightness = self._vialrgb_get_mode()
            self._vialrgb_write_mode(
                _PATTERN_TO_VIALRGB[value], speed, hue, saturation, brightness
            )
            return
        self._set_value(VIA_LIGHTING_EFFECT, bytes((self._byte(value),)))

    def set_speed(self, value: int) -> None:
        if self.perkey_capable:
            mode_id, _speed, hue, saturation, brightness = self._vialrgb_get_mode()
            self._vialrgb_write_mode(
                mode_id, self._byte(value), hue, saturation, brightness
            )
            return
        self._set_value(VIA_LIGHTING_SPEED, bytes((self._byte(value),)))

    def set_color(self, hue: int, saturation: int) -> None:
        if self.perkey_capable:
            mode_id, speed, _hue, _saturation, brightness = self._vialrgb_get_mode()
            self._vialrgb_write_mode(
                mode_id, speed, self._byte(hue), self._byte(saturation), brightness
            )
            return
        self._set_value(
            VIA_LIGHTING_COLOR, bytes((self._byte(hue), self._byte(saturation)))
        )

    # ---- optional VialRGB per-key lighting ---------------------------------

    def probe_perkey(self) -> bool:
        """Detect *and verify* the hybrid VialRGB extension without failing
        the ordinary stock VIA connection when it is absent.

        Transport timeouts still propagate: a cable fault must not look like
        merely older firmware.  The extra 0x45 read-back command is required;
        a generic VialRGB build without this project's persistence/readback
        extension is not advertised as per-key capable.
        """
        self.perkey_capable = False
        self.vialrgb_version = None
        self.perkey_colors = None
        try:
            info = self._vialrgb_get(VIALRGB_GET_INFO)
            if len(info) < 3:
                return False
            version = info[0] | (info[1] << 8)
            if version != VIALRGB_PROTOCOL_VERSION:
                return False
            count = self._vialrgb_get_number_leds()
            if count != perkey.LED_COUNT:
                return False
            colors = self.vialrgb_read_direct_colors()
            if len(colors) != perkey.LED_COUNT:
                return False
        except ProtocolError:
            return False
        self.vialrgb_version = version
        self.perkey_capable = True
        self.perkey_colors = colors
        return True

    def _vialrgb_get(self, subcommand: int) -> bytes:
        reply = self._exchange(VIA_COMMAND_GET_VALUE, bytes((subcommand,)))
        if len(reply) < 2 or reply[1] != subcommand:
            raise ProtocolError("The VialRGB read reply did not match the request")
        return reply[2:]

    def _vialrgb_set(self, subcommand: int, arguments: bytes) -> None:
        reply = self._exchange(
            VIA_COMMAND_SET_VALUE, bytes((subcommand,)) + bytes(arguments)
        )
        if len(reply) < 2 or reply[1] != subcommand:
            raise ProtocolError("The VialRGB write was not acknowledged")

    def _vialrgb_get_mode(self) -> tuple[int, int, int, int, int]:
        if not self.perkey_capable:
            raise ProtocolError("Per-key firmware was not detected")
        raw = self._vialrgb_get(VIALRGB_GET_MODE)
        if len(raw) < 6:
            raise ProtocolError("The VialRGB mode reply was too short")
        return (
            raw[0] | (raw[1] << 8),
            raw[2],
            raw[3],
            raw[4],
            raw[5],
        )

    def _vialrgb_get_number_leds(self) -> int:
        raw = self._vialrgb_get(VIALRGB_GET_NUMBER_LEDS)
        if len(raw) < 2:
            raise ProtocolError("The VialRGB LED-count reply was too short")
        return raw[0] | (raw[1] << 8)

    def _vialrgb_write_mode(
        self, mode_id: int, speed: int, hue: int, saturation: int, brightness: int
    ) -> None:
        if isinstance(mode_id, bool) or not isinstance(mode_id, int) or not 0 <= mode_id <= 0xFFFF:
            raise ValueError("A VialRGB effect id must be an integer from 0 to 65535")
        self._vialrgb_set(
            VIALRGB_SET_MODE,
            bytes(
                (
                    mode_id & 0xFF,
                    mode_id >> 8,
                    self._byte(speed),
                    self._byte(hue),
                    self._byte(saturation),
                    self._byte(brightness),
                )
            ),
        )

    def vialrgb_read_direct_colors(self) -> perkey.ColorList:
        """Read all 85 HSV triples from the hybrid firmware's Direct buffer."""
        colors: list[perkey.HSVColor] = []
        first = 0
        while first < perkey.LED_COUNT:
            raw = self._vialrgb_get_first(VIALRGB_GET_DIRECT_COLORS, first)
            if len(raw) < 3:
                raise ProtocolError("The VialRGB direct-colour reply was too short")
            got_first = raw[0] | (raw[1] << 8)
            count = raw[2]
            if got_first != first or count <= 0 or first + count > perkey.LED_COUNT:
                raise ProtocolError("The VialRGB direct-colour range was invalid")
            available = (len(raw) - 3) // 3
            if count > available:
                raise ProtocolError("The VialRGB direct-colour reply was truncated")
            for i in range(count):
                offset = 3 + i * 3
                colors.append((raw[offset], raw[offset + 1], raw[offset + 2]))
            first += count
        checked = perkey.validate_colors(colors)
        self.perkey_colors = checked
        return checked

    def _vialrgb_get_first(self, subcommand: int, first: int) -> bytes:
        """Read a chunk, placing the little-endian start index in the args."""
        reply = self._exchange(
            VIA_COMMAND_GET_VALUE,
            bytes((subcommand, first & 0xFF, first >> 8)),
        )
        if len(reply) < 2 or reply[1] != subcommand:
            raise ProtocolError("The VialRGB read reply did not match the request")
        return reply[2:]

    def vialrgb_write_direct_colors(self, colors: Any) -> None:
        """Stream all 85 HSV triples in 9-LED reports (no mode switch yet)."""
        checked = perkey.validate_colors(colors)
        for first in range(0, perkey.LED_COUNT, VIALRGB_DIRECT_CHUNK):
            chunk = checked[first : first + VIALRGB_DIRECT_CHUNK]
            arguments = bytearray(
                (first & 0xFF, first >> 8, len(chunk))
            )
            for hue, saturation, value in chunk:
                arguments.extend((hue, saturation, value))
            self._vialrgb_set(VIALRGB_DIRECT_FASTSET, bytes(arguments))

    def apply_perkey_colors(self, colors: Any) -> None:
        """Write a full per-key painting and switch to VialRGB Direct.

        Reads back the stored HSV buffer; a mismatch raises ProtocolError so
        the caller never reports a save as successful after a failed transfer.
        """
        if not self.perkey_capable:
            raise ProtocolError("Per-key firmware was not detected")
        checked = perkey.validate_colors(colors)
        _mode, speed, hue, saturation, brightness = self._vialrgb_get_mode()
        self.vialrgb_write_direct_colors(checked)
        self._vialrgb_write_mode(
            1, speed, hue, saturation, brightness
        )
        read_back = self.vialrgb_read_direct_colors()
        if read_back != checked:
            raise ProtocolError("The keyboard did not return the colours that were written")

    def save(self) -> None:
        reply = self._exchange(
            VIA_COMMAND_SAVE, bytes((VIA_CHANNEL_RGB_MATRIX, 0, 0, 0))
        )
        if len(reply) < 2 or reply[1] != VIA_CHANNEL_RGB_MATRIX:
            raise ProtocolError("The keyboard did not acknowledge the save request")

    @staticmethod
    def _keymap_address(layer: int, row: int, col: int) -> bytes:
        for name, value, maximum in (("layer", layer, 255), ("row", row, 255), ("column", col, 255)):
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
                raise ValueError(f"Keymap {name} must be an integer from 0 to {maximum}")
        return bytes((layer, row, col))

    def get_layer_count(self) -> int:
        """Return how many dynamic keymap layers the firmware exposes."""
        reply = self._exchange(VIA_COMMAND_GET_LAYER_COUNT)
        if len(reply) < 2 or reply[1] == 0 or reply[1] == 0xFF:
            raise ProtocolError("The keyboard returned no valid keymap layer count")
        return reply[1]

    def get_keycode(self, layer: int, row: int, col: int) -> int:
        """Read one 16-bit QMK keycode from the volatile dynamic keymap."""
        address = self._keymap_address(layer, row, col)
        reply = self._exchange(VIA_COMMAND_GET_KEYCODE, address + b"\x00\x00")
        if len(reply) < 6 or reply[1:4] != address:
            raise ProtocolError("The keymap read reply did not match the requested position")
        return (reply[4] << 8) | reply[5]

    def set_keycode(self, layer: int, row: int, col: int, keycode: int) -> None:
        """Write one 16-bit QMK keycode; callers must read it back to verify."""
        address = self._keymap_address(layer, row, col)
        if isinstance(keycode, bool) or not isinstance(keycode, int) or not 0 <= keycode <= 0xFFFF:
            raise ValueError("A keycode must be an integer from 0 to 0xFFFF")
        reply = self._exchange(
            VIA_COMMAND_SET_KEYCODE,
            address + bytes((keycode >> 8, keycode & 0xFF)),
        )
        if len(reply) < 4 or reply[1:4] != address:
            raise ProtocolError("The keymap write was not acknowledged for the requested position")

    @staticmethod
    def _byte(value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
            raise ValueError(f"Lighting values are bytes; got {value!r}")
        return value

    def close(self) -> None:
        self.transport.close()


def read_receiver_battery(
    receiver_info: dict[str, Any], *, hid_module: Any | None = None, timeout_ms: int = 350
) -> int | None:
    """Query the dongle's cached battery percentage. Never part of lighting.

    The cached value can be stale until the keyboard re-links to the dongle.
    Failures return None so an absent or sleeping keyboard is never an error.
    """
    module = hid_module or _load_hid()
    device = None
    try:
        device = _open_hid_device(module, receiver_info["path"])
        # Discard stale reports (keyboard status and battery notifications).
        # hidapi treats a zero timeout as "wait forever", so use a short
        # positive timeout for a non-blocking drain.
        for _ in range(32):
            pending = device.read(REPORT_SIZE, 1)
            if not pending:
                break
        request = bytearray(REPORT_SIZE)
        request[0] = RECEIVER_USAGE_ID
        request[1] = BATTERY_QUERY
        device.write(bytes(request))
        deadline = time.monotonic() + timeout_ms / 1000.0
        while time.monotonic() < deadline:
            remaining = max(1, int((deadline - time.monotonic()) * 1000))
            reply = bytes(device.read(REPORT_SIZE, remaining))
            if len(reply) > 15 and reply[0] == RECEIVER_USAGE_ID and reply[1] == BATTERY_QUERY:
                percent = reply[14]
                if 1 <= percent <= 100:
                    return int(percent)
        return None
    except Exception:
        return None
    finally:
        if device is not None:
            try:
                device.close()
            except Exception:
                pass


def describe_hid_error(exc: BaseException) -> str:
    return str(exc) or exc.__class__.__name__
