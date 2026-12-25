"""Integration tests for the 1.1 desktop features and their Tk surfaces."""

from __future__ import annotations

import math
from datetime import datetime as RealDateTime
from pathlib import Path
import tempfile
import threading
import time
import tkinter as tk
import unittest
from unittest import mock

from PIL import Image

from tests import test_ui as ui_helpers
from yunzii_light.app import KEY_LEFT, KEY_TOP, KEY_UNIT, LightStudioApp
from yunzii_light.art import knob_angle_degrees
from yunzii_light.service import LightService
from yunzii_light.settings import (
    AppSettings,
    MemorySettingsStore,
)
from yunzii_light.startup import MemoryStartup, StartupError
from yunzii_light.volume import VolumeReading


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

    # ----- LCD dialog, settings and startup -------------------------------

    @staticmethod
    def click_hit(dialog, action):
        box = dialog.hit_boxes[action]
        dialog._on_click(mock.Mock(x=(box[0] + box[2]) / 2, y=(box[1] + box[3]) / 2))

    def test_lcd_dialog_is_the_real_screen_customizer(self):
        app, _service = self.make_feature_demo()
        self.assertIn("Customize LCD", self.texts(app.canvas))
        self.assertNotIn("Customize keycaps", self.texts(app.canvas))
        header = {name: (x1, y1, x2, y2) for x1, y1, x2, y2, name, _enabled in app._hit_header}
        self.assertLessEqual(header["lcd"][2], header["settings"][0],
                             "the Customize LCD button must not overlap Settings")
        self.assertLess(header["settings"][2], 800,
                        "header buttons must leave room for the connection-status pill")

        app.open_lcd_dialog()
        dialog = app._lcd_dialog
        self.assertIsNotNone(dialog)
        dialog.window.withdraw()
        self.assertEqual(dialog.window.title(), "Customize LCD — Yunzii Keyboard Studio")
        text = " ".join(self.texts(dialog.canvas))
        self.assertIn("Customize LCD", text)
        self.assertIn("KEYBOARD LCD", text)
        self.assertIn("Send to LCD", text)
        self.assertIn("Sync clock to this PC", text)
        self.assertNotIn("Clear stored picture", text)
        self.assertIn("YOUR PICTURE OR GIF", text)
        self.assertNotIn("Customize keycaps", text)
        self.assertNotIn("keycap editor", text.lower())
        for action in ("page:home", "page:picture", "page:gif", "sync_clock",
                       "choose_picture", "choose_gif"):
            self.assertIn(action, dialog.hit_boxes)
        self.assertNotIn("clear_picture", dialog.hit_boxes)
        self.assertNotIn("clear_gif", dialog.hit_boxes)
        self.assertNotIn("send", dialog.hit_boxes, "nothing can be sent before choosing a file")

        self.click_hit(dialog, "page:gif")
        self.assertTrue(ui_helpers.pump_until(
            self.root, lambda: not app.lcd_busy and app.lcd_current_page() == "gif"
        ))
        self.assertIn("GIF screen selected on the LCD.", " ".join(self.texts(dialog.canvas)))
        self.assertIn("Clear stored GIF", self.texts(dialog.canvas))
        self.assertIn("clear_gif", dialog.hit_boxes)
        self.assertNotIn("clear_picture", dialog.hit_boxes)
        self.click_hit(dialog, "page:home")
        self.assertTrue(ui_helpers.pump_until(
            self.root, lambda: not app.lcd_busy and app.lcd_current_page() == "home"
        ))
        self.assertNotIn("clear_gif", dialog.hit_boxes)
        self.assertNotIn("clear_picture", dialog.hit_boxes)

        app.open_settings()
        settings = app._settings_dialog
        settings.window.withdraw()
        settings_text = " ".join(self.texts(settings.canvas))
        self.assertIn("KEYBOARD LCD", settings_text)
        self.assertIn("Make the screen on your keyboard yours", settings_text)
        self.assertIn("Pictures, GIFs, clock sync and LCD pages over USB-C.", settings_text)
        self.assertIn("Customize LCD", settings_text)
        self.assertNotIn("PREVIEW KEYCAPS", settings_text)
        self.assertNotIn("keycap editor", settings_text.lower())
        self.assertNotIn("not your keyboard's LCD", settings_text)

        ex1, ey1, ex2, ey2 = settings.editor_box
        settings._on_click(mock.Mock(x=(ex1 + ex2) / 2, y=(ey1 + ey2) / 2))
        self.assertIs(app._lcd_dialog, dialog, "the LCD editor is reused while open")
        settings.close()
        dialog.close()
        self.assertIsNone(app._settings_dialog)
        self.assertIsNone(app._lcd_dialog)

    def test_lcd_home_preview_matches_the_physical_clock_and_status_layout(self):
        app, _service = self.make_feature_demo()
        clock = [RealDateTime(2026, 12, 25, 12, 14, 59)]
        with mock.patch("yunzii_light.lcd_ui.datetime") as fake_datetime:
            fake_datetime.now.side_effect = lambda: clock[0]
            app.open_lcd_dialog()
            dialog = app._lcd_dialog
            dialog.window.withdraw()

            text = " ".join(self.texts(dialog.canvas))
            self.assertIn("12/25", text)
            self.assertIn("12:14", text)
            self.assertIn("2.4G", text)
            self.assertIn("WIN", text)
            self.assertNotIn("YUNZII", text)
            self.assertNotIn("87%", text)
            self.assertNotIn("CAPS", text)
            self.assertEqual(len(dialog.canvas.find_withtag("lcd_home_clock")), 1)
            self.assertGreaterEqual(len(dialog.canvas.find_withtag("lcd_home_status")), 4)
            self.assertGreaterEqual(len(dialog.canvas.find_withtag("lcd_knob")), 1)
            self.assertIsNotNone(dialog._home_after_id, "home clock should refresh on its own")

            clock[0] = RealDateTime(2026, 12, 25, 12, 15, 0)
            self.assertTrue(ui_helpers.pump_until(
                self.root,
                lambda: "12:15" in " ".join(self.texts(dialog.canvas)),
                2.0,
            ))
            self.assertIsNotNone(dialog._home_after_id)

            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "photo.png"
                Image.new("RGB", (160, 96), (40, 100, 150)).save(path)
                self.assertTrue(dialog.load_picture(path))
            self.assertIsNone(dialog._home_after_id)
            self.assertNotIn("12:15", " ".join(self.texts(dialog.canvas)))
            self.assertEqual(len(dialog.canvas.find_withtag("lcd_photo")), 1)
            self.assertGreaterEqual(len(dialog.canvas.find_withtag("lcd_knob")), 1)
            dialog.close()
        self.assertIsNone(app._lcd_dialog)

    def test_lcd_dialog_prepares_and_sends_a_real_picture_job(self):
        app, _service = self.make_feature_demo()
        before = app.state.as_dict()
        app.open_lcd_dialog()
        dialog = app._lcd_dialog
        dialog.window.withdraw()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "badge.png"
            Image.new("RGB", (200, 100), (25, 120, 200)).save(path)
            self.assertTrue(dialog.load_picture(path))
            self.assertEqual(dialog._source_kind, "picture")
            prepared = dialog.prepared
            self.assertEqual(len(prepared.pixels), 30720)
            self.assertEqual(prepared.image.size, (160, 96))
            self.assertIn("badge.png", self.texts(dialog.canvas))
            self.assertIn("send", dialog.hit_boxes)
            self.assertIn("Clear stored picture", self.texts(dialog.canvas))
            self.assertIn("clear_picture", dialog.hit_boxes)
            self.assertNotIn("clear_gif", dialog.hit_boxes)
            original_pixels = prepared.pixels

            self.click_hit(dialog, "fit:crop")
            self.assertEqual(dialog.fit, "crop")
            self.assertEqual(dialog.prepared.fit, "crop")
            self.click_hit(dialog, "rotation:90")
            self.assertEqual(dialog.rotation, 90)
            self.assertEqual(dialog.prepared.rotation, 90)
            self.assertNotEqual(dialog.prepared.pixels, original_pixels)
            self.assertEqual(app.state.as_dict(), before)
            self.assertFalse(app.dirty)

            self.click_hit(dialog, "send")
            self.assertTrue(ui_helpers.pump_until(
                self.root,
                lambda: not app.lcd_busy and app.lcd_current_page() == "picture",
            ))
            self.assertIn("Picture sent and selected on the LCD.", " ".join(self.texts(dialog.canvas)))
            self.assertEqual(app.lcd_job_snapshot()["state"], "done")
            self.assertEqual(app.lcd_job_snapshot()["action"], "upload_picture")
            self.assertEqual(app.state.as_dict(), before)
            self.assertFalse(app.dirty)

            self.click_hit(dialog, "page:home")
            self.assertTrue(ui_helpers.pump_until(
                self.root, lambda: not app.lcd_busy and app.lcd_current_page() == "home"
            ))
            self.assertIn("Home screen selected on the LCD.", " ".join(self.texts(dialog.canvas)))

            self.click_hit(dialog, "sync_clock")
            self.assertTrue(ui_helpers.pump_until(
                self.root,
                lambda: not app.lcd_busy
                and app.lcd_job_snapshot()["action"] == "clock"
                and app.lcd_job_snapshot()["state"] == "done",
            ))
            self.assertIn("Clock synced with this computer.", " ".join(self.texts(dialog.canvas)))

            self.click_hit(dialog, "page:picture")
            self.assertTrue(ui_helpers.pump_until(
                self.root, lambda: not app.lcd_busy and app.lcd_current_page() == "picture"
            ))
            self.click_hit(dialog, "clear_picture")
            self.assertTrue(dialog._confirm_clear)
            self.assertIn("Click again to confirm removal", " ".join(self.texts(dialog.canvas)))
            self.click_hit(dialog, "clear_picture")
            self.assertTrue(ui_helpers.pump_until(
                self.root,
                lambda: not app.lcd_busy
                and app.lcd_job_snapshot()["action"] == "delete_picture"
                and app.lcd_job_snapshot()["state"] == "done",
            ))
            self.assertIn("Stored picture removed from the LCD.", " ".join(self.texts(dialog.canvas)))
            self.assertEqual(dialog.preview_page, "home")
            self.assertNotIn("clear_picture", dialog.hit_boxes)
            self.assertEqual(app.state.as_dict(), before, "LCD work must never edit RGB settings")
            self.assertFalse(app.dirty)
        dialog.close()
        self.assertIsNone(app._lcd_dialog)

    def test_lcd_dialog_gif_playback_and_upload(self):
        app, _service = self.make_feature_demo()
        before = app.state.as_dict()
        app.open_lcd_dialog()
        dialog = app._lcd_dialog
        dialog.window.withdraw()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pulse.gif"
            frames = [Image.new("RGB", (96, 96), color) for color in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
            frames[0].save(path, save_all=True, append_images=frames[1:], duration=100, loop=0)
            self.assertTrue(dialog.load_animation(path))
            self.assertEqual(dialog._source_kind, "gif")
            self.assertEqual(len(dialog.prepared.frames), 3)
            self.assertEqual(len(dialog.prepared.pixels), 3)
            self.assertTrue(1 <= dialog.fps <= 60)
            start_fps = dialog.fps
            if start_fps < 60:
                self.click_hit(dialog, "fps_up")
                self.assertGreater(dialog.fps, start_fps)
                self.click_hit(dialog, "fps_down")
                self.assertEqual(dialog.fps, start_fps)
            else:
                self.click_hit(dialog, "fps_down")
                self.assertLess(dialog.fps, start_fps)
                self.click_hit(dialog, "fps_up")
                self.assertEqual(dialog.fps, start_fps)
            self.assertIn("GIF", " ".join(self.texts(dialog.canvas)))
            self.assertIn("send", dialog.hit_boxes)

            self.click_hit(dialog, "send")
            self.assertTrue(ui_helpers.pump_until(
                self.root, lambda: not app.lcd_busy and app.lcd_current_page() == "gif"
            ))
            self.assertIn("Animation sent and selected on the LCD.", " ".join(self.texts(dialog.canvas)))
            self.assertEqual(app.lcd_job_snapshot()["action"], "upload_gif")
            self.assertEqual(app.lcd_job_snapshot()["state"], "done")
            self.assertEqual(app.state.as_dict(), before)
            self.assertFalse(app.dirty)
            self.assertEqual(dialog.preview_page, "gif")
            self.assertIn("Clear stored GIF", self.texts(dialog.canvas))
            self.assertIn("clear_gif", dialog.hit_boxes)
            self.assertNotIn("clear_picture", dialog.hit_boxes)
            self.click_hit(dialog, "clear_gif")
            self.assertTrue(dialog._confirm_clear)
            self.assertIn("Click again to confirm removal", " ".join(self.texts(dialog.canvas)))
            self.click_hit(dialog, "clear_gif")
            self.assertTrue(ui_helpers.pump_until(
                self.root,
                lambda: not app.lcd_busy
                and app.lcd_job_snapshot()["action"] == "delete_gif"
                and app.lcd_job_snapshot()["state"] == "done",
            ))
            self.assertIn("Stored GIF removed from the LCD.", " ".join(self.texts(dialog.canvas)))
            self.assertEqual(dialog.preview_page, "gif")
            self.assertIn("Clear stored GIF", self.texts(dialog.canvas),
                          "the GIF quick action stays available after clearing the stored GIF")
            self.assertEqual(app.state.as_dict(), before)
            self.assertFalse(app.dirty)
        dialog.close()
        self.assertIsNone(app._lcd_dialog)

    def test_lcd_cancel_button_is_available_during_a_gif_transfer_and_recovers(self):
        app, service = self.make_feature_demo()
        app.open_lcd_dialog()
        dialog = app._lcd_dialog
        dialog.window.withdraw()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "long.gif"
            frames = [Image.new("RGB", (32, 32), color) for color in ((255, 0, 0), (0, 0, 255))]
            frames[0].save(path, save_all=True, append_images=frames[1:], duration=100, loop=0)
            self.assertTrue(dialog.load_animation(path))
        # Simulate the middle of a real upload: the service's worker would be
        # sleeping between packets, with its cancellation Event registered.
        cancel_event = threading.Event()
        service._lcd_cancel_event = cancel_event
        try:
            started = {
                "type": "lcd_started", "action": "upload_gif",
                "title": "long.gif", "total": 1900, "demo": True,
            }
            app._handle_lcd_event(started)
            dialog.on_lcd_event(started)
            self.assertTrue(app.lcd_busy)
            self.assertIn("Cancel GIF transfer", self.texts(dialog.canvas))
            self.assertIn("cancel_lcd", dialog.hit_boxes)
            self.assertNotIn("send", dialog.hit_boxes)

            self.click_hit(dialog, "cancel_lcd")
            self.assertTrue(cancel_event.is_set())
            self.assertTrue(app.lcd_job_snapshot()["cancelling"])
            self.assertIn("Cancelling…", self.texts(dialog.canvas))
            self.assertNotIn("cancel_lcd", dialog.hit_boxes,
                             "a second click must not double-send cancellation")
            self.assertTrue(app.lcd_busy)

            cancelled = {
                "type": "lcd_cancelled", "action": "upload_gif", "title": "long.gif",
                "message": "GIF transfer cancelled. The animation on the keyboard may be incomplete.",
                "demo": True,
            }
            app._handle_lcd_event(cancelled)
            dialog.on_lcd_event(cancelled)
            self.assertFalse(app.lcd_busy)
            self.assertFalse(app.lcd_job_snapshot()["cancelling"])
            self.assertEqual(app.lcd_job_snapshot()["state"], "cancelled")
            self.assertIsNone(app.lcd_current_page())
            self.assertIn("GIF transfer cancelled", " ".join(self.texts(dialog.canvas)))
            self.assertIn("send", dialog.hit_boxes, "the user can retry without reopening the dialog")
            self.assertNotIn("cancel_lcd", dialog.hit_boxes)
        finally:
            service._lcd_cancel_event = None
        # The dialog can now close normally.
        dialog.close()
        self.assertIsNone(app._lcd_dialog)

    def test_gif_upload_size_controls_frame_count_and_transfer_time(self):
        app, _service = self.make_feature_demo()
        app.open_lcd_dialog()
        dialog = app._lcd_dialog
        dialog.window.withdraw()
        # No GIF yet: the size controls are visible as a hint, but disabled.
        self.assertIn("GIF UPLOAD SIZE", " ".join(self.texts(dialog.canvas)))
        self.assertNotIn("gif_cap:48", dialog.hit_boxes)
        self.assertNotIn("gif_cap:160", dialog.hit_boxes)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "many-frames.gif"
            frames = [
                Image.new("RGB", (16, 16), (index * 4 % 256, index * 8 % 256, 180))
                for index in range(60)
            ]
            frames[0].save(
                path, save_all=True, append_images=frames[1:], duration=50, loop=0
            )
            self.assertTrue(dialog.load_animation(path))
            self.assertEqual(dialog.gif_upload_cap, 48)
            self.assertEqual(len(dialog.prepared.frames), 48)
            self.assertEqual(len(dialog.prepared.pixels), 48)
            self.assertIn("gif_cap:48", dialog.hit_boxes)
            self.assertIn("gif_cap:160", dialog.hit_boxes)
            fast_fps = dialog.fps

            self.click_hit(dialog, "gif_cap:160")
            self.assertEqual(dialog.gif_upload_cap, 160)
            self.assertEqual(len(dialog.prepared.frames), 60)
            self.assertEqual(len(dialog.prepared.pixels), 60)
            full_fps = dialog.fps
            self.assertGreater(full_fps, fast_fps)
            # Sampling fewer frames is only a speed optimization when the
            # animation still takes the same time to play on the keyboard.
            self.assertAlmostEqual(48 / fast_fps, 60 / full_fps, places=1)

            self.click_hit(dialog, "gif_cap:48")
            self.assertEqual(dialog.gif_upload_cap, 48)
            self.assertEqual(dialog.fps, fast_fps)
            self.assertEqual(len(dialog.prepared.frames), 48)
        dialog.close()
        self.assertIsNone(app._lcd_dialog)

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
        app.open_lcd_dialog()
        dialog, lcd_dialog = app._settings_dialog, app._lcd_dialog
        dialog.window.withdraw()
        lcd_dialog.window.withdraw()

        app._on_window_close()
        self.assertTrue(app._hidden)
        self.assertTrue(dialog._closed)
        self.assertTrue(lcd_dialog._closed)
        self.assertIsNone(app._settings_dialog)
        self.assertIsNone(app._lcd_dialog)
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

        tray.send("lcd")
        self.assertTrue(ui_helpers.pump_until(self.root, lambda: app._lcd_dialog is not None))
        app._lcd_dialog.window.withdraw()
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

if __name__ == "__main__":
    unittest.main()
