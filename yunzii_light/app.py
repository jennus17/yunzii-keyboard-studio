"""The Keyboard Studio desktop window — a custom-drawn Tk interface."""

from __future__ import annotations

import math
import queue
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox
from typing import Any, Callable

from . import APP_NAME, perkey, shortcuts as shortcut_model
from .art import DYN_TAG, blend, draw_keyboard, pattern_markup, rgb_hex, rounded
from .colorutil import hex_to_hsv, palette_hsv, parse_hex, state_hex, state_rgb
from .constants import (
    ANIMATED_EFFECTS,
    PALETTE,
    PATTERN_COUNT,
    PATTERNS,
    LightState,
)
from .service import LightService
from .settings import MemorySettingsStore, SettingsStore
from .indicator_status import IndicatorState, SystemIndicatorProvider

WIDTH = 1180
HEIGHT = 756

BG = "#070B12"
PANEL = "#0C131F"
CARD = "#101825"
CARD_EDGE = "#1D2B3E"
TRACK_EDGE = "#25354B"
TEXT = "#F2F6FC"
TEXT_SOFT = "#A7B6CA"
TEXT_MUTED = "#7F91A9"
TEXT_DIM = "#5F7189"
ACCENT = "#FF9A57"
ACCENT_HOVER = "#FFB078"
MINT = "#6BDDB6"
RED = "#FF7E8C"

FONT_OVERLINE = ("Segoe UI", 8, "bold")
FONT_TITLE = ("Segoe UI Semibold", 21)
FONT_PATTERN = ("Segoe UI Semibold", 26)
FONT_DESC = ("Segoe UI", 10)
FONT_BODY = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 8)
FONT_VALUE = ("Segoe UI Semibold", 9)
FONT_BUTTON = ("Segoe UI Semibold", 10)
FONT_NUM = ("Consolas", 8, "bold")
FONT_ENTRY = ("Consolas", 10, "bold")

# ---- geometry -------------------------------------------------------------
PREVIEW = (24, 82, 1156, 426)
COLOR_CARD = (24, 438, 412, 712)
PATTERN_CARD = (424, 438, 1156, 712)
KEY_LEFT, KEY_TOP, KEY_UNIT = 397, 103, 42

COLOR_X0, COLOR_X1 = 154, 386
HUE_Y, SAT_Y = 535, 588
# Stop the preview sliders short of the keyboard's glow (which starts at KEY_LEFT - 22).
LEFT_X0, LEFT_X1 = 52, 348
BRIGHT_Y, SPEED_Y = 316, 367
PALETTE_Y = 651

# Three compact columns leave room in the same card for the saved per-key mix.
ROW_TOP, ROW_PITCH, ROW_H, ROW_W = 474, 30.5, 25.0, 220
ROW_X = (444, 680, 916)
PATTERN_ROWS = 7
SAVED_MIX_NAME = "Saved per-key mix"
# Representative LEDs for the tiny colour preview in the saved-mix row.
MIX_PREVIEW_KEYS = (0, 35, 44, 58, 69, 80)

SAVE_RECT = (1016, 718, 1156, 750)
DISCARD_RECT = (912, 718, 1004, 750)

HUE_TRACK = [
    rgb_hex(state_rgb(int(round(i / 35 * 255)), 205, 225)) for i in range(36)
]
SPEED_TRACK = [blend("#1B2A3E", ACCENT, i / 35) for i in range(36)]


class LightStudioApp:
    def __init__(
        self,
        root: tk.Tk,
        service: LightService,
        *,
        settings_store: SettingsStore | None = None,
        tray_factory: Callable[[Callable[[str], None]], Any] | None = None,
        volume_provider: Any = None,
        startup_manager: Any = None,
        indicator_provider: Any = None,
    ):
        self.root = root
        self.service = service
        self.demo = service.demo
        self._started = False
        self._closing = False
        self._hidden = False

        self._settings_store = settings_store if settings_store is not None else MemorySettingsStore()
        self.settings = self._settings_store.load()
        self._settings_error = ""
        self._tray_factory = tray_factory
        self._tray: Any = None
        self._tray_ready = False
        self._tray_error = ""
        self._tray_commands: queue.Queue[str] = queue.Queue()
        self.volume_provider = volume_provider
        self._volume_reading: Any = None
        self._volume_after_id: str | None = None
        self._startup_manager = startup_manager
        self._startup_error = ""
        self.indicator_provider = indicator_provider if indicator_provider is not None else SystemIndicatorProvider()
        self._indicator_state = IndicatorState()
        self._indicator_after_id: str | None = None
        self._settings_dialog: Any = None
        self._lcd_dialog: Any = None
        self._shortcuts_dialog: Any = None
        self._perkey_dialog: Any = None
        self._perkey_available = False
        self._perkey_colors: perkey.ColorList | None = None
        self._perkey_busy = False
        self._shortcuts_map: Any = None
        self._shortcuts_busy = False
        self._shortcuts_status: dict[str, Any] = {
            "state": "idle",
            "action": "",
            "message": "",
            "demo": self.demo,
        }
        self._lcd_busy = False
        self._lcd_page: str | None = None
        self._lcd_pending_page: str | None = None
        self._lcd_status: dict[str, Any] = {
            "state": "idle",
            "action": "",
            "title": "",
            "done": 0,
            "total": 0,
            "message": "",
            "page": None,
            "demo": self.demo,
            "cancelling": False,
        }
        if self._startup_manager is not None:
            try:
                self.settings.start_with_windows = bool(self._startup_manager.is_enabled())
            except Exception as exc:
                self._startup_error = str(exc)

        self.mode = "scanning"
        self.reason = ""
        self.detail = ""
        self.protocol: str | None = None
        self.receiver_present = False
        self.battery: int | None = None
        self.state = LightState()
        self._baseline: LightState | None = None
        self.dirty = False
        self.saving = False
        self._save_snapshot: LightState | None = None

        self._pending_fields: dict[str, None] = {}
        self._flush_after_id: str | None = None
        self._poll_after_id: str | None = None
        self._anim_after_id: str | None = None
        self._toast_after_id: str | None = None
        self._toast: dict[str, Any] | None = None
        self._toast_serial = 0
        self._anim_start = time.monotonic()

        self._drag: str | None = None
        self._hover_action: str | None = None
        self._hit_controls: list[tuple[float, float, float, float, str, bool]] = []
        self._hit_preview: list[tuple[float, float, float, float, str, bool]] = []
        self._hit_header: list[tuple[float, float, float, float, str, bool]] = []
        self._hex_error = ""
        self._hex_syncing = False

        self._measure_font = tkfont.Font(family="Segoe UI", size=8, weight="bold")
        self._status_font = tkfont.Font(family="Segoe UI", size=9, weight="bold")

        self.root.title(APP_NAME)
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self._center_window()
        self.canvas = tk.Canvas(
            self.root, width=WIDTH, height=HEIGHT, bg=BG, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="both", expand=True)

        self._hex_var = tk.StringVar(value=state_hex(self.state.hue, self.state.saturation, self.state.brightness))
        self.hex_entry = tk.Entry(
            self.canvas,
            textvariable=self._hex_var,
            font=FONT_ENTRY,
            bg="#0A111B",
            fg="#F1F6FD",
            insertbackground=ACCENT,
            disabledbackground="#0A111B",
            disabledforeground="#67788F",
            relief="flat",
            bd=0,
            highlightthickness=0,
            justify="center",
        )
        self.hex_entry.bind("<FocusIn>", self._on_hex_focus_in)
        self.hex_entry.bind("<FocusOut>", self._on_hex_focus_out)
        self.hex_entry.bind("<Return>", self._on_hex_return)
        self.hex_entry.bind("<Escape>", self._on_hex_escape)

        for sequence in ("<Button-1>",):
            self.canvas.bind(sequence, self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.root.bind("<Control-s>", self._on_save_hotkey)
        self.root.bind("<F5>", self._on_rescan_hotkey)
        self.root.bind("<Unmap>", self._on_root_unmap)
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close)

        self._draw_frame()
        self._redraw_header()
        self._redraw_controls()
        self._redraw_preview()
        self._sync_animation()

    # ---- lifecycle --------------------------------------------------------

    def _center_window(self) -> None:
        self.root.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x = max(0, (sw - WIDTH) // 2)
        y = max(0, (sh - HEIGHT) // 2 - 16)
        self.root.geometry(f"{WIDTH}x{HEIGHT}+{x}+{y}")

    def start(self, *, start_hidden: bool = False) -> None:
        if self._started:
            return
        self._started = True
        self.service.start()
        if self._tray_factory is not None and self._tray is None:
            try:
                tray = self._tray_factory(self._tray_commands.put)
                self._tray = tray
                started = tray.start()
                self._tray_ready = bool(started) if started is not None else bool(getattr(tray, "running", True))
            except Exception as exc:
                self._tray_error = str(exc)
                self._tray = None
                self._tray_ready = False
        if start_hidden and self._tray_ready:
            self.hide_to_tray()
        self._poll_after_id = self.root.after(30, self._poll_events)
        self._indicator_after_id = self.root.after(70, self._poll_indicators)
        if not self._hidden and self.volume_provider is not None:
            self._poll_volume()

    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._close_dialogs()
        for attr in (
            "_poll_after_id", "_anim_after_id", "_flush_after_id", "_toast_after_id",
            "_volume_after_id", "_indicator_after_id",
        ):
            after_id = getattr(self, attr)
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        tray, self._tray = self._tray, None
        self._tray_ready = False
        if tray is not None:
            try:
                tray.stop()
            except Exception:
                pass
        if self.volume_provider is not None:
            try:
                self.volume_provider.close()
            except Exception:
                pass
        close_indicators = getattr(self.indicator_provider, "close", None)
        if callable(close_indicators):
            try:
                close_indicators()
            except Exception:
                pass
        try:
            self.service.close(timeout=1.5)
        finally:
            try:
                self.root.destroy()
            except tk.TclError:
                pass

    def _close_dialogs(self) -> None:
        for attr in ("_settings_dialog", "_lcd_dialog", "_shortcuts_dialog", "_perkey_dialog"):
            dialog = getattr(self, attr)
            if dialog is not None:
                try:
                    dialog.close()
                except Exception:
                    setattr(self, attr, None)

    def hide_to_tray(self) -> bool:
        if self._closing or not self._tray_ready:
            return False
        self._close_dialogs()
        try:
            self.root.withdraw()
        except tk.TclError:
            return False
        self._hidden = True
        if self._volume_after_id is not None:
            try:
                self.root.after_cancel(self._volume_after_id)
            except tk.TclError:
                pass
            self._volume_after_id = None
        self._sync_animation()
        return True

    def show_window(self) -> None:
        if self._closing:
            return
        if self._hidden:
            self._hidden = False
            try:
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
            except tk.TclError:
                pass
            self._redraw_header()
            self._redraw_controls()
            self._redraw_preview()
            self._sync_animation()
            if self._started and self.volume_provider is not None and self._volume_after_id is None:
                self._poll_volume()

    def _on_root_unmap(self, _event: Any = None) -> None:
        if self._closing or self._hidden or not self.settings.minimize_to_tray or not self._tray_ready:
            return
        try:
            self.root.after(0, self._maybe_hide_if_minimized)
        except tk.TclError:
            pass

    def _maybe_hide_if_minimized(self) -> None:
        if self._closing or self._hidden or not self.settings.minimize_to_tray or not self._tray_ready:
            return
        try:
            if str(self.root.state()) == "iconic":
                self.hide_to_tray()
        except tk.TclError:
            pass

    def _on_window_close(self) -> None:
        if not self._closing and self.settings.close_to_tray and self._tray_ready:
            self.hide_to_tray()
            return
        self._request_exit()

    def _request_exit(self) -> None:
        if self._closing:
            return
        if self.lcd_busy:
            messagebox.showinfo(
                APP_NAME,
                "An LCD transfer is still in progress. Wait for it to finish before closing.",
                parent=self.root,
            )
            return
        if self.shortcuts_busy:
            messagebox.showinfo(
                APP_NAME,
                "A shortcut change is still being applied. Wait for it to finish before closing.",
                parent=self.root,
            )
            return
        if self.perkey_busy:
            messagebox.showinfo(
                APP_NAME,
                "A per-key color save is still in progress. Wait for it to finish before closing.",
                parent=self.root,
            )
            return
        if self.saving:
            messagebox.showinfo(APP_NAME, "Still saving your lighting settings. Try again in a moment.", parent=self.root)
            return
        if self._is_connected() and self.dirty and not self.demo:
            if not messagebox.askokcancel(
                "Unsaved lighting changes",
                "Your latest lighting changes haven't been saved to the keyboard yet.\n\n"
                "Close without saving?",
                icon="warning",
                parent=self.root,
            ):
                return
        self.close()

    # ---- helpers -----------------------------------------------------------

    def _is_connected(self) -> bool:
        return self.mode == "connected"

    def _active(self) -> bool:
        return self._is_connected()

    def _color_hex(self) -> str:
        return rgb_hex(state_rgb(self.state.hue, self.state.saturation, self.state.brightness))

    def _hue_rgb_hex(self, saturation: int | None = None, value: int | None = None) -> str:
        sat = self.state.saturation if saturation is None else saturation
        val = 235 if value is None else value
        return rgb_hex(state_rgb(self.state.hue, sat, val))

    def _refresh_dirty(self) -> bool:
        if self._baseline is None:
            self.dirty = False
        else:
            self.dirty = self.state.as_dict() != self._baseline.as_dict()
        return self.dirty

    # ---- event pump --------------------------------------------------------

    def _poll_events(self) -> None:
        self._poll_after_id = None
        if self._closing:
            return
        changed_status = False
        changed_saved = False
        changed_lcd: list[dict[str, Any]] = []
        changed_shortcuts: list[dict[str, Any]] = []
        changed_perkey: list[dict[str, Any]] = []
        try:
            while True:
                event = self.service.events.get_nowait()
                kind = event.get("type")
                if kind == "status":
                    self._handle_status(event)
                    changed_status = True
                elif kind == "saved":
                    self._handle_saved()
                    changed_saved = True
                elif kind in (
                    "lcd_started", "lcd_progress", "lcd_done", "lcd_cancelled", "lcd_error",
                ):
                    self._handle_lcd_event(event)
                    changed_lcd.append(event)
                elif kind in ("shortcuts_started", "shortcuts_done", "shortcuts_error"):
                    self._handle_shortcuts_event(event)
                    changed_shortcuts.append(event)
                elif kind in ("perkey_started", "perkey_done", "perkey_error"):
                    self._handle_perkey_event(event)
                    changed_perkey.append(event)
        except queue.Empty:
            pass
        try:
            while True:
                command = self._tray_commands.get_nowait()
                self._handle_tray_command(str(command))
                if self._closing:
                    return
        except queue.Empty:
            pass
        if changed_status:
            self._sync_hex_entry()
            self._redraw_header()
            self._redraw_preview()
            self._redraw_controls()
            self._sync_animation()
        elif changed_saved:
            self._redraw_controls()
        if changed_status and self._lcd_dialog is not None:
            self._lcd_dialog.on_lcd_event({"type": "status"})
        if changed_status and self._shortcuts_dialog is not None:
            self._shortcuts_dialog.on_shortcuts_event({"type": "status"})
        if changed_perkey:
            self._redraw_header()
            self._redraw_preview()
            self._redraw_controls()
        if changed_status and self._perkey_dialog is not None:
            self._perkey_dialog.on_perkey_event({"type": "status"})
        for lcd_event in changed_lcd:
            if self._lcd_dialog is not None:
                self._lcd_dialog.on_lcd_event(lcd_event)
        for shortcut_event in changed_shortcuts:
            if self._shortcuts_dialog is not None:
                self._shortcuts_dialog.on_shortcuts_event(shortcut_event)
        for perkey_event in changed_perkey:
            if self._perkey_dialog is not None:
                self._perkey_dialog.on_perkey_event(perkey_event)
        if self._closing:
            return
        self._poll_after_id = self.root.after(32, self._poll_events)

    def _handle_tray_command(self, command: str) -> None:
        if command == "show":
            self.show_window()
        elif command == "lcd":
            self.show_window()
            self.open_lcd_dialog()
        elif command == "shortcuts":
            self.show_window()
            self.open_shortcuts_dialog()
        elif command == "perkey":
            self.show_window()
            self.open_perkey_dialog()
        elif command == "settings":
            self.show_window()
            self.open_settings()
        elif command == "quit":
            self.show_window()
            self._request_exit()

    def _poll_volume(self) -> None:
        self._volume_after_id = None
        if self._closing or self._hidden or self.volume_provider is None:
            return
        reading = None
        try:
            reading = self.volume_provider.read()
        except Exception:
            reading = None
        if reading != self._volume_reading:
            self._volume_reading = reading
            self._redraw_preview()
        if self._closing or self._hidden:
            return
        try:
            self._volume_after_id = self.root.after(350, self._poll_volume)
        except tk.TclError:
            self._volume_after_id = None

    def _knob_percent(self) -> float | None:
        if not self.settings.show_volume or self._volume_reading is None:
            return None
        return float(self._volume_reading.percent)

    def _knob_muted(self) -> bool:
        return bool(self.settings.show_volume and self._volume_reading is not None and self._volume_reading.muted)

    def _poll_indicators(self) -> None:
        self._indicator_after_id = None
        if self._closing:
            return
        try:
            reading = self.indicator_provider.read()
            if not isinstance(reading, IndicatorState):
                reading = IndicatorState(**reading)
        except Exception:
            # An unavailable sensor is "unknown", never a fabricated "on".
            reading = IndicatorState()
        if reading != self._indicator_state:
            self._indicator_state = reading
            self._redraw_preview()
        if self._closing:
            return
        try:
            self._indicator_after_id = self.root.after(180, self._poll_indicators)
        except tk.TclError:
            self._indicator_after_id = None

    def _handle_status(self, event: dict[str, Any]) -> None:
        previous = self.mode
        mode = str(event.get("mode", ""))
        self.mode = mode
        self.reason = str(event.get("reason", ""))
        self.detail = str(event.get("detail", ""))
        self.protocol = event.get("protocol", self.protocol)
        self.receiver_present = bool(event.get("receiver_present", False))
        self.battery = event.get("battery")
        if "demo" in event:
            self.demo = bool(event["demo"])
        self._perkey_available = bool(event.get("perkey_capable", False))
        if "perkey_colors" in event:
            try:
                self._perkey_colors = perkey.validate_colors(event["perkey_colors"])
            except (TypeError, ValueError):
                self._perkey_colors = None
        elif not self._perkey_available:
            self._perkey_colors = None

        if mode == "connected":
            incoming = LightState.from_dict(event["state"])
            if previous != "connected":
                self._cancel_pending()
                self.state = incoming
                self._baseline = incoming.copy()
                self.dirty = False
                self.saving = False
                self._save_snapshot = None
                self._clear_toast()
                self._anim_start = time.monotonic()
                self._hex_error = ""
            elif incoming.as_dict() != self.state.as_dict():
                was_dirty = self.dirty
                self.state = incoming
                if not was_dirty:
                    self._baseline = incoming.copy()
                self._refresh_dirty()
        else:
            if previous == "connected":
                self.saving = False
                self._save_snapshot = None
                self._shortcuts_map = None
                self._perkey_busy = False
                if not self.shortcuts_busy:
                    self._shortcuts_status.update(state="idle", action="", message="")
            self._cancel_pending()
            if new_status_is_urgent(mode, self.reason):
                self._clear_toast()

    def _handle_saved(self) -> None:
        if not self._is_connected():
            return
        if self.saving and self._save_snapshot is not None:
            self._baseline = self._save_snapshot.copy()
        else:
            self._baseline = self.state.copy()
        self.saving = False
        self._save_snapshot = None
        self._refresh_dirty()
        if self.demo:
            message = "Demo saved — no hardware was changed."
        else:
            message = "Saved to keyboard. Your look will return after a power cycle."
        self._set_toast(message, "#9BE8C7", 3.6)
        self._redraw_controls()

    # ---- state changes, flushing and save/discard --------------------------

    def _cancel_pending(self) -> None:
        self._pending_fields.clear()
        if self._flush_after_id is not None:
            try:
                self.root.after_cancel(self._flush_after_id)
            except tk.TclError:
                pass
            self._flush_after_id = None

    def _schedule_flush(self, delay_ms: int = 32) -> None:
        if self._flush_after_id is not None or not self._pending_fields:
            return
        self._flush_after_id = self.root.after(delay_ms, self._flush_pending)

    def _flush_pending(self) -> None:
        self._flush_after_id = None
        if not self._pending_fields:
            return
        fields = list(self._pending_fields.keys())
        self._pending_fields.clear()
        if not self._is_connected():
            return
        for field in fields:
            self.service.set_field(field, int(getattr(self.state, field)))

    def _change_state(self, changes: dict[str, int]) -> bool:
        if not self._is_connected():
            return False
        changed = False
        for field, value in changes.items():
            value = max(0, min(255, int(value)))
            if getattr(self.state, field) == value:
                continue
            setattr(self.state, field, value)
            self._pending_fields[field] = None
            changed = True
        if not changed:
            return False
        self._refresh_dirty()
        self._schedule_flush()
        self._sync_hex_entry()
        self._redraw_controls()
        self._redraw_preview()
        self._sync_animation()
        return True

    def _notice(self, text: str, color: str = "#FFC48B", seconds: float = 2.6) -> None:
        self._set_toast(text, color, seconds)
        self._redraw_controls()

    def _set_toast(self, text: str, color: str, seconds: float) -> None:
        self._toast_serial += 1
        serial = self._toast_serial
        if self._toast_after_id is not None:
            try:
                self.root.after_cancel(self._toast_after_id)
            except tk.TclError:
                pass
            self._toast_after_id = None
        self._toast = {"text": text, "color": color, "serial": serial}
        self._toast_after_id = self.root.after(
            int(seconds * 1000), lambda: self._expire_toast(serial)
        )

    def _expire_toast(self, serial: int) -> None:
        self._toast_after_id = None
        if self._closing or self._toast is None or self._toast.get("serial") != serial:
            return
        self._toast = None
        self._redraw_controls()

    def _clear_toast(self) -> None:
        self._toast_serial += 1
        if self._toast_after_id is not None:
            try:
                self.root.after_cancel(self._toast_after_id)
            except tk.TclError:
                pass
            self._toast_after_id = None
        self._toast = None

    # ---- preferences, LCD customization and system integration -----------

    @property
    def tray_ready(self) -> bool:
        return self._tray_ready

    @property
    def startup_available(self) -> bool:
        return self._startup_manager is not None

    @property
    def volume_available(self) -> bool:
        return self.volume_provider is not None

    def setting_row_enabled(self, key: str) -> bool:
        if key in ("close_to_tray", "minimize_to_tray"):
            return self._tray_ready
        if key in ("start_with_windows", "start_minimized"):
            return self._startup_manager is not None
        if key == "show_volume":
            return self.volume_provider is not None
        return False

    def _persist_settings(self) -> bool:
        try:
            self._settings_store.save(self.settings)
            self._settings_error = ""
            return True
        except Exception as exc:
            self._settings_error = f"Settings couldn't be saved: {exc}"
            return False

    def toggle_setting(self, key: str) -> str | None:
        """Toggle one Settings row, returning a human-readable error on failure."""
        if key not in ("close_to_tray", "minimize_to_tray", "start_with_windows", "start_minimized", "show_volume"):
            raise KeyError(key)
        if not self.setting_row_enabled(key):
            return "This option isn't available right now."
        desired = not bool(getattr(self.settings, key))
        if key == "start_with_windows":
            try:
                self._startup_manager.set_enabled(desired, minimized=self.settings.start_minimized)
            except Exception as exc:
                return str(exc) or "Windows startup couldn't be changed."
        elif key == "start_minimized":
            if self.settings.start_with_windows:
                try:
                    self._startup_manager.set_enabled(True, minimized=desired)
                except Exception as exc:
                    return str(exc) or "Windows startup couldn't be changed."
        setattr(self.settings, key, desired)
        self._persist_settings()
        if key == "show_volume":
            self._redraw_preview()
        return None

    def _dialog_closed(self, kind: str, dialog: Any) -> None:
        attr = {
            "settings": "_settings_dialog",
            "lcd": "_lcd_dialog",
            "shortcuts": "_shortcuts_dialog",
            "perkey": "_perkey_dialog",
        }.get(kind, "")
        if not attr:
            return
        if getattr(self, attr) is dialog:
            setattr(self, attr, None)

    def open_settings(self) -> None:
        if self._closing:
            return
        if self._settings_dialog is not None:
            try:
                self._settings_dialog.bring_to_front()
                return
            except Exception:
                self._settings_dialog = None
        from .settings_ui import SettingsDialog

        self._settings_dialog = SettingsDialog(
            self.root, self, on_close=lambda dialog: self._dialog_closed("settings", dialog)
        )

    def open_lcd_dialog(self) -> None:
        if self._closing:
            return
        if self._lcd_dialog is not None:
            try:
                self._lcd_dialog.bring_to_front()
                return
            except Exception:
                self._lcd_dialog = None
        from .lcd_ui import LcdDialog

        self._lcd_dialog = LcdDialog(
            self.root, self, on_close=lambda dialog: self._dialog_closed("lcd", dialog)
        )

    def open_shortcuts_dialog(self) -> None:
        if self._closing:
            return
        if self._shortcuts_dialog is not None:
            try:
                self._shortcuts_dialog.bring_to_front()
                return
            except Exception:
                self._shortcuts_dialog = None
        from .shortcuts_ui import ShortcutsDialog

        self._shortcuts_dialog = ShortcutsDialog(
            self.root,
            self,
            on_close=lambda dialog: self._dialog_closed("shortcuts", dialog),
        )
        if self._is_connected() and not self.shortcuts_busy:
            error = self.shortcuts_refresh()
            if error and self._shortcuts_dialog is not None:
                self._shortcuts_dialog.on_shortcuts_event({"type": "shortcuts_error", "message": error})

    def open_perkey_dialog(self) -> None:
        if self._closing:
            return
        if self._perkey_dialog is not None:
            try:
                self._perkey_dialog.bring_to_front()
                return
            except Exception:
                self._perkey_dialog = None
        from .perkey_ui import PerkeyDialog

        self._perkey_dialog = PerkeyDialog(
            self.root,
            self,
            on_close=lambda dialog: self._dialog_closed("perkey", dialog),
        )
        if (
            self._is_connected()
            and self.perkey_available
            and self._perkey_colors is None
            and not self.perkey_busy
        ):
            error = self.perkey_refresh()
            if error and self._perkey_dialog is not None:
                self._perkey_dialog.on_perkey_event({"type": "perkey_error", "message": error})

    # ---- per-key colors (hybrid firmware) ----------------------------------

    @property
    def perkey_available(self) -> bool:
        return bool(self._is_connected() and self._perkey_available)

    @property
    def perkey_busy(self) -> bool:
        return bool(self._perkey_busy or getattr(self.service, "perkey_busy", False))

    def perkey_snapshot(self) -> perkey.ColorList | None:
        return self._perkey_colors

    def perkey_refresh(self) -> str | None:
        if not self._is_connected():
            return "Connect the keyboard over USB-C to read its per-key colors."
        if not self._perkey_available:
            return "Per-key colors need the hybrid firmware installed on the keyboard."
        if self.perkey_busy:
            return "The keyboard is already busy with a per-key request."
        self._perkey_busy = True
        self.service.perkey_read()
        return None

    def perkey_apply(self, colors: Any) -> str | None:
        if not self._is_connected():
            return "Connect the keyboard over USB-C before saving per-key colors."
        if not self._perkey_available:
            return "Per-key colors need the hybrid firmware installed on the keyboard."
        if self.perkey_busy:
            return "Per-key colors are already being sent. Give it a moment."
        try:
            checked = perkey.validate_colors(colors)
        except ValueError as exc:
            return str(exc)
        self._perkey_busy = True
        self._flush_pending()
        self.service.perkey_apply(checked)
        return None

    def _handle_perkey_event(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "perkey_started":
            self._perkey_busy = True
            return
        if kind == "perkey_done":
            self._perkey_busy = False
            try:
                colors = perkey.validate_colors(event["colors"])
            except (KeyError, TypeError, ValueError):
                return
            self._perkey_colors = colors
            if event.get("action") == "write":
                self.state.effect = perkey.PERKEY_EFFECT
                self._baseline = self.state.copy()
                self.dirty = False
                self.saving = False
                self._save_snapshot = None
                self._hex_error = ""
                self._clear_toast()
            return
        if kind == "perkey_error":
            self._perkey_busy = False

    # ---- Fn shortcuts ------------------------------------------------------

    @property
    def shortcuts_busy(self) -> bool:
        return bool(self._shortcuts_busy or getattr(self.service, "shortcuts_busy", False))

    def shortcuts_snapshot(self) -> Any:
        return self._shortcuts_map

    def shortcuts_job_snapshot(self) -> dict[str, Any]:
        return dict(self._shortcuts_status)

    def _shortcuts_unavailable(self) -> str | None:
        if self._closing:
            return "The studio is closing."
        if not self._is_connected():
            return "Connect the keyboard over USB-C to read or change its shortcuts."
        if self.shortcuts_busy:
            return "A shortcut request is already in progress. Let it finish first."
        return None

    def shortcuts_refresh(self) -> str | None:
        error = self._shortcuts_unavailable()
        if error:
            return error
        self._shortcuts_busy = True
        self._shortcuts_status = {
            "state": "busy",
            "action": "read",
            "message": "Reading shortcuts from the keyboard…",
            "demo": self.demo,
        }
        try:
            self.service.shortcuts_read()
        except Exception as exc:
            message = str(exc).strip() or "Shortcuts couldn't be read."
            self._shortcuts_busy = False
            self._shortcuts_status.update(state="error", action="read", message=message)
            return message
        return None

    def shortcuts_assign(self, changes: Any) -> str | None:
        error = self._shortcuts_unavailable()
        if error:
            return error
        if self._shortcuts_map is None:
            return "Load the shortcuts first, then choose a new action."
        try:
            normalized = shortcut_model.validate_changes(changes)
        except (TypeError, ValueError) as exc:
            return str(exc) or "That shortcut change isn't valid."
        if not normalized:
            return None
        self._shortcuts_busy = True
        self._shortcuts_status = {
            "state": "busy",
            "action": "write",
            "message": "Applying shortcut changes on the keyboard…",
            "demo": self.demo,
        }
        try:
            self.service.shortcuts_write(normalized)
        except Exception as exc:
            message = str(exc).strip() or "Shortcuts couldn't be changed."
            self._shortcuts_busy = False
            self._shortcuts_status.update(state="error", action="write", message=message)
            return message
        return None

    def _handle_shortcuts_event(self, event: dict[str, Any]) -> None:
        kind = str(event.get("type", ""))
        action = str(event.get("action", self._shortcuts_status.get("action", "")))
        if kind == "shortcuts_started":
            self._shortcuts_busy = True
            self._shortcuts_status.update(
                state="busy",
                action=action,
                message=(
                    "Applying shortcut changes on the keyboard…"
                    if action == "write"
                    else "Reading shortcuts from the keyboard…"
                ),
                demo=bool(event.get("demo", self.demo)),
            )
        elif kind == "shortcuts_done":
            self._shortcuts_busy = False
            layers = event.get("layers")
            if layers is not None:
                try:
                    self._shortcuts_map = shortcut_model.normalize_snapshot(layers)
                except (TypeError, ValueError):
                    self._shortcuts_map = None
            self._shortcuts_status.update(
                state="done",
                action=action,
                message=(
                    "Shortcut saved on the keyboard."
                    if action == "write"
                    else "Shortcuts loaded from the keyboard."
                ),
                demo=bool(event.get("demo", self.demo)),
            )
        elif kind == "shortcuts_error":
            self._shortcuts_busy = False
            self._shortcuts_status.update(
                state="error",
                action=action,
                message=str(event.get("message", "The shortcuts request didn't finish.")),
            )

    # ---- LCD customization ------------------------------------------------

    @property
    def lcd_busy(self) -> bool:
        return bool(self._lcd_busy or getattr(self.service, "lcd_busy", False))

    def lcd_job_snapshot(self) -> dict[str, Any]:
        return dict(self._lcd_status)

    def lcd_current_page(self) -> str | None:
        """The last page selected in this session; None means not yet known."""
        return self._lcd_page

    def _begin_lcd_job(
        self, action: str, title: str, starter: Callable[[], None], page: str | None = None
    ) -> str | None:
        if self._closing:
            return "The studio is closing."
        if not self._is_connected():
            return "Connect the keyboard with its USB-C cable to customize its LCD."
        if self.lcd_busy:
            return "An LCD transfer is already in progress. Let it finish first."
        self._lcd_busy = True
        self._lcd_pending_page = page
        self._lcd_status = {
            "state": "busy",
            "action": action,
            "title": title,
            "done": 0,
            "total": 0,
            "message": f"Preparing {title}…",
            "page": self._lcd_page,
            "demo": self.demo,
            "cancelling": False,
        }
        try:
            starter()
        except Exception as exc:
            message = str(exc).strip() or "The LCD job couldn't start."
            self._lcd_busy = False
            self._lcd_status.update(state="error", message=message)
            return message
        return None

    def lcd_sync_clock(self) -> str | None:
        return self._begin_lcd_job("clock", "clock sync", self.service.lcd_sync_clock)

    def lcd_show_page(self, page: str) -> str | None:
        if page not in ("home", "picture", "gif"):
            return f"Unknown LCD page: {page!r}"
        return self._begin_lcd_job("page", "screen change", lambda: self.service.lcd_set_page(page), page)

    def lcd_send_picture(self, prepared: Any) -> str | None:
        if getattr(prepared, "pixels", None) is None or len(prepared.pixels) != 30720:
            return "That picture isn't ready for the LCD."
        title = str(getattr(prepared, "title", "picture"))
        return self._begin_lcd_job(
            "upload_picture",
            title,
            lambda: self.service.lcd_upload_picture(prepared.pixels, title=title, replace=True),
            "picture",
        )

    def lcd_send_animation(self, prepared: Any) -> str | None:
        frames = getattr(prepared, "pixels", None)
        fps = getattr(prepared, "fps", None)
        if not frames or len(frames) > 160 or not isinstance(fps, int) or not 1 <= fps <= 60:
            return "That animation isn't ready for the LCD."
        title = str(getattr(prepared, "title", "GIF"))
        return self._begin_lcd_job(
            "upload_gif",
            title,
            lambda: self.service.lcd_upload_gif(frames, fps, title=title),
            "gif",
        )

    def lcd_clear_picture(self) -> str | None:
        return self._begin_lcd_job("delete_picture", "picture removal", self.service.lcd_clear_picture)

    def lcd_clear_gif(self) -> str | None:
        return self._begin_lcd_job("delete_gif", "GIF removal", self.service.lcd_clear_gif)

    def lcd_cancel_job(self) -> str | None:
        """Request cancellation without waiting for the worker to wake up."""
        if not self.lcd_busy:
            return "There is no LCD transfer to cancel."
        if self._lcd_status.get("cancelling"):
            return None
        try:
            accepted = bool(self.service.lcd_cancel())
        except Exception as exc:
            return str(exc).strip() or "The LCD transfer couldn't be cancelled."
        if not accepted:
            return "There is no LCD transfer to cancel."
        is_gif = self._lcd_status.get("action") == "upload_gif"
        self._lcd_status.update(
            cancelling=True,
            message="Cancelling the GIF transfer…" if is_gif else "Cancelling the LCD transfer…",
        )
        if self._lcd_dialog is not None:
            self._lcd_dialog.on_lcd_event({"type": "lcd_cancelling"})
        return None

    def _handle_lcd_event(self, event: dict[str, Any]) -> None:
        kind = str(event.get("type", ""))
        action = str(event.get("action", self._lcd_status.get("action", "")))
        if kind == "lcd_started":
            self._lcd_busy = True
            self._lcd_status.update(
                state="busy",
                action=action,
                title=str(event.get("title", self._lcd_status.get("title", "LCD job"))),
                done=0,
                total=int(event.get("total", 0)),
                message=f"Sending {event.get('title', 'LCD job')}…",
                demo=bool(event.get("demo", self.demo)),
                cancelling=False,
            )
        elif kind == "lcd_progress":
            done = int(event.get("done", 0))
            total = max(0, int(event.get("total", 0)))
            self._lcd_status.update(
                state="busy", action=action, done=done, total=total,
                message=f"Sending {self._lcd_status.get('title') or event.get('title', 'LCD job')}…",
            )
        elif kind == "lcd_done":
            self._lcd_busy = False
            page = self._lcd_page
            if action == "page":
                page = self._lcd_pending_page
            elif action == "upload_picture":
                page = "picture"
            elif action == "upload_gif":
                page = "gif"
            elif action == "delete_picture":
                page = None
            self._lcd_page = page
            self._lcd_pending_page = None
            title = str(event.get("title", self._lcd_status.get("title", "")))
            messages = {
                "clock": "Clock synced with this computer.",
                "page": {
                    "home": "Home screen selected on the LCD.",
                    "picture": "Picture screen selected on the LCD.",
                    "gif": "GIF screen selected on the LCD.",
                }.get(page, "LCD screen changed."),
                "upload_picture": "Picture sent and selected on the LCD.",
                "upload_gif": "Animation sent and selected on the LCD.",
                "delete_picture": "Stored picture removed from the LCD.",
                "delete_gif": "Stored GIF removed from the LCD.",
            }
            self._lcd_status.update(
                state="done", action=action, title=title,
                done=self._lcd_status.get("total", 0), total=self._lcd_status.get("total", 0),
                message=messages.get(action, "LCD job finished."), page=page,
                demo=bool(event.get("demo", self.demo)),
                cancelling=False,
            )
        elif kind == "lcd_cancelled":
            self._lcd_busy = False
            self._lcd_pending_page = None
            title = str(event.get("title", self._lcd_status.get("title", "")))
            self._lcd_status.update(
                state="cancelled", action=action, title=title,
                message=str(event.get("message", "LCD transfer cancelled.")),
                page=self._lcd_page, demo=bool(event.get("demo", self.demo)),
                cancelling=False,
            )
        elif kind == "lcd_error":
            self._lcd_busy = False
            self._lcd_pending_page = None
            self._lcd_status["cancelling"] = False
            self._lcd_status.update(
                state="error", action=action,
                title=str(event.get("title", self._lcd_status.get("title", ""))),
                message=str(event.get("message", "The LCD didn't answer.")),
                page=self._lcd_page,
            )

    def _on_pattern(self, index: int) -> None:
        if not self._is_connected():
            self._notice("Plug in via USB-C to change the lighting pattern.")
            return
        if index == perkey.PERKEY_EFFECT and not self._custom_mix_available():
            if not self._perkey_available:
                self._notice("Saved per-key colors need the optional hybrid firmware.")
            else:
                self._notice("Reading the saved per-key mix is not ready yet.")
            return
        changes: dict[str, int] = {}
        if index != self.state.effect:
            changes["effect"] = index
        # Picking a visible pattern when the keyboard is dark should reveal it.
        if index not in (0, perkey.PERKEY_EFFECT) and self.state.brightness == 0:
            changes["brightness"] = 192
        self._hex_error = ""
        self._change_state(changes)

    def _on_palette(self, index: int) -> None:
        if not self._is_connected():
            self._notice("Plug in via USB-C to change the color.")
            return
        if self.state.effect == perkey.PERKEY_EFFECT:
            self._notice("Use the Per-key colors window to edit this mix.")
            return
        hue, saturation = palette_hsv(PALETTE[index])
        changes: dict[str, int] = {}
        if self.state.effect == 0:
            changes["effect"] = 1
        if self.state.brightness == 0:
            changes["brightness"] = 192
        changes.update({"hue": hue, "saturation": saturation})
        self._hex_error = ""
        self._change_state(changes)

    def _apply_hex(self, *, from_focus_loss: bool = False) -> bool:
        raw = self._hex_var.get()
        current_hex = state_hex(self.state.hue, self.state.saturation, self.state.brightness)
        if raw.strip().upper() == current_hex.upper():
            self._hex_error = ""
            return True
        if not self._is_connected() or self.state.effect == perkey.PERKEY_EFFECT:
            self._sync_hex_entry(force=True)
            return False
        try:
            rgb = parse_hex(raw)
            hue, saturation, value = hex_to_hsv(raw)
        except ValueError:
            if from_focus_loss:
                self._hex_error = ""
                self._sync_hex_entry(force=True)
                self._redraw_controls()
            else:
                self._hex_error = "Enter a hex color such as #FF8A3D."
                self._redraw_controls()
            return False
        self._hex_error = ""
        changes: dict[str, int] = {}
        if self.state.effect == 0 and rgb != (0, 0, 0):
            changes["effect"] = 1
        changes.update({"hue": hue, "saturation": saturation, "brightness": value})
        self._change_state(changes)
        self._sync_hex_entry(force=True)
        self._redraw_controls()
        return True

    def _sync_hex_entry(self, *, force: bool = False) -> None:
        self._hex_syncing = True
        try:
            focused = self.root.focus_get() is self.hex_entry
            if force or not focused:
                self._hex_var.set(
                    state_hex(self.state.hue, self.state.saturation, self.state.brightness)
                )
            editable = self._is_connected() and self.state.effect != perkey.PERKEY_EFFECT
            self.hex_entry.configure(state="normal" if editable else "disabled")
        except tk.TclError:
            pass
        finally:
            self._hex_syncing = False

    def _on_hex_focus_in(self, _event: Any = None) -> None:
        if not self._is_connected() or self.state.effect == perkey.PERKEY_EFFECT:
            return
        self._hex_error = ""
        try:
            self.hex_entry.selection_range(0, "end")
            self.hex_entry.icursor("end")
        except tk.TclError:
            pass
        self._redraw_controls()

    def _on_hex_focus_out(self, _event: Any = None) -> None:
        if self._hex_syncing:
            return
        self._apply_hex(from_focus_loss=True)
        self._redraw_controls()

    def _on_hex_return(self, _event: Any = None) -> str:
        ok = self._apply_hex()
        if ok:
            self.canvas.focus_set()
        return "break"

    def _on_hex_escape(self, _event: Any = None) -> str:
        self._hex_error = ""
        self._sync_hex_entry(force=True)
        self.canvas.focus_set()
        self._redraw_controls()
        return "break"

    def _on_save(self) -> None:
        if not self._is_connected():
            self._notice("Connect the keyboard over USB-C before saving.")
            return
        if self.saving:
            return
        if not self.dirty:
            return
        self._flush_pending()
        self.saving = True
        self._save_snapshot = self.state.copy()
        self._clear_toast()
        self.service.save()
        self._redraw_controls()

    def _on_save_hotkey(self, _event: Any = None) -> str:
        self._on_save()
        return "break"

    def _on_discard(self) -> None:
        if not self._is_connected() or self._baseline is None or self.saving or not self.dirty:
            return
        self._cancel_pending()
        target = self._baseline.copy()
        self.state = target
        self._hex_error = ""
        # Restore the full snapshot. The service tracks saturation itself for
        # hue writes, so send each field's baseline byte explicitly.
        fields = ("hue", "saturation", "brightness", "effect", "speed")
        for field in fields:
            self.service.set_field(field, int(getattr(target, field)))
        self._refresh_dirty()
        self._sync_hex_entry(force=True)
        self._set_toast("Restored the last saved look.", "#B8C8DC", 2.2)
        self._redraw_controls()
        self._redraw_preview()
        self._sync_animation()

    def _on_rescan(self) -> None:
        if self._closing or self.mode == "scanning":
            return
        self.service.reconnect_now()
        self._set_toast("Looking for the keyboard again…", "#B8C8DC", 2.0)
        self._redraw_controls()

    def _on_rescan_hotkey(self, _event: Any = None) -> str:
        self._on_rescan()
        return "break"

    # ---- pointer and keyboard interaction --------------------------------

    def _find_hit(self, x: float, y: float) -> tuple[str | None, bool]:
        for regions in (self._hit_header, self._hit_preview, self._hit_controls):
            for x1, y1, x2, y2, action, enabled in regions:
                if x1 <= x <= x2 and y1 <= y <= y2:
                    return action, enabled
        return None, False

    def _set_hover(self, action: str | None, enabled: bool) -> None:
        if action == self._hover_action:
            return
        old = self._hover_action
        self._hover_action = action
        try:
            self.canvas.configure(cursor="hand2" if action and enabled else "")
        except tk.TclError:
            pass
        repaint_preview = action == "rescan" or old == "rescan"
        repaint_controls = self._is_control_hover(action) or self._is_control_hover(old)
        header_actions = ("lcd", "shortcuts", "settings", "perkey")
        repaint_header = action in header_actions or old in header_actions
        if repaint_header:
            self._redraw_header()
        if repaint_preview and not self._is_animating():
            self._redraw_preview()
        if repaint_controls:
            self._redraw_controls()

    @staticmethod
    def _is_control_hover(action: str | None) -> bool:
        if not action:
            return False
        return (
            action.startswith("pattern:")
            or action.startswith("palette:")
            or action in ("save", "discard")
        )

    def _on_motion(self, event: Any) -> None:
        if self._drag is not None:
            return
        action, enabled = self._find_hit(event.x, event.y)
        self._set_hover(action, enabled)

    def _on_leave(self, _event: Any = None) -> None:
        if self._drag is None:
            self._set_hover(None, False)

    def _on_press(self, event: Any) -> None:
        if self._drag is not None:
            return
        self.canvas.focus_set()
        action, enabled = self._find_hit(event.x, event.y)
        if action is None:
            return
        if not enabled:
            if self._is_connected() and self.state.effect == perkey.PERKEY_EFFECT and (
                action in ("hue", "saturation", "brightness", "speed") or action.startswith("palette:")
            ):
                self._notice("Use the Per-key colors window to edit this mix.")
            else:
                self._notice("Plug in via USB-C to make changes.")
            return
        if action in ("hue", "saturation", "brightness", "speed"):
            self._drag = action
            self._set_slider_from_x(action, event.x)
        elif action.startswith("pattern:"):
            self._on_pattern(int(action.split(":", 1)[1]))
        elif action.startswith("palette:"):
            self._on_palette(int(action.split(":", 1)[1]))
        elif action == "save":
            self._on_save()
        elif action == "discard":
            self._on_discard()
        elif action == "rescan":
            self._on_rescan()
        elif action == "lcd":
            self.open_lcd_dialog()
        elif action == "shortcuts":
            self.open_shortcuts_dialog()
        elif action == "settings":
            self.open_settings()
        elif action == "perkey":
            self.open_perkey_dialog()

    def _on_drag(self, event: Any) -> None:
        if self._drag is not None:
            self._set_slider_from_x(self._drag, event.x)

    def _on_release(self, event: Any) -> None:
        if self._drag is not None:
            self._drag = None
            self._flush_pending()
            action, enabled = self._find_hit(event.x, event.y)
            self._set_hover(action, enabled)

    def _set_slider_from_x(self, field: str, x: float) -> None:
        if field in ("hue", "saturation"):
            x0, x1 = COLOR_X0, COLOR_X1
        else:
            x0, x1 = LEFT_X0, LEFT_X1
        fraction = max(0.0, min(1.0, (x - x0) / float(x1 - x0)))
        value = int(round(fraction * 255))
        self._hex_error = ""
        self._change_state({field: value})

    def _slider_hit(
        self, x0: float, x1: float, cy: float, action: str, enabled: bool
    ) -> tuple[float, float, float, float, str, bool]:
        return (x0 - 8, cy - 17, x1 + 8, cy + 17, action, enabled)

    # ---- animation --------------------------------------------------------

    def _is_animating(self) -> bool:
        return (
            self._is_connected()
            and self.state.effect in ANIMATED_EFFECTS
            and self.state.brightness > 0
            and not self._closing
            and not self._hidden
        )

    def _sync_animation(self) -> None:
        if self._closing:
            return
        if self._is_animating():
            if self._anim_after_id is None:
                self._anim_after_id = self.root.after(38, self._anim_tick)
        elif self._anim_after_id is not None:
            try:
                self.root.after_cancel(self._anim_after_id)
            except tk.TclError:
                pass
            self._anim_after_id = None

    def _anim_tick(self) -> None:
        self._anim_after_id = None
        if self._closing:
            return
        if self._is_animating():
            self._redraw_preview()
            self._sync_animation()

    # ---- drawing: theme, header, controls ---------------------------------

    def _draw_frame(self) -> None:
        c = self.canvas
        c.create_rectangle(0, 0, WIDTH, HEIGHT, fill=BG, outline="", tags=("frame",))
        # A very quiet ambient wash keeps the large flat surfaces from feeling dead.
        c.create_oval(-260, -310, 500, 250, fill="#080E18", outline="", tags=("frame",))
        c.create_oval(880, 600, 1480, 1100, fill="#080E18", outline="", tags=("frame",))
        px1, py1, px2, py2 = PREVIEW
        rounded(c, px1, py1, px2, py2, 22, fill=PANEL, outline=CARD_EDGE, width=1.4, tag="frame")
        for x1, y1, x2, y2 in (COLOR_CARD, PATTERN_CARD):
            rounded(c, x1, y1 + 3, x2, y2 + 3, 18, fill="#050910", tag="frame")
            rounded(c, x1, y1, x2, y2, 18, fill=CARD, outline=CARD_EDGE, width=1.2, tag="frame")

    def _redraw_header(self) -> None:
        c = self.canvas
        c.delete("header")
        tag = ("header",)
        # Brand mark: a warm rounded tile with a dark, confident Y.
        rounded(c, 27, 17, 69, 59, 13, fill=ACCENT, tag=tag)
        rounded(c, 32, 21, 64, 48, 11, fill="#FFB37F", tag=tag)
        c.create_text(48, 39, text="Y", fill="#1B130C", font=("Segoe UI", 24, "bold"), tags=tag)
        c.create_text(82, 28, text="YUNZII", anchor="w", fill="#FFB37F", font=FONT_OVERLINE, tags=tag)
        c.create_text(81, 49, text="Keyboard Studio", anchor="w", fill=TEXT, font=FONT_TITLE, tags=tag)

        title_width = tkfont.Font(font=FONT_TITLE).measure("Keyboard Studio")
        bx = 81 + title_width + 16
        rounded(c, bx, 37, bx + 106, 62, 8, fill="#172334", outline="#2B3D56", width=1, tag=tag)
        c.create_text(bx + 53, 49.5, text="B75 PRO MAX", fill="#B7C8DD", font=FONT_OVERLINE, tags=tag)

        self._hit_header = []
        button_x = bx + 106 + 14
        for label, action in (
            ("Per-key colors", "perkey"),
            ("Customize LCD", "lcd"),
            ("Fn shortcuts", "shortcuts"),
            ("Settings", "settings"),
        ):
            button_w = self._status_font.measure(label) + 16
            hovered = self._hover_action == action
            rounded(c, button_x, 35, button_x + button_w, 59, 8,
                    fill="#17273B" if hovered else "#101A29",
                    outline="#3B5373" if hovered else "#263950", width=1.1, tag=tag)
            c.create_text(button_x + button_w / 2, 47, text=label,
                          fill="#F3F7FD" if hovered else "#C4D3E6", font=self._status_font, tags=tag)
            self._hit_header.append((button_x, 35, button_x + button_w, 59, action, True))
            button_x += button_w + 6

        label, fg, dot, pill_bg, pill_edge = self._status_appearance()
        text_width = self._status_font.measure(label)
        pill_w = 14 + 7 + 8 + text_width + 16
        x2 = 1154
        x1 = int(x2 - pill_w)
        rounded(c, x1, 26, x2, 54, 14, fill=pill_bg, outline=pill_edge, width=1, tag=tag)
        c.create_oval(x1 + 14, 36.5, x1 + 21, 43.5, fill=dot, outline="", tags=tag)
        c.create_text(x1 + 29, 40, text=label, anchor="w", fill=fg, font=self._status_font, tags=tag)

    def _status_appearance(self) -> tuple[str, str, str, str, str]:
        if self.mode == "connected":
            if self.demo:
                return ("DEMO MODE  ·  simulated keyboard", "#F6C492", ACCENT, "#2A2017", "#594123")
            via = f"VIA {self.protocol}" if self.protocol else "VIA"
            return (f"CONNECTED  ·  WIRED USB  ·  {via}", "#9BE7C7", "#4ED7AA", "#10271F", "#235341")
        if self.mode == "scanning":
            return ("LOOKING FOR KEYBOARD…", "#B8C6D9", "#8CA0B8", "#152131", "#2D4058")
        if self.mode == "error":
            if self.reason == "hid_unavailable":
                return ("HID DRIVER MISSING", "#FFB8C0", RED, "#2B171C", "#61333B")
            if self.reason == "wired_inactive":
                label = "WIRED MODE NEEDED"
                if self.battery is not None:
                    label += f"  ·  BATTERY {self.battery}%"
                return (label, "#FFD0A0", ACCENT, "#2B2118", "#634B32")
            return ("LIGHTING INTERFACE ERROR", "#FFB8C0", RED, "#2B171C", "#61333B")
        # disconnected
        if self.receiver_present:
            if self.battery is not None:
                return (f"2.4G RECEIVER  ·  BATTERY {self.battery}%", "#EBC08A", "#F1A558", "#211C16", "#51412D")
            return ("2.4G RECEIVER  ·  READ-ONLY", "#EBC08A", "#F1A558", "#211C16", "#51412D")
        return ("USB-C NEEDED", "#B9C7DA", "#8195AE", "#152131", "#2D4058")

    def _redraw_controls(self) -> None:
        if self._closing:
            return
        c = self.canvas
        c.delete("controls")
        tag = ("controls",)
        self._hit_controls = []
        active = self._is_connected()
        color_active = active and self.state.effect != perkey.PERKEY_EFFECT
        self._draw_color_card(tag, color_active)
        self._draw_pattern_card(tag, active)
        self._draw_footer(tag, active)
        self._sync_hex_entry()
        self._place_hex_entry()

    def _draw_color_card(self, tag: tuple[str, ...], active: bool) -> None:
        c = self.canvas
        x1c, y1c, x2c, y2c = COLOR_CARD
        # Card header and the editable hex well.
        c.create_text(46, 458, text="COLOR", anchor="w", fill="#9BADC5", font=FONT_OVERLINE, tags=tag)
        c.create_text(285, 459, text="HEX", anchor="e", fill=TEXT_MUTED, font=FONT_OVERLINE, tags=tag)
        edge = RED if self._hex_error else ("#3B506B" if self.root.focus_get() is self.hex_entry else "#273A52")
        rounded(c, 299, 447, 390, 473, 8, fill="#0A111B", outline=edge, width=1.2, tag=tag)

        # Hue wheel halo around the live colour chip.
        cx, cy = 84, 551
        for i in range(36):
            colour = rgb_hex(state_rgb((i * 7) % 256, 205, 225 if active else 105))
            c.create_arc(cx - 43, cy - 43, cx + 43, cy + 43, start=-90 + i * 10,
                         extent=10.5, style="arc", outline=colour, width=3.2, tags=tag)
        c.create_oval(cx - 38, cy - 38, cx + 38, cy + 38, fill=CARD, outline="", tags=tag)
        swatch = self._color_hex()
        c.create_oval(cx - 34, cy - 34, cx + 34, cy + 34, fill="#050910", outline="", tags=tag)
        c.create_oval(cx - 32, cy - 34, cx + 34, cy + 32, fill=blend(swatch, "#050910", 0.40), outline="", tags=tag)
        c.create_oval(cx - 32, cy - 32, cx + 32, cy + 32, fill=swatch, outline=blend(swatch, "#FFFFFF", 0.34), width=1.5, tags=tag)
        c.create_oval(cx - 22, cy - 24, cx - 7, cy - 12, fill=blend(swatch, "#FFFFFF", 0.25), outline="", tags=tag)
        # Saturation / hue labels, values and tracks.
        self._draw_slider_labels(tag, COLOR_X0, COLOR_X1, HUE_Y - 25, "HUE",
                                 f"{int(round(self.state.hue * 360 / 256))}°", active)
        grad_hue = [blend(c, CARD, 0.60) if not active else c for c in HUE_TRACK]
        self._draw_slider_track(COLOR_X0, COLOR_X1, HUE_Y, self.state.hue, grad_hue, active, CARD, tag)
        self._draw_slider_labels(tag, COLOR_X0, COLOR_X1, SAT_Y - 24, "SATURATION",
                                 f"{int(round(self.state.saturation * 100 / 255))}%", active)
        grad_sat = [
            rgb_hex(state_rgb(self.state.hue, int(round(i / 35 * 255)), 235))
            for i in range(36)
        ]
        if not active:
            grad_sat = [blend(c, CARD, 0.60) for c in grad_sat]
        self._draw_slider_track(COLOR_X0, COLOR_X1, SAT_Y, self.state.saturation, grad_sat, active, CARD, tag)
        self._hit_controls.append(self._slider_hit(COLOR_X0, COLOR_X1, HUE_Y, "hue", active))
        self._hit_controls.append(self._slider_hit(COLOR_X0, COLOR_X1, SAT_Y, "saturation", active))

        # Curated quick colours.
        c.create_text(46, 620, text="PALETTE", anchor="w", fill="#9BADC5" if active else TEXT_DIM, font=FONT_OVERLINE, tags=tag)
        c.create_text(x2c - 26, 620, text="keeps brightness", anchor="e", fill=TEXT_DIM, font=FONT_SMALL, tags=tag)
        for i, color in enumerate(PALETTE):
            px = 64 + i * 33.4
            py = PALETTE_Y
            hovered = self._hover_action == f"palette:{i}" and active
            selected = self._palette_is_selected(i) and active
            if selected:
                c.create_oval(px - 16, py - 16, px + 16, py + 16, fill="", outline=ACCENT, width=1.8, tags=tag)
            elif hovered:
                c.create_oval(px - 15, py - 15, px + 15, py + 15, fill="", outline="#D7E4F5", width=1.3, tags=tag)
            fill = rgb_hex(color.rgb)
            if not active:
                fill = blend(fill, CARD, 0.52)
            c.create_oval(px - 11.5, py - 11.5, px + 11.5, py + 11.5, fill=fill,
                          outline=blend(fill, "#FFFFFF", 0.28), width=1, tags=tag)
            if selected:
                c.create_oval(px - 3.2, py - 3.2, px + 3.2, py + 3.2, fill="#FFFFFF", outline="", tags=tag)
            self._hit_controls.append((px - 15, py - 15, px + 15, py + 15, f"palette:{i}", active))
        if self._is_connected() and self.state.effect == perkey.PERKEY_EFFECT:
            note = "Per-key colors are edited in their own window."
            note_color = TEXT_DIM
        else:
            note = self._hex_error or "Hex also sets brightness."
            note_color = RED if self._hex_error else TEXT_DIM
        c.create_text(46, 688, text=note, anchor="w", fill=note_color, font=FONT_SMALL, tags=tag)

    def _palette_is_selected(self, index: int) -> bool:
        hue, saturation = palette_hsv(PALETTE[index])
        return abs(hue - self.state.hue) <= 3 and abs(saturation - self.state.saturation) <= 5

    def _draw_pattern_card(self, tag: tuple[str, ...], active: bool) -> None:
        c = self.canvas
        c.create_text(444, 458, text="PATTERN LIBRARY", anchor="w", fill="#9BADC5", font=FONT_OVERLINE, tags=tag)
        custom_visible = self._perkey_available or self.state.effect == perkey.PERKEY_EFFECT
        total = PATTERN_COUNT + int(custom_visible)
        if self.state.effect == perkey.PERKEY_EFFECT:
            count_label = "PER-KEY  ·  SAVED MIX"
        else:
            count_label = f"{self.state.effect:02d}  /  {total:02d}"
        c.create_text(1136, 458, text=count_label, anchor="e",
                      fill=ACCENT if active else TEXT_DIM, font=FONT_OVERLINE, tags=tag)
        accent_hex = self._hue_rgb_hex(value=235)
        selected_fill = blend("#152235", accent_hex, 0.25)
        selected_edge = blend("#1A2A40", accent_hex, 0.62)
        selected_text = blend(accent_hex, "#FFFFFF", 0.68)
        entries = list(range(PATTERN_COUNT))
        if custom_visible:
            entries.append(perkey.PERKEY_EFFECT)
        for i in entries:
            row = i % PATTERN_ROWS
            col = i // PATTERN_ROWS
            x0 = ROW_X[col]
            y0 = ROW_TOP + row * ROW_PITCH
            selected = i == self.state.effect
            is_custom = i == perkey.PERKEY_EFFECT
            selectable = active and (not is_custom or self._custom_mix_available())
            hovered = self._hover_action == f"pattern:{i}" and selectable
            fill = CARD
            outline = ""
            width = 1.0
            text_color = "#BFCCDE" if active else "#62738B"
            num_color = "#6F829A" if active else "#485970"
            if selected:
                if selectable:
                    fill, outline, text_color, num_color = selected_fill, selected_edge, selected_text, "#FFC090"
                else:
                    fill, outline, text_color, num_color = "#17212E", "#2C3B4F", "#91A2B8", "#74869E"
                width = 1.2
            elif hovered:
                fill, outline = "#172538", "#2D4058"
                text_color = "#E8EFF8"
            rounded(c, x0, y0, x0 + ROW_W, y0 + ROW_H, 7, fill=fill, outline=outline, width=width, tag=tag)
            c.create_text(x0 + 11, y0 + ROW_H / 2 + 0.2, text=f"{i:02d}", anchor="w",
                          fill=num_color, font=FONT_NUM, tags=tag)
            weight = "bold" if selected else "normal"
            name = SAVED_MIX_NAME if is_custom else PATTERNS[i].name
            c.create_text(x0 + 31, y0 + ROW_H / 2 + 0.5, text=name, anchor="w",
                          fill=text_color, font=("Segoe UI", 10, weight), tags=tag)
            if is_custom:
                self._draw_mix_preview(x0 + ROW_W - 14, y0 + ROW_H / 2, tag, active,
                                       selected and selectable)
            elif PATTERNS[i].animated:
                dot = "#FFB784" if selected and active else ("#66788F" if not active else "#7E91A9")
                c.create_oval(x0 + ROW_W - 15, y0 + ROW_H / 2 - 2.4,
                              x0 + ROW_W - 10.2, y0 + ROW_H / 2 + 2.4, fill=dot, outline="", tags=tag)
            self._hit_controls.append((x0, y0, x0 + ROW_W, y0 + ROW_H, f"pattern:{i}", selectable))

    def _custom_mix_available(self) -> bool:
        return bool(self._is_connected() and self._perkey_available and self._perkey_colors is not None)

    def _draw_mix_preview(
        self, cx: float, cy: float, tag: tuple[str, ...], active: bool, selected: bool
    ) -> None:
        """A few saved swatches make the custom entry recognisable at a glance."""
        if not self._perkey_colors:
            return
        for position, key_index in enumerate(MIX_PREVIEW_KEYS):
            led = perkey.KEY_LED_INDICES[key_index][0]
            hue, saturation, value = self._perkey_colors[led]
            colour = state_hex(hue, saturation, value)
            if not active:
                colour = blend(colour, CARD, 0.55)
            px = cx - (len(MIX_PREVIEW_KEYS) - 1 - position) * 9
            outline = "#FFC090" if selected else "#0A111B"
            self.canvas.create_oval(px - 3.2, cy - 3.2, px + 3.2, cy + 3.2,
                                    fill=colour, outline=outline, width=0.8, tags=tag)

    def _draw_footer(self, tag: tuple[str, ...], active: bool) -> None:
        c = self.canvas
        message, message_color = self._footer_message(active)
        c.create_text(44, 734, text=message, anchor="w", fill=message_color, font=("Segoe UI", 9), tags=tag)

        save_enabled = active and self.dirty and not self.saving
        discard_enabled = active and self.dirty and not self.saving
        # Secondary action: Discard.
        x1, y1, x2, y2 = DISCARD_RECT
        hovered = self._hover_action == "discard" and discard_enabled
        d_fill = "#1B2B3E" if hovered else "#121B29"
        d_edge = "#3C516D" if discard_enabled else "#1F2D40"
        d_text = "#DDE8F5" if discard_enabled else "#54657C"
        rounded(c, x1, y1, x2, y2, 9, fill=d_fill, outline=d_edge, width=1.1, tag=tag)
        c.create_text((x1 + x2) / 2, (y1 + y2) / 2 - 0.3, text="Discard", fill=d_text, font=FONT_BUTTON, tags=tag)
        self._hit_controls.append((x1, y1, x2, y2, "discard", discard_enabled))
        # Primary action: Save.
        x1, y1, x2, y2 = SAVE_RECT
        hovered = self._hover_action == "save" and save_enabled
        if save_enabled:
            s_fill = ACCENT_HOVER if hovered else ACCENT
            s_text = "#20140A"
            s_edge = ""
        elif self.saving:
            s_fill, s_text, s_edge = "#5B4636", "#FFE1C4", "#A36D46"
        else:
            s_fill, s_text, s_edge = "#2A241E", "#8B7968", "#3A3128"
        rounded(c, x1, y1, x2, y2, 9, fill=s_fill, outline=s_edge, width=1.0, tag=tag)
        label = "Saving…" if self.saving else "Save to keyboard"
        c.create_text((x1 + x2) / 2, (y1 + y2) / 2 - 0.3, text=label, fill=s_text, font=FONT_BUTTON, tags=tag)
        self._hit_controls.append((x1, y1, x2, y2, "save", save_enabled))

    def _footer_message(self, active: bool) -> tuple[str, str]:
        if self._toast is not None:
            return str(self._toast["text"]), str(self._toast["color"])
        if self.mode == "scanning":
            return "Looking for your B75 PRO MAX over USB-C…", TEXT_MUTED
        if self.mode == "error":
            if self.reason == "wired_inactive":
                return "Cable detected, but the keyboard is still in 2.4G mode. Switch it to wired USB mode to customize.", "#FFC48B"
            return "Lighting control needs a moment of attention — see the preview for details.", "#FFAFB7"
        if self.mode == "disconnected":
            if self.reason == "lost":
                return "Connection lost — reconnecting automatically…", "#FFC28C"
            if self.receiver_present:
                return "2.4G receiver online. Connect USB-C and switch the keyboard to wired mode to customize.", TEXT_MUTED
            return "Connect USB-C and switch the keyboard to wired mode to customize. This window reconnects automatically.", TEXT_MUTED
        if active:
            if self.demo:
                return "Simulation only — your keyboard is not being changed.", "#E7B98F"
            if self.saving:
                return "Saving your lighting settings to the keyboard…", "#E7C6A9"
            if self.dirty:
                return "Live changes stay until a power cycle unless you save.", "#D5BDA8"
            return "Connected. Pick a pattern or color to make it yours.", TEXT_MUTED
        return "", TEXT_MUTED

    def _place_hex_entry(self) -> None:
        try:
            self.hex_entry.place(x=307, y=451, width=76, height=18)
            self.hex_entry.lift()
        except tk.TclError:
            pass

    def _draw_slider_labels(
        self,
        tag: tuple[str, ...],
        x0: float,
        x1: float,
        label_y: float,
        label: str,
        value: str,
        enabled: bool,
    ) -> None:
        self.canvas.create_text(x0, label_y, text=label, anchor="w",
                                fill="#93A7BF" if enabled else "#5F7189", font=FONT_OVERLINE, tags=tag)
        self.canvas.create_text(x1, label_y, text=value, anchor="e",
                                fill="#E9F0F9" if enabled else "#6D7D92", font=FONT_VALUE, tags=tag)

    def _draw_slider_track(
        self,
        x0: float,
        x1: float,
        cy: float,
        value: int,
        gradient: list[str],
        enabled: bool,
        background: str,
        tag: tuple[str, ...],
        *,
        thumb: str | None = None,
    ) -> None:
        c = self.canvas
        # Rounded trough with inset colour gradient and a floating thumb.
        rounded(c, x0 - 0.5, cy - 4.5, x1 + 0.5, cy + 4.5, 4.5, fill="#090F19", outline=TRACK_EDGE, width=1, tag=tag)
        inner0, inner1 = x0 + 3, x1 - 3
        n = len(gradient)
        seg = (inner1 - inner0) / n
        for i, colour in enumerate(gradient):
            if not enabled:
                colour = blend(colour, background, 0.50)
            left = inner0 + i * seg
            c.create_rectangle(left, cy - 2.2, left + seg + 0.8, cy + 2.2, fill=colour, outline="", tags=tag)
        cx = x0 + (max(0, min(255, value)) / 255.0) * (x1 - x0)
        if thumb is None:
            thumb = "#F4F8FD" if enabled else "#6B7D95"
        c.create_oval(cx - 7.2, cy - 7.2, cx + 7.2, cy + 7.2, fill="#050910", outline="", tags=tag)
        c.create_oval(cx - 6.5, cy - 6.5, cx + 6.5, cy + 6.5, fill=thumb,
                      outline="#1A2637" if enabled else "#273448", width=1.5, tags=tag)
        c.create_oval(cx - 2.1, cy - 2.1, cx + 2.1, cy + 2.1, fill="#172235" if enabled else "#33445B",
                      outline="", tags=tag)

    # ---- drawing: preview --------------------------------------------------

    def _redraw_preview(self) -> None:
        if self._closing:
            return
        c = self.canvas
        c.delete(DYN_TAG)
        self._hit_preview = []
        lit = self._is_connected()
        pattern_idx = self.state.effect if 0 <= self.state.effect < PATTERN_COUNT else None
        name, description = pattern_markup(self.state.effect)
        # Little accent tick and editorial caption on the left.
        c.create_rectangle(43, 96, 46, 107, fill=ACCENT, outline="", tags=(DYN_TAG,))
        c.create_text(53, 101.5, text="LIVE PREVIEW", anchor="w", fill="#91A6BF", font=FONT_OVERLINE, tags=(DYN_TAG,))
        if self.state.effect == perkey.PERKEY_EFFECT:
            index_label = "PER-KEY COLORS  ·  85 LEDS"
        elif pattern_idx is not None:
            index_label = f"PATTERN {pattern_idx:02d}  /  {PATTERN_COUNT:02d}"
        else:
            index_label = f"EFFECT {self.state.effect:02d}"
        c.create_text(52, 131, text=index_label, anchor="w", fill=ACCENT if lit else "#7B8DA4", font=FONT_OVERLINE, tags=(DYN_TAG,))
        c.create_text(51, 143, text=name, anchor="nw", fill=TEXT if lit else "#A8B7CA", font=FONT_PATTERN, tags=(DYN_TAG,))
        c.create_text(52, 190, text=description, anchor="nw", width=325, fill="#A9B9CE" if lit else "#7C8FA7", font=FONT_DESC, tags=(DYN_TAG,))
        # Brightness and speed live beside the illustration so they are always at hand.
        custom = self.state.effect == perkey.PERKEY_EFFECT
        bright_on = lit and not custom
        speed_on = lit and (self.state.effect in ANIMATED_EFFECTS) and not custom
        self._draw_slider_labels((DYN_TAG,), LEFT_X0, LEFT_X1, BRIGHT_Y - 25, "BRIGHTNESS",
                                 f"{int(round(self.state.brightness * 100 / 255))}%", bright_on)
        grad_bright = [rgb_hex(state_rgb(self.state.hue, self.state.saturation, int(round(i / 35 * 255)))) for i in range(36)]
        self._draw_slider_track(LEFT_X0, LEFT_X1, BRIGHT_Y, self.state.brightness, grad_bright, bright_on,
                                PANEL, (DYN_TAG,), thumb="#F4F8FD" if bright_on else None)
        self._draw_slider_labels((DYN_TAG,), LEFT_X0, LEFT_X1, SPEED_Y - 25, "SPEED",
                                 f"{int(round(self.state.speed * 100 / 255))}%", speed_on)
        self._draw_slider_track(LEFT_X0, LEFT_X1, SPEED_Y, self.state.speed, SPEED_TRACK, speed_on,
                                PANEL, (DYN_TAG,), thumb="#FFB37F" if speed_on else None)
        self._hit_preview.append(self._slider_hit(LEFT_X0, LEFT_X1, BRIGHT_Y, "brightness", bright_on))
        self._hit_preview.append(self._slider_hit(LEFT_X0, LEFT_X1, SPEED_Y, "speed", speed_on))
        if self.settings.show_volume and self.volume_provider is not None:
            reading = self._volume_reading
            if reading is None:
                volume_text, volume_color = "WINDOWS VOLUME  ·  unavailable", TEXT_DIM
            elif reading.muted:
                volume_text, volume_color = f"WINDOWS VOLUME  ·  muted  ({reading.percent}%)", "#F1B47E"
            else:
                volume_text, volume_color = f"WINDOWS VOLUME  ·  {reading.percent}%", "#BED0E4"
            c.create_text(52, 389, text=volume_text, anchor="w", fill=volume_color,
                          font=FONT_OVERLINE, tags=(DYN_TAG,))
        c.create_text(52, 408, text="Illustrative preview  ·  actual LEDs may look different", anchor="w",
                      fill=TEXT_DIM, font=FONT_SMALL, tags=(DYN_TAG,))

        now = time.monotonic()
        t = max(0.0, now - self._anim_start) if self._is_animating() else 0.0
        key_colors = self._perkey_colors if custom else None
        draw_keyboard(c, KEY_LEFT, KEY_TOP, KEY_UNIT, self.state, t, lit=lit, tag=DYN_TAG, background=PANEL,
                      knob_percent=self._knob_percent(), knob_muted=self._knob_muted(),
                      indicators=self._indicator_state, key_colors=key_colors)
        if not lit:
            self._draw_overlay()

    def _draw_overlay(self) -> None:
        c = self.canvas
        cx = (KEY_LEFT + KEY_LEFT + int(16.5 * KEY_UNIT) + 30) / 2.0
        cy = KEY_TOP + (6.5 * KEY_UNIT + 30) / 2.0
        mode = self.mode
        reason = self.reason
        if mode == "error":
            if reason == "hid_unavailable":
                eyebrow = "DRIVER MISSING"
                title = "HID support isn’t installed"
                body = "Install the Python HID package, then start Keyboard Studio again:   pip install -r requirements.txt"
            elif reason == "enumeration_failed":
                eyebrow = "USB CHECK FAILED"
                title = "Windows couldn’t inspect your USB devices"
                body = (_shorten(self.detail, 115) or "Reconnect the keyboard and try again.") + "  Reconnect the keyboard, then try again."
            elif reason == "internal":
                eyebrow = "SERVICE STOPPED"
                title = "Lighting control hit an unexpected problem"
                body = "Restart Keyboard Studio. If it keeps happening, launch it from a terminal to see the error details."
            elif reason == "wired_inactive":
                eyebrow = "CABLE CONNECTED  ·  2.4G ACTIVE"
                title = "Switch the keyboard to wired mode"
                body = ("The cable is connected, but the keyboard is still using its 2.4G receiver. "
                        "Switch it to USB / wired mode with its mode switch or Fn shortcut, then try again. "
                        "Lighting is read-only in 2.4G and Bluetooth.")
            else:
                eyebrow = "CONNECTION TROUBLE"
                title = "The lighting interface didn’t answer"
                body = ("The wired lighting endpoint was found, but it didn’t respond. Close VIA or other keyboard "
                        "software, or reconnect the USB-C cable, then try again.")
            self._draw_overlay_card(cx, cy, eyebrow, title, body, RED,
                                    button=None if reason == "internal" else "Try again")
            return
        if mode == "disconnected":
            if reason == "lost":
                self._draw_overlay_card(cx, cy, "RECONNECTING", "Hold on — the keyboard just blinked out",
                                        "Keep the USB-C cable connected. This window reconnects automatically.",
                                        ACCENT, button=None, height=126)
                return
            if self.receiver_present:
                eyebrow = "ONE CABLE AWAY"
                title = "Connect via USB-C to customize"
                if self.battery is not None:
                    body = (f"Your 2.4G receiver is online (battery {self.battery}%). Plug in a USB-C cable and "
                            "switch the keyboard to wired mode to control lighting and the LCD. 2.4G and Bluetooth are read-only.")
                else:
                    body = ("Your 2.4G receiver is online. Plug in a USB-C cable and switch the keyboard to wired "
                            "mode to control lighting and the LCD. 2.4G and Bluetooth are read-only.")
            else:
                eyebrow = "ONE CABLE AWAY"
                title = "Connect via USB-C to customize"
                body = ("Lighting and LCD customization need a wired USB-C connection with the keyboard in wired "
                        "mode. Plug in the cable and switch it to USB / wired — this window connects automatically.")
            self._draw_overlay_card(cx, cy, eyebrow, title, body, ACCENT, button="Rescan now")
            return
        # scanning / starting
        self._draw_overlay_card(cx, cy, "STAND BY", "Looking for your B75 PRO MAX…",
                                "Keep it plugged in over USB-C. This only takes a moment.",
                                ACCENT, button=None, height=128)

    def _draw_overlay_card(
        self,
        cx: float,
        cy: float,
        eyebrow: str,
        title: str,
        body: str,
        accent: str,
        *,
        button: str | None,
        height: float = 180,
    ) -> None:
        c = self.canvas
        tag = (DYN_TAG,)
        width = 500
        x1, x2 = cx - width / 2.0, cx + width / 2.0
        y1, y2 = cy - height / 2.0, cy + height / 2.0
        rounded(c, x1 + 2, y1 + 5, x2 + 2, y2 + 5, 19, fill="#050910", tag=tag)
        rounded(c, x1, y1, x2, y2, 18, fill="#0F1826", outline="#2B405A", width=1.4, tag=tag)
        c.create_text(cx, y1 + 22, text=eyebrow, fill=accent, font=FONT_OVERLINE, anchor="n", tags=tag)
        c.create_text(cx, y1 + 41, text=title, fill=TEXT, font=("Segoe UI Semibold", 16), anchor="n", tags=tag)
        c.create_text(cx, y1 + 73, text=body, fill="#ABBAD0", font=FONT_DESC, width=440, justify="center", anchor="n", tags=tag)
        if button:
            bw, bh = 104, 28
            bx1, bx2 = cx - bw / 2.0, cx + bw / 2.0
            by1, by2 = y2 - 39, y2 - 11
            hovered = self._hover_action == "rescan"
            rounded(c, bx1, by1, bx2, by2, 8, fill=ACCENT_HOVER if hovered else ACCENT, outline="", tag=tag)
            c.create_text(cx, (by1 + by2) / 2 - 0.4, text=button, fill="#21150B", font=FONT_BUTTON, tags=tag)
            self._hit_preview.append((bx1, by1, bx2, by2, "rescan", True))


def new_status_is_urgent(mode: str, reason: str) -> bool:
    """Whether a service status should replace a helpful transient footer toast."""
    return mode in ("error", "disconnected") and reason not in ("lost",)


def _shorten(text: str, limit: int) -> str:
    clean = " ".join(str(text).split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rstrip() + "…"
