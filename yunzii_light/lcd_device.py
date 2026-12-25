"""Reliable transport for the B75 PRO MAX LCD's 63-byte command frames."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Any

from .lcd_protocol import ALLOWED_OPS, LCD_REPORT_LEN, ForbiddenLcdCommand, LcdStep
from .protocol import ProtocolError, TransportDisconnected, TransportTimeout, ViaError

ACK_OK = 0x55
ACK_BUSY = 0x0F
ACK_TIMEOUT = 1.0
ACK_ATTEMPTS = 6
BUSY_DELAY = 0.25
DRAIN_READS = 64


class _LcdBusy(Exception):
    pass


class LcdCancelled(Exception):
    """The user stopped an LCD job between complete reports."""


class LcdDevice:
    """Send whitelisted screen steps over the wired raw-HID endpoint.

    Every frame is echoed by the keyboard's MCU. An echo means the command was
    accepted by the transport, not that the display module necessarily acted
    on it. Callers therefore use the settling delays in each ``LcdStep``.
    """

    def __init__(
        self,
        transport: Any,
        *,
        ack_timeout: float = ACK_TIMEOUT,
        max_attempts: int = ACK_ATTEMPTS,
        busy_delay: float = BUSY_DELAY,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        cancel_event: Any | None = None,
    ):
        self.transport = transport
        self.ack_timeout = float(ack_timeout)
        self.max_attempts = max(1, int(max_attempts))
        self.busy_delay = float(busy_delay)
        self._sleep = sleep
        self._monotonic = monotonic
        self.cancel_event = cancel_event

    def _check_cancelled(self) -> None:
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise LcdCancelled("The LCD transfer was cancelled")

    def _sleep_or_cancel(self, seconds: float) -> None:
        """Wait between complete reports, waking as soon as Cancel is pressed."""
        self._check_cancelled()
        if self.cancel_event is None:
            self._sleep(seconds)
            return
        if self._sleep is time.sleep:
            # Event.wait is interruptible, unlike time.sleep. A three-second
            # per-flash-block pause should not delay Cancel by three seconds.
            if self.cancel_event.wait(max(0.0, float(seconds))):
                raise LcdCancelled("The LCD transfer was cancelled")
        else:
            # Injected test clocks do not need to wait in real time.
            self._sleep(seconds)
            self._check_cancelled()
        self._check_cancelled()

    @staticmethod
    def _normalise(reply: bytes) -> bytes:
        data = bytes(reply)
        if len(data) > LCD_REPORT_LEN and data[0] == 0:
            return data[1:]
        return data

    def _read(self, timeout_ms: int) -> bytes:
        try:
            return self._normalise(self.transport.read_report(timeout_ms))
        except ViaError:
            raise
        except Exception as exc:
            raise TransportDisconnected(f"Reading from the LCD interface failed: {exc}") from exc

    def _write(self, frame: bytes) -> None:
        try:
            self.transport.write_report(frame)
        except ViaError:
            raise
        except Exception as exc:
            raise TransportDisconnected(f"Writing to the LCD interface failed: {exc}") from exc

    def _drain(self) -> None:
        for _ in range(DRAIN_READS):
            self._check_cancelled()
            # The HidTransport read is truly nonblocking here when hidapi
            # exposes set_nonblocking(); otherwise it remains a finite 1 ms.
            if not self._read(0):
                return

    def _wait_for_echo(self, frame: bytes) -> bytes:
        deadline = self._monotonic() + self.ack_timeout
        while True:
            remaining = deadline - self._monotonic()
            if remaining <= 0:
                raise TransportTimeout("The LCD interface did not answer the screen command")
            response = self._read(min(100, max(1, int(remaining * 1000))))
            if response and response[:3] == frame[:3]:
                if len(response) < 7:
                    raise ProtocolError("The LCD acknowledgement was too short")
                if response[6] == ACK_BUSY:
                    raise _LcdBusy()
                return response

    def _xfer(self, frame: bytes) -> bytes:
        payload = bytes(frame)
        if len(payload) != LCD_REPORT_LEN:
            raise ValueError(f"LCD frames must be exactly {LCD_REPORT_LEN} bytes")
        if payload[0] not in ALLOWED_OPS:
            raise ForbiddenLcdCommand(
                f"LCD opcode 0x{payload[0]:02X} is not allowed on the image channel"
            )
        last_timeout: TransportTimeout | None = None
        for attempt in range(self.max_attempts):
            self._check_cancelled()
            self._drain()
            # Check again after draining: a report is never cut in half.
            self._check_cancelled()
            self._write(payload)
            try:
                response = self._wait_for_echo(payload)
                # The report and its echo are complete. If Cancel arrived while
                # waiting, stop before the next settling delay or report.
                self._check_cancelled()
                return response
            except _LcdBusy:
                self._sleep_or_cancel(self.busy_delay)
                continue
            except TransportTimeout as exc:
                last_timeout = exc
                if attempt + 1 < self.max_attempts:
                    self._sleep_or_cancel(0.03)
        if last_timeout is not None:
            raise last_timeout
        raise TransportTimeout("The LCD interface did not accept the screen command")

    def run(
        self,
        steps: Sequence[LcdStep],
        on_progress: Callable[[int, int, str], None] | None = None,
    ) -> None:
        """Send steps in order with echo checks, retries, and settling delays."""
        total = len(steps)
        for index, step in enumerate(steps, start=1):
            self._check_cancelled()
            self._xfer(step.frame)
            if step.settle:
                self._sleep_or_cancel(step.settle)
            if on_progress is not None:
                on_progress(index, total, step.label)
