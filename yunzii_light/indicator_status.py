"""Live inputs for the four status lights on the keyboard illustration.

Caps Lock is a real Windows toggle state. Wireless lights are a best-effort
snapshot from the USB HID devices currently present; the keyboard does not
expose its radio mode or its firmware-only Fn+Win lock through VIA. Those
unknown states stay ``None`` and are drawn differently from an off light.
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any

from .protocol import RECEIVER_PID, RECEIVER_VID, VENDOR_ID, PRODUCT_ID


@dataclass(frozen=True)
class IndicatorState:
    """Whether each physical indicator would be on; ``None`` = not known."""

    caps_lock: bool | None = None
    win_locked: bool | None = None
    link_24g: bool | None = None
    bluetooth: bool | None = None


def read_caps_lock(user32: Any = None) -> bool | None:
    """Return the Windows Caps Lock toggle; None if Windows cannot tell us.

    ``GetAsyncKeyState``'s low-order toggle bit is not persistent: it can read
    as on for one call and then return zero although Caps Lock is still on.
    ``GetKeyState`` keeps reporting the toggled-on state until Caps Lock is
    turned off again, which is what the status light needs while polling.
    """
    if sys.platform != "win32":
        return None
    try:
        api = user32 if user32 is not None else ctypes.windll.user32
        # VK_CAPITAL = 0x14. Its low-order bit is the persistent toggle state.
        return bool(api.GetKeyState(0x14) & 0x0001)
    except Exception:
        return None


class SystemIndicatorProvider:
    """Read Caps Lock live and refresh USB link evidence about once a second.

    A Blender-style slow poll is plenty for a lock light. The enumerator only
    reads device metadata; it never sends anything to the keyboard or dongle.
    """

    def __init__(
        self,
        *,
        link_ttl: float = 0.85,
        hid_enumerate: Any = None,
        caps_reader: Any = None,
        background_links: bool | None = None,
    ):
        self.link_ttl = max(0.1, float(link_ttl))
        self._caps_reader = caps_reader or read_caps_lock
        self._hid_enumerate = hid_enumerate
        # The real HID enumerator can block for hundreds of milliseconds.
        # Keep that work off Tk's thread by default. Injected enumerators stay
        # synchronous unless requested otherwise, which also keeps lightweight
        # tests and custom integrations predictable.
        self._background_links = (
            hid_enumerate is None if background_links is None else bool(background_links)
        )
        self._link_lock = threading.Lock()
        self._link_scanning = False
        self._link_thread: threading.Thread | None = None
        self._next_link_scan = 0.0
        self._link_24g: bool | None = None
        self._bluetooth: bool | None = None

    def read(self) -> IndicatorState:
        now = time.monotonic()
        if now >= self._next_link_scan:
            if self._background_links:
                self._start_background_scan(now)
            else:
                self._scan_links()
                self._next_link_scan = now + self.link_ttl
        try:
            caps = self._caps_reader()
        except Exception:
            caps = None
        return IndicatorState(
            caps_lock=bool(caps) if caps is not None else None,
            # Win Lock is an internal firmware flag (Fn+Win), not a Windows
            # key state. Without a reliable firmware getter, don't fake it.
            win_locked=None,
            link_24g=self._link_24g,
            bluetooth=self._bluetooth,
        )

    def _enumerate_links(self) -> tuple[bool | None, bool | None]:
        try:
            if self._hid_enumerate is not None:
                entries = list(self._hid_enumerate())
            else:
                import hid  # type: ignore[import-not-found]

                entries = list(hid.enumerate())
        except Exception:
            return None, None
        receiver = False
        bluetooth = False
        for entry in entries:
            try:
                vid = int(entry.get("vendor_id") or 0)
                pid = int(entry.get("product_id") or 0)
                name = str(entry.get("product_string") or "").upper()
            except (TypeError, ValueError):
                continue
            if vid == RECEIVER_VID and pid == RECEIVER_PID:
                receiver = True
                continue
            if vid == VENDOR_ID and pid == PRODUCT_ID:
                continue  # the wired USB keyboard endpoint
            # A Bluetooth HID connection normally presents another VID/PID
            # with the keyboard's product name. If Windows exposes it here,
            # light BT; USB-only setups simply find no such interface.
            if "YUNZII" in name and "B75" in name:
                bluetooth = True
        return receiver, bluetooth

    def _scan_links(self) -> None:
        self._link_24g = None
        self._bluetooth = None
        self._link_24g, self._bluetooth = self._enumerate_links()

    def _start_background_scan(self, now: float) -> None:
        with self._link_lock:
            # Never pile scans up if Windows takes longer than one poll period.
            # Keep the last completed snapshot visible while the next one runs.
            if self._link_scanning:
                self._next_link_scan = now + self.link_ttl
                return
            self._link_scanning = True
            self._next_link_scan = now + self.link_ttl
        thread = threading.Thread(
            target=self._background_scan,
            name="yunzii-link-indicators",
            daemon=True,
        )
        self._link_thread = thread
        thread.start()

    def _background_scan(self) -> None:
        try:
            receiver, bluetooth = self._enumerate_links()
            self._link_24g = receiver
            self._bluetooth = bluetooth
        finally:
            with self._link_lock:
                self._link_scanning = False

    def close(self, timeout: float = 1.0) -> None:
        """Let an in-flight HID scan finish before the process unloads hidapi."""
        with self._link_lock:
            thread = self._link_thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)
