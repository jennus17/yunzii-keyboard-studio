"""Background lighting service: scans, reconnects and talks to HID off the UI thread."""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable
from typing import Any

from . import lcd_protocol as lcdp
from . import perkey
from . import shortcuts as shortcut_model
from .constants import LightState
from .lcd_device import LcdCancelled, LcdDevice
from .protocol import (
    DeviceUnavailable,
    HidBackendUnavailable,
    HidTransport,
    ViaDevice,
    ViaError,
    list_receivers,
    list_wired_interfaces,
    read_receiver_battery,
)

log = logging.getLogger(__name__)

LIGHTING_FIELDS = ("brightness", "effect", "speed", "hue", "saturation")


class DemoDevice:
    """In-memory stand-in used by --demo; never touches HID."""

    is_demo = True

    def __init__(
        self,
        state: LightState | None = None,
        *,
        keymap: dict[int, dict[tuple[int, int], int]] | None = None,
        layer_count: int = 4,
    ):
        self.state = state.copy() if state else LightState(
            brightness=215, effect=5, speed=130, hue=12, saturation=235
        )
        self.keymap = keymap if keymap is not None else shortcut_model.stock_shortcuts()
        self.layer_count = layer_count
        self.protocol_version = 0x000C
        self.closed = False
        self.saved_count = 0
        self.perkey_capable = True
        self.perkey_colors: perkey.ColorList = perkey.validate_colors(
            perkey.preset_colors("Aurora")
        )

    def handshake(self) -> int:
        return self.protocol_version

    def get_state(self) -> LightState:
        return self.state.copy()

    @staticmethod
    def _byte(value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
            raise ValueError(value)
        return value

    def set_brightness(self, value: int) -> None:
        self.state.brightness = self._byte(value)

    def set_effect(self, value: int) -> None:
        self.state.effect = self._byte(value)

    def set_speed(self, value: int) -> None:
        self.state.speed = self._byte(value)

    def set_color(self, hue: int, saturation: int) -> None:
        self.state.hue = self._byte(hue)
        self.state.saturation = self._byte(saturation)

    def save(self) -> None:
        self.saved_count += 1

    def vialrgb_read_direct_colors(self) -> perkey.ColorList:
        self.perkey_colors = perkey.validate_colors(self.perkey_colors)
        return self.perkey_colors

    def apply_perkey_colors(self, colors: Any) -> None:
        self.perkey_colors = perkey.validate_colors(colors)
        self.state.effect = perkey.PERKEY_EFFECT

    def get_layer_count(self) -> int:
        return self.layer_count

    def get_keycode(self, layer: int, row: int, col: int) -> int:
        if layer not in self.keymap:
            raise ValueError(f"No dynamic keymap layer {layer}")
        return self.keymap[layer].get((row, col), shortcut_model.TRANSPARENT)

    def set_keycode(self, layer: int, row: int, col: int, keycode: int) -> None:
        if layer not in self.keymap:
            raise ValueError(f"No dynamic keymap layer {layer}")
        if not 0 <= row <= 5 or not 0 <= col <= 14:
            raise ValueError("Invalid keymap position")
        if isinstance(keycode, bool) or not isinstance(keycode, int) or not 0 <= keycode <= 0xFFFF:
            raise ValueError("Invalid keycode")
        self.keymap[layer][(row, col)] = keycode

    def close(self) -> None:
        self.closed = True


class _ConnectProblem(Exception):
    def __init__(self, reason: str, detail: str):
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


class LightService:
    """Own one USB lighting connection on a daemon thread.

    Public methods are safe from Tk's main thread. The UI polls ``events`` for
    snapshots (``status``) and ``saved`` acknowledgements. Requests are tiny
    tuples; values are applied in FIFO order by the HID thread.
    """

    def __init__(
        self,
        *,
        demo: bool = False,
        hid_module: Any | None = None,
        scan_interval: float = 1.0,
        poll_interval: float = 1.25,
        battery_interval: float = 15.0,
        request_timeout_ms: int = 350,
        factory: Callable[..., Any] | None = None,
        demo_state: LightState | None = None,
    ):
        self.demo = demo
        self.events: queue.Queue[dict[str, Any]] = queue.Queue()
        self._requests: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._hid = hid_module
        self._scan_interval = max(0.05, float(scan_interval))
        self._poll_interval = max(0.05, float(poll_interval))
        self._battery_interval = max(0.0, float(battery_interval))
        self._timeout_ms = int(request_timeout_ms)
        self._factory = factory
        self._demo_state = demo_state
        self._status_key: Any = None
        self._lcd_busy = False
        self._lcd_cancel_event: threading.Event | None = None
        self._shortcuts_busy = False
        self._demo_keymap = shortcut_model.stock_shortcuts()
        self._perkey_busy = False

    # ---- public API -----------------------------------------------------

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._emit_status({"mode": "scanning"})
        self._thread = threading.Thread(
            target=self._run_guarded, name="yunzii-light-hid", daemon=True
        )
        self._thread.start()

    def _submit(self, name: str, payload: Any = None) -> None:
        self._requests.put((name, payload))
        self._wake.set()

    def set_field(self, field: str, value: int) -> None:
        if field not in LIGHTING_FIELDS:
            raise KeyError(field)
        self._submit("set", (field, max(0, min(255, int(value)))))

    def save(self) -> None:
        self._submit("save")

    def reconnect_now(self) -> None:
        self._submit("reconnect")

    # ---- LCD jobs (always performed on the HID thread) ---------------------

    @property
    def lcd_busy(self) -> bool:
        return self._lcd_busy

    def _submit_lcd(self, payload: dict[str, Any]) -> None:
        """Queue one exclusive LCD job and remember how to cancel it."""
        cancel = threading.Event()
        payload["cancel_event"] = cancel
        self._lcd_cancel_event = cancel
        self._submit("lcd", payload)

    def lcd_cancel(self) -> bool:
        """Ask the worker to stop at the next safe boundary, without blocking."""
        event = self._lcd_cancel_event
        if event is None:
            return False
        event.set()
        return True

    def lcd_sync_clock(self) -> None:
        self._submit_lcd({"action": "clock"})

    def lcd_set_page(self, page: str) -> None:
        if page not in lcdp.PAGES:
            raise KeyError(page)
        self._submit_lcd({"action": "page", "page": page})

    def lcd_upload_picture(
        self, pixels: bytes, *, title: str = "picture", replace: bool = False
    ) -> None:
        if len(pixels) != lcdp.LCD_FRAME_BYTES:
            raise ValueError(f"A picture needs exactly {lcdp.LCD_FRAME_BYTES} bytes of RGB565")
        self._submit_lcd(
            {
                "action": "upload_picture",
                "pixels": bytes(pixels),
                "title": title,
                "replace": bool(replace),
            },
        )

    def lcd_upload_gif(
        self, frames: Any, fps: int, *, title: str = "GIF"
    ) -> None:
        # Validate cheaply up front; the worker builds the actual packets.
        frozen = tuple(bytes(frame) for frame in frames)
        lcdp.tx_gif(frozen, fps)
        self._submit_lcd(
            {"action": "upload_gif", "frames": frozen, "fps": int(fps), "title": title},
        )

    def lcd_clear_picture(self) -> None:
        self._submit_lcd({"action": "delete_picture"})

    def lcd_clear_gif(self) -> None:
        self._submit_lcd({"action": "delete_gif"})

    # ---- Fn shortcut keymap jobs (also on the HID thread) ------------------

    @property
    def shortcuts_busy(self) -> bool:
        return self._shortcuts_busy

    def shortcuts_read(self) -> None:
        self._submit("shortcuts", {"action": "read"})

    def shortcuts_write(self, changes: Any) -> None:
        normalized = shortcut_model.validate_changes(changes)
        if not normalized:
            raise ValueError("No shortcut changes were supplied")
        self._submit("shortcuts", {"action": "write", "changes": normalized})

    # ---- per-key colours (optional hybrid firmware) ------------------------

    @property
    def perkey_busy(self) -> bool:
        return self._perkey_busy

    def perkey_read(self) -> None:
        self._submit("perkey", {"action": "read"})

    def perkey_apply(self, colors: Any) -> None:
        checked = perkey.validate_colors(colors)
        self._submit("perkey", {"action": "write", "colors": checked})

    def close(self, timeout: float = 2.0) -> None:
        self._stop.set()
        self._submit("stop")
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)

    @property
    def is_alive(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    # ---- event publishing ----------------------------------------------

    def _emit(self, event: dict[str, Any]) -> None:
        self.events.put(event)

    def _emit_status(self, status: dict[str, Any]) -> None:
        # Coalesce identical snapshots so the UI only redraws on real changes.
        key = repr(sorted(status.items()))
        if key == self._status_key:
            return
        self._status_key = key
        self._emit({"type": "status", **status})

    def _emit_connected(self, state: LightState, protocol: int, device: Any = None) -> None:
        capable = bool(getattr(device, "perkey_capable", False))
        status: dict[str, Any] = {
            "mode": "connected",
            "state": state.as_dict(),
            "protocol": f"0x{int(protocol):04X}",
            "demo": self.demo,
            "receiver_present": False,
            "battery": None,
            "perkey_capable": capable,
        }
        colors = getattr(device, "perkey_colors", None) if capable else None
        if colors is not None:
            status["perkey_colors"] = perkey.validate_colors(colors)
        self._emit_status(status)

    # ---- thread loop ----------------------------------------------------

    def _run_guarded(self) -> None:
        try:
            self._loop()
        except Exception as exc:  # keep UI informed if an unexpected bug occurs
            log.exception("Lighting service stopped unexpectedly")
            self._status_key = None
            self._emit_status(
                {
                    "mode": "error",
                    "reason": "internal",
                    "detail": f"{exc.__class__.__name__}: {exc}",
                    "receiver_present": False,
                    "battery": None,
                }
            )

    def _loop(self) -> None:
        device: Any = None
        state: LightState | None = None
        next_scan = time.monotonic()
        next_poll = 0.0
        next_battery = 0.0
        cached_receiver: tuple[bool, int | None] = (False, None)

        try:
            while not self._stop.is_set():
                if device is None:
                    action, payload = self._pop_request()
                    if action == "stop":
                        break
                    if action == "lcd":
                        self._emit_lcd_error(
                            payload,
                            "Connect the keyboard over USB-C before sending anything to its LCD.",
                        )
                        continue
                    if action == "shortcuts":
                        self._emit_shortcuts_error(
                            payload,
                            "Connect the keyboard over USB-C to read or change its shortcuts.",
                        )
                        continue
                    if action == "perkey":
                        self._emit_perkey_error(
                            payload,
                            "Connect the keyboard over USB-C to use per-key colors.",
                        )
                        continue
                    if action == "reconnect":
                        next_scan = 0.0
                        next_battery = 0.0
                        self._status_key = None
                        self._emit_status({"mode": "scanning"})
                    now = time.monotonic()
                    if now < next_scan:
                        self._wait(min(0.1, max(0.0, next_scan - now)))
                        continue

                    next_scan = now + self._scan_interval
                    if self.demo:
                        device = DemoDevice(self._demo_state, keymap=self._demo_keymap)
                        device.handshake()
                        state = device.get_state()
                        self._emit_connected(state, device.protocol_version, device)
                        next_poll = now + self._poll_interval
                        continue

                    try:
                        outcome = self._try_connect()
                    except _ConnectProblem as problem:
                        reason = problem.reason
                        receiver_present, battery = False, None
                        # A cable can be attached while the keyboard is still
                        # actively connected over 2.4G.  In that mode its wired
                        # endpoint exists but never answers.  If the receiver
                        # is online, say that clearly instead of blaming a
                        # broken wired connection.
                        if problem.reason == "handshake_failed":
                            if now >= next_battery:
                                cached_receiver = self._probe_receiver()
                                next_battery = now + self._battery_interval
                            receiver_present, battery = cached_receiver
                            if receiver_present:
                                reason = "wired_inactive"
                        self._emit_status(
                            {
                                "mode": "error",
                                "reason": reason,
                                "detail": problem.detail,
                                "receiver_present": receiver_present,
                                "battery": battery if receiver_present else None,
                            }
                        )
                        self._wait(0.05)
                        continue
                    if outcome is not None:
                        device, state = outcome
                        self._emit_connected(state, device.protocol_version, device)
                        next_poll = now + self._poll_interval
                        continue

                    # No usable wired interface. Probe the optional read-only
                    # receiver battery, then publish one helpful snapshot.
                    if now >= next_battery:
                        cached_receiver = self._probe_receiver()
                        next_battery = now + self._battery_interval
                    receiver_present, battery = cached_receiver
                    self._emit_status(
                        {
                            "mode": "disconnected",
                            "reason": "no_device",
                            "detail": "",
                            "receiver_present": receiver_present,
                            "battery": battery if receiver_present else None,
                        }
                    )
                    self._wait(0.1)
                    continue

                # ---- connected: commands first, then a periodic health poll --
                action, payload = self._pop_request()
                if action == "stop":
                    break
                if action is not None:
                    if action == "reconnect":
                        self._lose_connection(device, "Refreshing lighting state")
                        device = None
                        state = None
                        next_scan = time.monotonic() + 0.05
                        next_battery = 0.0
                        continue
                    if action == "lcd":
                        try:
                            self._run_lcd_job(device, payload)
                        except ViaError as exc:
                            self._emit_lcd_error(payload, self._friendly_lcd_error(exc))
                            self._connection_failed(device, exc)
                            device = None
                            state = None
                            next_scan = time.monotonic() + 0.05
                            next_battery = 0.0
                        except Exception as exc:
                            log.exception("Could not prepare the LCD job")
                            self._emit_lcd_error(payload, f"That file couldn't be sent: {exc}")
                        continue
                    if action == "shortcuts":
                        try:
                            self._run_shortcuts_job(device, payload)
                        except ViaError as exc:
                            self._emit_shortcuts_error(payload, self._friendly_shortcuts_error(exc))
                            self._connection_failed(device, exc)
                            device = None
                            state = None
                            next_scan = time.monotonic() + 0.05
                            next_battery = 0.0
                        except Exception as exc:
                            log.exception("Could not apply the shortcut job")
                            self._emit_shortcuts_error(payload, f"That shortcut change couldn't be applied: {exc}")
                        continue
                    if action == "perkey":
                        try:
                            changed = self._run_perkey_job(device, payload)
                            if changed is not None:
                                state.effect = perkey.PERKEY_EFFECT
                                self._emit_connected(state, device.protocol_version, device)
                        except ViaError as exc:
                            self._emit_perkey_error(payload, self._friendly_perkey_error(exc))
                            self._connection_failed(device, exc)
                            device = None
                            state = None
                            next_scan = time.monotonic() + 0.05
                            next_battery = 0.0
                        except Exception as exc:
                            log.exception("Could not apply the per-key lighting job")
                            self._emit_perkey_error(payload, f"Per-key colors couldn't be updated: {exc}")
                        continue
                    try:
                        if action == "set":
                            field, value = payload
                            self._apply_field(device, state, field, value)
                        elif action == "save":
                            device.save()
                            self._emit({"type": "saved", "demo": self.demo})
                    except ViaError as exc:
                        self._connection_failed(device, exc)
                        device = None
                        state = None
                        next_scan = time.monotonic() + 0.05
                        next_battery = 0.0
                    continue

                now = time.monotonic()
                if now >= next_poll:
                    next_poll = now + self._poll_interval
                    try:
                        # Notices an unplug while idle and reads hardware-side
                        # mode changes made with the keyboard's own shortcuts.
                        device.handshake()
                        latest = device.get_state()
                        if latest.as_dict() != state.as_dict():
                            state = latest
                            self._emit_connected(state, device.protocol_version, device)
                    except ViaError as exc:
                        self._connection_failed(device, exc)
                        device = None
                        state = None
                        next_scan = time.monotonic() + 0.05
                        next_battery = 0.0
                    continue

                self._wait(min(0.25, max(0.0, next_poll - now)))
        finally:
            if device is not None:
                try:
                    device.close()
                except Exception:
                    pass

    def _wait(self, timeout: float) -> None:
        """Wait for a request without missing one that arrived between checks."""
        self._wake.clear()
        if self._requests.empty():
            self._wake.wait(timeout)

    def _pop_request(self) -> tuple[str | None, Any]:
        try:
            return self._requests.get_nowait()
        except queue.Empty:
            return None, None

    def _lose_connection(self, device: Any, detail: str) -> None:
        log.warning("Lighting connection lost: %s", detail)
        try:
            device.close()
        except Exception:
            pass
        self._status_key = None
        self._emit_status(
            {
                "mode": "disconnected",
                "reason": "lost",
                "detail": detail,
                "receiver_present": False,
                "battery": None,
            }
        )

    def _connection_failed(self, device: Any, exc: ViaError) -> None:
        self._lose_connection(device, str(exc) or exc.__class__.__name__)

    # ---- LCD worker helpers ------------------------------------------------

    @staticmethod
    def _lcd_action_title(job: dict[str, Any]) -> str:
        return {
            "clock": "clock sync",
            "page": "screen change",
            "upload_picture": "picture",
            "upload_gif": "animation",
            "delete_picture": "picture removal",
            "delete_gif": "GIF removal",
        }.get(str(job.get("action", "")), "LCD job")

    def _emit_lcd_error(self, job: Any, message: str) -> None:
        details = job if isinstance(job, dict) else {}
        self._emit(
            {
                "type": "lcd_error",
                "action": details.get("action", ""),
                "title": details.get("title", self._lcd_action_title(details)),
                "message": message,
            }
        )

    @staticmethod
    def _friendly_lcd_error(exc: ViaError) -> str:
        detail = str(exc).strip() or exc.__class__.__name__
        return f"The LCD didn't answer ({detail}). Reconnect USB-C and try again."

    @staticmethod
    def _lcd_steps(job: dict[str, Any]) -> list[lcdp.LcdStep]:
        action = job.get("action")
        if action == "clock":
            return lcdp.tx_time()
        if action == "page":
            return lcdp.tx_page(str(job["page"]))
        if action == "upload_picture":
            return lcdp.tx_picture(job["pixels"], replace=bool(job.get("replace", False)))
        if action == "upload_gif":
            return lcdp.tx_gif(list(job["frames"]), int(job["fps"])) + lcdp.tx_page("gif")
        if action == "delete_picture":
            return lcdp.tx_clear_picture()
        if action == "delete_gif":
            return lcdp.tx_clear_gif()
        raise ValueError(f"Unknown LCD action: {action!r}")

    def _run_lcd_job(self, device: Any, job: dict[str, Any]) -> None:
        steps = self._lcd_steps(job)
        if not steps:
            raise RuntimeError("The LCD job had no packets")
        action = str(job.get("action", ""))
        title = str(job.get("title", self._lcd_action_title(job)))
        cancel_event = job.get("cancel_event")
        self._lcd_busy = True
        self._emit(
            {
                "type": "lcd_started",
                "action": action,
                "title": title,
                "total": len(steps),
                "demo": self.demo,
            }
        )
        try:
            if self.demo:
                # Demonstrate the workflow without changing any hardware.
                total = len(steps)
                marks = sorted({1, total, max(1, total // 3), max(1, 2 * total // 3)})
                for done in marks:
                    if done <= total:
                        if cancel_event is not None and cancel_event.is_set():
                            raise LcdCancelled("The LCD transfer was cancelled")
                        self._emit(
                            {
                                "type": "lcd_progress",
                                "action": action,
                                "title": title,
                                "done": done,
                                "total": total,
                            }
                        )
            else:
                transport = getattr(device, "transport", None)
                if transport is None:
                    raise ViaError("This wired connection does not expose the LCD channel")
                sender = LcdDevice(transport, cancel_event=cancel_event)
                last_emit = [0.0]
                total = len(steps)

                def progress(done: int, count: int, _label: str) -> None:
                    now = time.monotonic()
                    if done in (1, count) or now - last_emit[0] >= 0.04:
                        last_emit[0] = now
                        self._emit(
                            {
                                "type": "lcd_progress",
                                "action": action,
                                "title": title,
                                "done": done,
                                "total": count,
                            }
                        )

                sender.run(steps, progress)
            if cancel_event is not None and cancel_event.is_set():
                raise LcdCancelled("The LCD transfer was cancelled")
            self._emit(
                {
                    "type": "lcd_done",
                    "action": action,
                    "title": title,
                    "demo": self.demo,
                }
            )
        except LcdCancelled:
            if action == "upload_gif":
                message = "GIF transfer cancelled. The animation on the keyboard may be incomplete."
            else:
                message = "Transfer cancelled. The keyboard may not have completed the change."
            self._emit(
                {
                    "type": "lcd_cancelled",
                    "action": action,
                    "title": title,
                    "message": message,
                    "demo": self.demo,
                }
            )
        finally:
            self._lcd_busy = False
            if self._lcd_cancel_event is cancel_event:
                self._lcd_cancel_event = None

    # ---- shortcut worker helpers --------------------------------------------

    def _emit_shortcuts_error(self, job: Any, message: str) -> None:
        details = job if isinstance(job, dict) else {}
        self._emit(
            {
                "type": "shortcuts_error",
                "action": details.get("action", ""),
                "message": message,
            }
        )

    @staticmethod
    def _friendly_shortcuts_error(exc: ViaError) -> str:
        detail = str(exc).strip() or exc.__class__.__name__
        return f"The keyboard didn't answer the shortcut request ({detail}). Reconnect USB-C and try again."

    def _run_shortcuts_job(self, device: Any, job: dict[str, Any]) -> None:
        action = str(job.get("action", ""))
        if action not in ("read", "write"):
            raise ValueError(f"Unknown shortcut action: {action!r}")
        self._shortcuts_busy = True
        self._emit({"type": "shortcuts_started", "action": action, "demo": self.demo})
        try:
            if self.demo:
                layer_count = int(device.get_layer_count())
                if layer_count <= shortcut_model.HIGHEST_SAFE_LAYER:
                    raise RuntimeError("Windows/macOS Fn layers were not found")
                if action == "write":
                    for layer, row, col, code in job["changes"]:
                        device.set_keycode(layer, row, col, code)
                snapshot = shortcut_model.stock_shortcuts()
                for layer in shortcut_model.EDITABLE_LAYERS:
                    snapshot[layer] = {
                        coord: int(device.get_keycode(layer, *coord))
                        for coord in shortcut_model.EDITABLE_COORDS
                    }
            elif action == "read":
                snapshot = shortcut_model.read_shortcuts(device)
            else:
                snapshot = shortcut_model.write_shortcuts(device, job["changes"])
            self._emit(
                {
                    "type": "shortcuts_done",
                    "action": action,
                    "layers": shortcut_model.event_snapshot(snapshot),
                    "demo": self.demo,
                }
            )
        finally:
            self._shortcuts_busy = False

    # ---- per-key worker helpers ---------------------------------------------

    def _emit_perkey_error(self, job: Any, message: str) -> None:
        details = job if isinstance(job, dict) else {}
        self._emit(
            {
                "type": "perkey_error",
                "action": details.get("action", ""),
                "message": message,
            }
        )

    @staticmethod
    def _friendly_perkey_error(exc: ViaError) -> str:
        detail = str(exc).strip() or exc.__class__.__name__
        return f"The keyboard didn't answer the per-key request ({detail}). Reconnect USB-C and try again."

    def _run_perkey_job(self, device: Any, job: dict[str, Any]) -> perkey.ColorList | None:
        action = str(job.get("action", ""))
        if action not in ("read", "write"):
            raise ValueError(f"Unknown per-key action: {action!r}")
        if not getattr(device, "perkey_capable", False):
            raise RuntimeError(
                "Per-key colors need the hybrid firmware. See the firmware folder in this project."
            )
        self._perkey_busy = True
        self._emit({"type": "perkey_started", "action": action, "demo": self.demo})
        try:
            if action == "read":
                colors = perkey.validate_colors(device.vialrgb_read_direct_colors())
                self._emit(
                    {
                        "type": "perkey_done",
                        "action": "read",
                        "colors": colors,
                        "demo": self.demo,
                    }
                )
                return None
            checked = perkey.validate_colors(job["colors"])
            device.apply_perkey_colors(checked)
            device.save()
            self._emit(
                {
                    "type": "perkey_done",
                    "action": "write",
                    "colors": checked,
                    "demo": self.demo,
                }
            )
            return checked
        finally:
            self._perkey_busy = False

    def _probe_receiver(self) -> tuple[bool, int | None]:
        try:
            receivers = list_receivers(self._hid)
        except Exception:
            return (False, None)
        if not receivers:
            return (False, None)
        try:
            battery = read_receiver_battery(
                receivers[0], hid_module=self._hid, timeout_ms=self._timeout_ms
            )
        except Exception:
            battery = None
        return (True, battery)

    def _make_device(self, info: dict[str, Any]) -> Any:
        if self._factory is not None:
            return self._factory(info, self._timeout_ms)
        transport = HidTransport(info.get("path"), hid_module=self._hid)
        transport.timeout_ms = self._timeout_ms
        return ViaDevice(transport)

    def _try_connect(self) -> tuple[Any, LightState] | None:
        try:
            interfaces = list_wired_interfaces(self._hid)
        except HidBackendUnavailable as exc:
            raise _ConnectProblem("hid_unavailable", str(exc)) from exc
        except DeviceUnavailable as exc:
            raise _ConnectProblem("enumeration_failed", str(exc)) from exc
        except Exception as exc:
            log.debug("HID enumeration failed", exc_info=True)
            raise _ConnectProblem("enumeration_failed", str(exc)) from exc
        if not interfaces:
            return None

        last_error: BaseException | None = None
        for info in interfaces:
            candidate: Any = None
            try:
                candidate = self._make_device(info)
                candidate.handshake()
                state = candidate.get_state()
                log.info(
                    "Connected to B75 PRO MAX lighting (VIA %s)",
                    f"0x{candidate.protocol_version:04X}",
                )
                return candidate, state
            except Exception as exc:
                last_error = exc
                if candidate is not None:
                    try:
                        candidate.close()
                    except Exception:
                        pass

        detail = str(last_error) if last_error is not None else "No response"
        log.warning("Wired lighting interface found but handshake failed: %s", detail)
        raise _ConnectProblem("handshake_failed", detail)

    @staticmethod
    def _apply_field(device: Any, state: LightState, field: str, value: int) -> None:
        if field == "brightness":
            device.set_brightness(value)
            state.brightness = value
        elif field == "effect":
            device.set_effect(value)
            state.effect = value
        elif field == "speed":
            device.set_speed(value)
            state.speed = value
        elif field == "hue":
            device.set_color(value, state.saturation)
            state.hue = value
        elif field == "saturation":
            device.set_color(state.hue, value)
            state.saturation = value
        else:  # pragma: no cover - guarded by set_field
            raise KeyError(field)
