"""Integration tests for the 1.1 desktop features and their Tk surfaces."""

from __future__ import annotations

import math
import time
import tkinter as tk
import unittest
from unittest import mock

from tests import test_ui as ui_helpers
from yunzii_light import display_editor as editor_module
from yunzii_light.app import KEY_LEFT, KEY_TOP, KEY_UNIT, LightStudioApp
from yunzii_light.art import knob_angle_degrees
from yunzii_light.display import (
    DisplayConfig,
    KeyOverride,
)
from yunzii_light.layout import KEYS
from yunzii_light.service import LightService
from yunzii_light.settings import (
    AppSettings,
    MemorySettingsStore,
)
from yunzii_light.startup import MemoryStartup, StartupError
from yunzii_light.volume import VolumeReading

Q_INDEX = next(index for index, row in enumerate(KEYS) if row[5] == "Q")


class FakeTray:
    """A deterministic tray boundary: callbacks are queued just like pystray."""

    def __init__(self, enqueue, *, started=True):
        self.enqueue = enqueue
        self.started = started
        self.start_calls = 0
        self.stop_calls = 0
        self.running = False

    def start(self):
        self.start_calls += 1
        self.running = self.started
        return self.started

    def stop(self):
        self.stop_calls += 1
        self.running = False

    def send(self, action):
        self.enqueue(action)


class FakeVolume:
    def __init__(self, reading=VolumeReading(63, False)):
        self.reading = reading
        self.read_calls = 0
        self.closed = False

    def read(self):
        self.read_calls += 1
        return self.reading

    def close(self):
        self.closed = True


class RecordingStartup(MemoryStartup):
    """MemoryStartup that records the API arguments and can inject a failure."""

    def __init__(self, enabled=False):
        super().__init__(enabled)
        self.calls = []
        self.fail_next = False

    def set_enabled(self, enabled, minimized=True):
        self.calls.append((bool(enabled), bool(minimized)))
        if self.fail_next:
            self.fail_next = False
            raise StartupError("Could not update the startup entry (simulated).")
        super().set_enabled(enabled, minimized)


class FeatureUiTests(ui_helpers.TkTestCase):
    def make_feature_demo(
        self,
        *,
        settings=None,
        volume_reading=VolumeReading(63, False),
        tray_started=True,
        volume_enabled=True,
        startup_manager=None,
    ):
        self.store = MemorySettingsStore(settings)
        self.trays = []

        def tray_factory(enqueue):
            tray = FakeTray(enqueue, started=tray_started)
            self.trays.append(tray)
            return tray

        self.volume = FakeVolume(volume_reading)
        self.startup = startup_manager if startup_manager is not None else RecordingStartup(False)
        service = LightService(demo=True, poll_interval=0.05)
        self.app = LightStudioApp(
            self.root,
            service,
            settings_store=self.store,
            tray_factory=tray_factory,
            volume_provider=self.volume if volume_enabled else None,
            startup_manager=self.startup,
        )
        self.app.start()
        self.assertTrue(
            ui_helpers.pump_until(self.root, lambda: self.app.mode == "connected"),
            "feature demo should connect",
        )
        if volume_enabled:
            # Let the first volume read and its redraw complete.
            self.assertTrue(
                ui_helpers.pump_until(self.root, lambda: self.app._volume_after_id is not None),
                "volume timer should be scheduled",
            )
        return self.app, service

    @staticmethod
    def header_center(app, action):
        for x1, y1, x2, y2, name, enabled in app._hit_header:
            if name == action:
                return ((x1 + x2) / 2, (y1 + y2) / 2)
        raise AssertionError(f"header action {action!r} was not drawn")

    @staticmethod
    def point_over_key(index, left=KEY_LEFT, top=KEY_TOP, unit=KEY_UNIT):
        _matrix, gx, gy, gw, gh, _legend = KEYS[index]
        return (
            left + 15 + (gx + gw / 2) * unit,
            top + 11 + (gy + gh / 2) * unit,
        )

    @staticmethod
    def texts(canvas):
        return [
            canvas.itemcget(item, "text")
            for item in canvas.find_all()
            if canvas.type(item) == "text"
        ]

    @staticmethod
    def knob_pointer(canvas):
        """Locate the rotary knob's indicator by its drawn geometry and style."""
        grid_x = KEY_LEFT + 15
        grid_y = KEY_TOP + 11
        kx = grid_x + 15.03 * KEY_UNIT
        ky = grid_y + 0.55 * KEY_UNIT
        radius = 0.34 * KEY_UNIT
        for item in canvas.find_all():
            if canvas.type(item) != "line":
                continue
            coords = canvas.coords(item)
            if len(coords) != 4 or float(canvas.itemcget(item, "width")) != 2.5:
                continue
            d1 = math.hypot(coords[0] - kx, coords[1] - ky)
            d2 = math.hypot(coords[2] - kx, coords[3] - ky)
            if radius - 8.7 <= d1 <= radius - 2.7 and radius - 8.7 <= d2 <= radius - 2.7:
                mx, my = (coords[0] + coords[2]) / 2, (coords[1] + coords[3]) / 2
                return (math.degrees(math.atan2(my - ky, mx - kx)) % 360, canvas.itemcget(item, "fill").upper())
        raise AssertionError("knob pointer was not found")

    @staticmethod
    def angle_diff(left, right):
        return abs((left - right + 180) % 360 - 180)

    def wait_for_close(self, app, timeout=3.0):
        deadline = time.monotonic() + timeout
        while not app._closing and time.monotonic() < deadline:
            try:
                self.root.update()
            except tk.TclError:
                break
            time.sleep(0.01)
        self.assertTrue(app._closing, "app should be closing")

    # ----- dialogs and the preview keycap editor ----------------------------

    def test_preview_keycap_editor_has_clear_scope_and_does_not_claim_the_lcd(self):
        app, _service = self.make_feature_demo()
        self.assertIn("Customize keycaps", self.texts(app.canvas))
        self.assertNotIn("Edit display", self.texts(app.canvas))
        header = {name: (x1, y1, x2, y2) for x1, y1, x2, y2, name, _enabled in app._hit_header}
        self.assertLessEqual(header["edit_display"][2], header["settings"][0],
                             "the longer keycap-editor label must not overlap Settings")
        self.assertLess(header["settings"][2], 800,
                        "header buttons must leave room for the connection-status pill")

        app.open_display_editor()
        editor = app._display_editor
        editor.window.withdraw()
        self.assertEqual(editor.window.title(), "Customize keycaps — Yunzii Light Studio")
        editor_text = " ".join(self.texts(editor.canvas))
        self.assertIn("Customize keycaps", editor_text)
        self.assertIn("keyboard's LCD", editor_text)
        self.assertIn("NOT THE KEYBOARD LCD", editor_text)
        self.assertNotIn("Keyboard display", editor_text)

        app.open_settings()
        dialog = app._settings_dialog
        dialog.window.withdraw()
        settings_text = " ".join(self.texts(dialog.canvas))
        self.assertIn("PREVIEW KEYCAPS", settings_text)
        self.assertIn("Make the illustration your own", settings_text)
        self.assertIn("not your keyboard's LCD", settings_text)
        self.assertIn("Open keycap editor", settings_text)
        self.assertNotIn("Open display editor", settings_text)

    def test_header_buttons_open_reusable_dialogs_and_settings_opens_editor(self):
        app, _service = self.make_feature_demo()
        edit_point = self.header_center(app, "edit_display")
        settings_point = self.header_center(app, "settings")
        app._on_press(mock.Mock(x=edit_point[0], y=edit_point[1]))
        editor = app._display_editor
        self.assertIsNotNone(editor)
        editor.window.withdraw()
        self.assertFalse(editor._closed)
        app._on_press(mock.Mock(x=edit_point[0], y=edit_point[1]))
        self.assertIs(editor, app._display_editor, "the editor is a singleton while open")

        app._on_press(mock.Mock(x=settings_point[0], y=settings_point[1]))
        dialog = app._settings_dialog
        self.assertIsNotNone(dialog)
        dialog.window.withdraw()
        self.assertFalse(dialog._closed)
        app._on_press(mock.Mock(x=settings_point[0], y=settings_point[1]))
        self.assertIs(dialog, app._settings_dialog)

        ex1, ey1, ex2, ey2 = dialog.editor_box
        dialog._on_click(mock.Mock(x=(ex1 + ex2) / 2, y=(ey1 + ey2) / 2))
        self.assertIs(editor, app._display_editor)
        dialog.close()
        self.assertIsNone(app._settings_dialog)
        editor.close()
        self.assertIsNone(app._display_editor)

        app.open_settings()
        dialog = app._settings_dialog
        dialog.window.withdraw()
        cx, cy = ((dialog.close_box[0] + dialog.close_box[2]) / 2,
                  (dialog.close_box[1] + dialog.close_box[3]) / 2)
        dialog._on_click(mock.Mock(x=cx, y=cy))
        self.assertIsNone(app._settings_dialog)

    def test_editor_edits_keycap_display_and_never_marks_lighting_dirty(self):
        app, service = self.make_feature_demo()
        before = app.state.as_dict()
        app.open_display_editor()
        ed = app._display_editor
        ed.window.withdraw()
        self.assertEqual(ed.selected_index, 0)
        qx, qy = self.point_over_key(
            Q_INDEX, editor_module.KEY_LEFT, editor_module.KEY_TOP, editor_module.KEY_UNIT
        )
        ed._on_click(mock.Mock(x=qx, y=qy))
        self.assertEqual(ed.selected_index, Q_INDEX)
        self.assertEqual(ed.legend_var.get(), "Q")

        ed.legend_var.set("LAUNCH")
        self.assertEqual(app.settings.display.keys[Q_INDEX].legend, "LAUNCH")
        self.assertEqual(self.store.load().display.keys[Q_INDEX].legend, "LAUNCH")
        self.assertIn("LAUNCH", self.texts(ed.canvas))
        self.assertIn("LAUNCH", self.texts(app.canvas))
        self.assertEqual(app.state.as_dict(), before)
        self.assertFalse(app.dirty)

        ed.legend_var.set("ABCDEFGHIJKLM")
        self.assertEqual(ed.legend_var.get(), "ABCDEFGHIJ")
        self.assertEqual(app.settings.display.keys[Q_INDEX].legend, "ABCDEFGHIJ")
        self.assertIn("ABCDEFGHIJ", self.texts(app.canvas))
        ed.legend_var.set("Line\nBreak")
        self.assertEqual(app.settings.display.keys[Q_INDEX].legend, "Line Break")
        self.assertEqual(ed.legend_var.get(), "Line Break")

        # Pick Citrus. Editing the legend after that must not undo the color.
        ed.legend_var.set("LAUNCH")
        swatch_x = None
        for box, kind, value, enabled in ed._actions:
            if kind == "color" and value == "#D9F26B":
                swatch_x, swatch_y = (box[0] + box[2]) / 2, 541
                ed._on_click(mock.Mock(x=swatch_x, y=swatch_y))
                break
        self.assertIsNotNone(swatch_x, "Citrus swatch should exist")
        override = app.settings.display.keys[Q_INDEX]
        self.assertEqual(override.color, "#D9F26B")
        self.assertEqual(override.legend, "LAUNCH")
        self.assertEqual(app.settings.display.label_for(Q_INDEX, "Q"), "LAUNCH")
        self.assertEqual(self.store.load().display.keys[Q_INDEX].color, "#D9F26B")
        self.assertFalse(app.dirty)
        self.assertEqual(app.state.as_dict(), before)

        # A blank legend hides only the text; the custom keycap color remains.
        ed.legend_var.set("")
        override = app.settings.display.keys[Q_INDEX]
        self.assertEqual(override.legend, "")
        self.assertEqual(app.settings.display.label_for(Q_INDEX, "Q"), "")
        self.assertEqual(override.color, "#D9F26B")
        self.assertNotIn("LAUNCH", self.texts(app.canvas))

        ed._on_click(mock.Mock(x=qx, y=qy))
        clear_box = next(box for box, kind, value, enabled in ed._actions if kind == "clear_key")
        ed._on_click(mock.Mock(x=(clear_box[0] + clear_box[2]) / 2, y=(clear_box[1] + clear_box[3]) / 2))
        self.assertNotIn(Q_INDEX, app.settings.display.keys)
        self.assertEqual(ed.legend_var.get(), "Q")
        self.assertIn("Q", self.texts(app.canvas))
        self.assertIsNone(ed._hit_action(qx, qy), "clicking a key must not activate a property button")

        # Customize two keys, close, then reopen: it starts on the first one and
        # restores the value in the entry.
        ed.legend_var.set("START")
        esc_override = KeyOverride(color="#FF8E7A")
        app.set_display_color(0, "#FF8E7A")
        ed.close()
        self.assertIsNone(app._display_editor)
        app.open_display_editor()
        ed2 = app._display_editor
        ed2.window.withdraw()
        self.assertEqual(ed2.selected_index, 0)
        self.assertEqual(ed2.legend_var.get(), "Esc")
        self.assertIn("2 keys customized", " ".join(self.texts(ed2.canvas)))
        self.assertEqual(app.settings.display.keys[0], esc_override)

        ed2._select_key(Q_INDEX)
        self.assertEqual(ed2.legend_var.get(), "START")
        ed2.window.withdraw()
        reset_box = next(box for box, kind, value, enabled in ed2._actions if kind == "reset_all")
        ed2._on_click(mock.Mock(x=(reset_box[0] + reset_box[2]) / 2, y=(reset_box[1] + reset_box[3]) / 2))
        self.assertFalse(app.settings.display.keys)
        self.assertEqual(ed2.legend_var.get(), "Q")
        self.assertEqual(self.store.load().display, DisplayConfig())
        self.assertEqual(app.state.as_dict(), before)

    # ----- settings, startup registration, and volume visibility ----------

    def test_settings_toggles_persist_and_update_the_preview(self):
        app, _service = self.make_feature_demo()
        self.assertIsNotNone(self.knob_pointer(app.canvas))
        self.assertTrue(any("WINDOWS VOLUME" in text and "63%" in text for text in self.texts(app.canvas)))
        app.open_settings()
        dialog = app._settings_dialog
        dialog.window.withdraw()

        for key in ("minimize_to_tray", "show_volume"):
            self.assertIn(key, dialog.toggle_boxes)
            dialog._toggle(key)
            dialog.window.withdraw()
        self.assertTrue(app.settings.minimize_to_tray)
        self.assertFalse(app.settings.show_volume)
        saved = self.store.load()
        self.assertTrue(saved.minimize_to_tray)
        self.assertFalse(saved.show_volume)
        self.assertFalse(any("WINDOWS VOLUME" in text for text in self.texts(app.canvas)))
        angle, fill = self.knob_pointer(app.canvas)
        self.assertAlmostEqual(angle, knob_angle_degrees(None) % 360, places=1)
        self.assertEqual(fill, "#F2C39A")

        dialog._toggle("show_volume")
        dialog.window.withdraw()
        self.assertTrue(app.settings.show_volume)
        self.assertTrue(any("WINDOWS VOLUME" in text and "63%" in text for text in self.texts(app.canvas)))
        angle, _fill = self.knob_pointer(app.canvas)
        self.assertAlmostEqual(angle, (135 + 270 * 0.63) % 360, places=1)

        dialog._toggle("start_with_windows")
        dialog.window.withdraw()
        self.assertTrue(app.settings.start_with_windows)
        self.assertTrue(self.startup.is_enabled())
        self.assertEqual(self.startup.calls[-1], (True, True), "start minimized defaults on")
        self.assertEqual(self.store.load().start_with_windows, True)

        dialog._toggle("start_minimized")
        dialog.window.withdraw()
        self.assertFalse(app.settings.start_minimized)
        self.assertEqual(self.startup.calls[-1], (True, False))
        self.assertEqual(self.store.load().start_minimized, False)

        dialog._toggle("start_with_windows")
        dialog.window.withdraw()
        self.assertFalse(app.settings.start_with_windows)
        self.assertFalse(self.startup.is_enabled())
        self.assertEqual(self.startup.calls[-1], (False, False))
        self.assertEqual(self.store.load().start_with_windows, False)

        # The minimized preference can be prepared while auto-start is off,
        # without touching the registry entry.
        calls_before = len(self.startup.calls)
        dialog._toggle("start_minimized")
        dialog.window.withdraw()
        self.assertTrue(app.settings.start_minimized)
        self.assertEqual(len(self.startup.calls), calls_before)
        self.assertTrue(self.store.load().start_minimized)

        dialog._toggle("minimize_to_tray")
        dialog.window.withdraw()
        self.assertFalse(app.settings.minimize_to_tray)
        self.assertFalse(self.store.load().minimize_to_tray)

        # Reopen demonstrates that settings live in the store rather than
        # only on canvas.
        dialog._toggle("close_to_tray")
        dialog.window.withdraw()
        dialog.close()
        self.assertFalse(self.store.load().close_to_tray)
        app.open_settings()
        reopened = app._settings_dialog
        reopened.window.withdraw()
        self.assertTrue(reopened.canvas.type("all"))
        self.assertFalse(app.settings.close_to_tray)

    def test_startup_failure_is_reported_without_flipping_the_setting(self):
        app, _service = self.make_feature_demo()
        app.open_settings()
        dialog = app._settings_dialog
        dialog.window.withdraw()
        self.startup.fail_next = True
        dialog._toggle("start_with_windows")
        dialog.window.withdraw()
        self.assertFalse(app.settings.start_with_windows)
        self.assertFalse(self.startup.is_enabled())
        self.assertIn("Could not update", " ".join(self.texts(dialog.canvas)))
        self.assertFalse(self.store.load().start_with_windows)

    def test_knob_tracks_windows_volume_and_muted_state(self):
        app, _service = self.make_feature_demo()
        angle, fill = self.knob_pointer(app.canvas)
        self.assertAlmostEqual(angle, (135 + 270 * 0.63) % 360, places=1)
        self.assertEqual(fill, "#F2C39A")
        self.assertTrue(any("63%" in text for text in self.texts(app.canvas)))

        self.volume.reading = VolumeReading(20, False)
        self.assertTrue(ui_helpers.pump_until(
            self.root, lambda: app._volume_reading is not None and app._volume_reading.percent == 20
        ))
        angle, fill = self.knob_pointer(app.canvas)
        self.assertAlmostEqual(angle, (135 + 270 * 0.20) % 360, places=1)
        self.assertEqual(fill, "#F2C39A")
        self.assertTrue(any("WINDOWS VOLUME" in text and "20%" in text for text in self.texts(app.canvas)))

        self.volume.reading = VolumeReading(20, True)
        self.assertTrue(ui_helpers.pump_until(
            self.root, lambda: app._volume_reading is not None and app._volume_reading.muted
        ))
        angle, fill = self.knob_pointer(app.canvas)
        self.assertAlmostEqual(angle, (135 + 270 * 0.20) % 360, places=1)
        self.assertEqual(fill, "#6F8299")
        self.assertTrue(any("muted" in text and "20%" in text for text in self.texts(app.canvas)))

        self.volume.reading = None
        self.assertTrue(ui_helpers.pump_until(self.root, lambda: app._volume_reading is None))
        angle, fill = self.knob_pointer(app.canvas)
        self.assertAlmostEqual(angle, knob_angle_degrees(None) % 360, places=1)
        self.assertEqual(fill, "#F2C39A")
        self.assertTrue(any("unavailable" in text.lower() for text in self.texts(app.canvas)))

        # Without a volume provider there is simply no knob feedback/caption.
        app.close()
        self.root = tk.Tk()
        self.root.withdraw()
        app, _service = self.make_feature_demo(volume_enabled=False)
        self.assertIsNone(app.volume_provider)
        angle, fill = self.knob_pointer(app.canvas)
        self.assertAlmostEqual(angle, knob_angle_degrees(None) % 360, places=1)
        self.assertEqual(fill, "#F2C39A")
        self.assertFalse(any("WINDOWS VOLUME" in text for text in self.texts(app.canvas)))

    # ----- tray lifecycle, hidden polling, and clean exit ------------------

    def test_tray_hide_show_minimize_and_clean_exit(self):
        app, _service = self.make_feature_demo()
        tray = self.trays[-1]
        self.assertTrue(tray.running)
        app.open_settings()
        app.open_display_editor()
        dialog, editor = app._settings_dialog, app._display_editor
        dialog.window.withdraw()
        editor.window.withdraw()

        app._on_window_close()
        self.assertTrue(app._hidden)
        self.assertTrue(dialog._closed)
        self.assertTrue(editor._closed)
        self.assertIsNone(app._settings_dialog)
        self.assertIsNone(app._display_editor)
        self.assertIsNone(app._volume_after_id)
        self.assertEqual(str(self.root.state()), "withdrawn")
        self.assertFalse(app._closing)
        self.assertTrue(tray.running)
        reads_before = self.volume.read_calls

        # Hidden polling: the UI timers can tick while no volume RPC is running.
        end = time.monotonic() + 0.18
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertEqual(self.volume.read_calls, reads_before)

        tray.send("show")
        self.assertTrue(ui_helpers.pump_until(self.root, lambda: not app._hidden and app._volume_after_id is not None))
        self.assertEqual(str(self.root.state()), "normal")
        self.root.withdraw()

        tray.send("editor")
        self.assertTrue(ui_helpers.pump_until(self.root, lambda: app._display_editor is not None))
        app._display_editor.window.withdraw()
        tray.send("settings")
        self.assertTrue(ui_helpers.pump_until(self.root, lambda: app._settings_dialog is not None))
        app._settings_dialog.window.withdraw()
        dialog = app._settings_dialog
        app.settings.minimize_to_tray = True
        with mock.patch.object(self.root, "state", return_value="iconic"):
            app._on_root_unmap()
            self.root.update()
            self.root.update()
        self.assertTrue(app._hidden)
        self.assertTrue(dialog._closed)
        self.assertEqual(str(self.root.state()), "withdrawn")

        tray.send("show")
        self.assertTrue(ui_helpers.pump_until(self.root, lambda: not app._hidden))
        tray.send("quit")
        self.wait_for_close(app)
        self.assertTrue(app._closing)
        self.assertTrue(self.volume.closed)
        self.assertEqual(tray.stop_calls, 1)
        self.assertFalse(tray.running)

    def test_without_a_tray_closing_exits_instead_of_hiding(self):
        app, _service = self.make_feature_demo(tray_started=False)
        tray = self.trays[-1]
        self.assertEqual(tray.start_calls, 1)
        self.assertFalse(tray.running)
        self.assertFalse(app._tray_ready)
        app._on_window_close()
        self.assertTrue(app._closing)
        self.assertTrue(self.volume.closed)
        self.assertEqual(tray.stop_calls, 1)

    def test_start_hidden_starts_on_tray_without_starting_volume_polling(self):
        self.store = MemorySettingsStore()
        self.trays = []

        def tray_factory(enqueue):
            tray = FakeTray(enqueue)
            self.trays.append(tray)
            return tray

        self.volume = FakeVolume()
        self.startup = RecordingStartup(False)
        service = LightService(demo=True, poll_interval=0.05)
        self.app = LightStudioApp(
            self.root, service, settings_store=self.store, tray_factory=tray_factory,
            volume_provider=self.volume, startup_manager=self.startup,
        )
        self.app.start(start_hidden=True)
        self.assertTrue(self.app._hidden)
        self.assertTrue(self.app._tray_ready)
        self.assertIsNone(self.app._volume_after_id)
        end = time.monotonic() + 0.13
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)
        self.assertEqual(self.volume.read_calls, 0)
        self.assertTrue(ui_helpers.pump_until(self.root, lambda: self.app.mode == "connected"))
        self.trays[-1].send("show")
        self.assertTrue(ui_helpers.pump_until(self.root, lambda: not self.app._hidden))
        self.assertTrue(ui_helpers.pump_until(self.root, lambda: self.app._volume_after_id is not None))
        self.assertGreater(self.volume.read_calls, 0)

    def test_display_config_defaults_do_not_modify_lighting_state(self):
        app, service = self.make_feature_demo()
        before = app.state.as_dict()
        app.set_display_legend(Q_INDEX, "HELLO")
        app.set_display_color(Q_INDEX, "#D9F26B")
        app.clear_display_key(Q_INDEX)
        app.reset_display()
        self.assertEqual(app.state.as_dict(), before)
        self.assertFalse(app.dirty)


if __name__ == "__main__":
    unittest.main()
