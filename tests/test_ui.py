import queue
import time
import tkinter as tk
import unittest
from types import SimpleNamespace

from yunzii_light.app import (
    KEY_LEFT,
    LEFT_X1,
    LightStudioApp,
    PATTERN_ROWS,
    ROW_PITCH,
    ROW_TOP,
    ROW_X,
    SAVE_RECT,
)
from yunzii_light import perkey
from yunzii_light.service import LightService


def pump_until(root, predicate, timeout=3.0):
    """Process Tk events until predicate is true or the deadline expires."""
    deadline = time.monotonic() + timeout
    while True:
        root.update()
        if predicate():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.01)


def rescan_center(app):
    for x1, y1, x2, y2, action, enabled in app._hit_preview:
        if action == "rescan":
            return ((x1 + x2) / 2, (y1 + y2) / 2)
    raise AssertionError("No rescan/retry button was drawn")


class StubService:
    """UI-only fake service whose events and calls are controlled by the test."""

    demo = False

    def __init__(self):
        self.events = queue.Queue()
        self.started = False
        self.closed = False
        self.requests = []
        self.saved = 0
        self.rescans = 0

    def start(self):
        self.started = True

    def close(self, timeout=2.0):
        self.closed = True

    def set_field(self, field, value):
        self.requests.append(("set", field, value))

    def save(self):
        self.saved += 1

    def reconnect_now(self):
        self.rescans += 1

    def push(self, **event):
        self.events.put(event)


class TkTestCase(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.root.withdraw()
        self.app = None
        self.addCleanup(self._destroy)

    def _destroy(self):
        app = getattr(self, "app", None)
        if app is not None and not app._closing:
            try:
                app.close()
            except tk.TclError:
                pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def make_demo(self):
        service = LightService(demo=True, poll_interval=0.05)
        self.app = LightStudioApp(self.root, service)
        self.app.start()
        self.assertTrue(pump_until(self.root, lambda: self.app.mode == "connected"), "demo should connect")
        return self.app, service

    @staticmethod
    def canvas_texts(app):
        canvas = app.canvas
        return [canvas.itemcget(item, "text") for item in canvas.find_all()
                if canvas.type(item) == "text"]


class DemoUiTests(TkTestCase):
    def test_initial_demo_state_and_live_controls(self):
        app, service = self.make_demo()
        self.assertTrue(app.demo)
        self.assertFalse(app.dirty)
        self.assertEqual(app.state.effect, 5)
        self.assertEqual(app.state.brightness, 215)
        self.assertEqual(app._baseline, app.state)
        self.assertTrue(app._is_animating())
        self.assertIsNotNone(app._anim_after_id)
        self.assertIn("DEMO MODE", app._status_appearance()[0])
        self.assertEqual(app.hex_entry.cget("state"), "normal")
        self.assertIn("Simulation only", " ".join(self.canvas_texts(app)))

        app._on_pattern(1)
        self.assertEqual(app.state.effect, 1)
        self.assertTrue(app.dirty)
        self.assertIsNone(app._anim_after_id)
        self.assertFalse(app._is_animating())
        self.assertTrue(pump_until(self.root, lambda: app._flush_after_id is None))

        app._on_pattern(3)
        self.assertTrue(app._is_animating())
        self.assertIsNotNone(app._anim_after_id)
        app._set_slider_from_x("brightness", LEFT_X1)
        self.assertEqual(app.state.brightness, 255)
        app._set_slider_from_x("speed", 52)
        self.assertEqual(app.state.speed, 0)
        self.assertTrue(app._is_animating(), "speed zero should not stop the illustrative preview")

    def test_preview_sliders_clear_the_keyboard_glow(self):
        # draw_keyboard's outer glow begins at KEY_LEFT - 22. Keep the full
        # preview slider track at least 24 px clear of it.
        self.assertGreaterEqual(KEY_LEFT - 22 - LEFT_X1, 24)

    def test_hex_validation_and_brightness_semantics(self):
        app, service = self.make_demo()
        original = app.state.copy()
        app._hex_var.set("#nope")
        self.assertFalse(app._apply_hex())
        self.assertTrue(app._hex_error)
        self.assertEqual(app.state, original)
        self.assertEqual(app.hex_entry.cget("state"), "normal")
        app._hex_var.set("#123456")
        self.assertTrue(app._apply_hex())
        self.assertEqual(app._hex_error, "")
        self.assertEqual(app._hex_var.get(), "#123456")
        self.assertEqual(app.state.brightness, 0x56)
        self.assertEqual(app.state.effect, original.effect)
        self.assertTrue(app.dirty)
        app._hex_var.set("#12")
        # A focus loss silently restores the canonical value for an unfinished edit.
        self.assertFalse(app._apply_hex(from_focus_loss=True))
        self.assertEqual(app._hex_var.get(), "#123456")
        self.assertEqual(app._hex_error, "")

    def test_pattern_change_hex_save_and_discard_full_cycle(self):
        app, service = self.make_demo()
        app._on_pattern(3)
        app._set_slider_from_x("brightness", 340)
        app._set_slider_from_x("speed", 130)
        app._hex_var.set("#FF8A3D")
        self.assertTrue(app._apply_hex())
        self.assertEqual(app._hex_var.get(), "#FF8A3D")
        self.assertTrue(app.dirty)
        self.assertTrue(pump_until(
            self.root, lambda: app._flush_after_id is None and not app._pending_fields
        ))
        app._on_save()
        self.assertTrue(app.saving)
        self.assertTrue(pump_until(self.root, lambda: not app.saving and app._toast is not None))
        self.assertFalse(app.dirty)
        self.assertEqual(app._baseline, app.state)
        self.assertIn("Demo saved", app._toast["text"])
        self.assertEqual(app._find_hit(1080, (SAVE_RECT[1] + SAVE_RECT[3]) / 2), ("save", False))
        self.assertEqual(app.state.effect, 3)
        self.assertTrue(app._is_animating())
        self.assertIsNotNone(app._anim_after_id)

        saved = app.state.copy()
        app._on_pattern(1)
        self.assertIsNone(app._anim_after_id)
        self.assertTrue(app.dirty)
        app._on_discard()
        self.assertFalse(app.dirty)
        self.assertEqual(app.state, saved)
        self.assertEqual(app._hex_var.get(), "#FF8A3D")
        self.assertTrue(app._is_animating(), "discarding to an animated baseline must restart preview")
        self.assertIsNotNone(app._anim_after_id)
        self.assertIn("Restored", app._toast["text"])
        self.assertEqual(app._find_hit(1080, (SAVE_RECT[1] + SAVE_RECT[3]) / 2), ("save", False))
        app._on_save()
        self.assertFalse(app.saving, "there is nothing to save after a discard")
        app._on_discard()
        self.assertEqual(app.state, saved)

    def test_picking_a_pattern_when_dark_restores_visible_brightness(self):
        app, service = self.make_demo()
        app._set_slider_from_x("brightness", 52)
        self.assertEqual(app.state.brightness, 0)
        self.assertFalse(app._is_animating())
        app._on_pattern(8)
        self.assertEqual(app.state.brightness, 192)
        self.assertEqual(app.state.effect, 8)
        self.assertTrue(app._is_animating())

    def test_saved_perkey_mix_is_a_selectable_pattern_library_entry(self):
        app, _service = self.make_demo()
        self.assertTrue(app._custom_mix_available())
        texts = self.canvas_texts(app)
        self.assertIn("Saved per-key mix", texts)
        self.assertIn("05  /  21", texts)

        row = perkey.PERKEY_EFFECT % PATTERN_ROWS
        col = perkey.PERKEY_EFFECT // PATTERN_ROWS
        position = (ROW_X[col] + 80, ROW_TOP + ROW_PITCH * row + 12)
        self.assertEqual(app._find_hit(*position), ("pattern:20", True))
        app._on_press(SimpleNamespace(x=position[0], y=position[1]))
        self.assertEqual(app.state.effect, perkey.PERKEY_EFFECT)
        self.assertFalse(app._is_animating())
        self.assertIn("PER-KEY  ·  SAVED MIX", self.canvas_texts(app))
        self.assertTrue(pump_until(
            self.root,
            lambda: app._flush_after_id is None and not app._pending_fields,
        ))
        app._on_save()
        self.assertTrue(app.saving)
        self.assertTrue(pump_until(self.root, lambda: not app.saving and app._toast is not None))
        self.assertFalse(app.dirty)
        self.assertEqual(app._baseline.effect, perkey.PERKEY_EFFECT)

        # Leaving the saved mix returns to a normal firmware effect.
        app._on_pattern(1)
        self.assertEqual(app.state.effect, 1)
        self.assertTrue(pump_until(
            self.root,
            lambda: app._flush_after_id is None and not app._pending_fields,
        ))

class StubUiTests(TkTestCase):
    def make_stub(self):
        self.service = StubService()
        self.app = LightStudioApp(self.root, self.service)
        self.app.start()
        return self.app, self.service

    def test_disconnected_receiver_overlay_and_disabled_controls(self):
        app, service = self.make_stub()
        self.assertTrue(service.started)
        self.assertTrue(pump_until(self.root, lambda: app.mode == "scanning"))
        service.push(type="status", mode="disconnected", reason="no_device", detail="",
                     receiver_present=True, battery=87)
        self.assertTrue(pump_until(self.root, lambda: app.mode == "disconnected"))
        self.assertEqual(app._status_appearance()[0], "2.4G RECEIVER  ·  BATTERY 87%")
        self.assertEqual(app.hex_entry.cget("state"), "disabled")
        self.assertIsNone(app._anim_after_id)
        app._set_hover(None, False)
        pattern_hit = (460, ROW_TOP + ROW_PITCH * 5 + 10)
        self.assertEqual(app._find_hit(*pattern_hit), ("pattern:5", False))
        self.assertEqual(app._find_hit(SAVE_RECT[0] + 20, SAVE_RECT[1] + 10), ("save", False))
        self.assertIn("Connect USB-C and switch the keyboard to wired mode to customize.",
                      app._footer_message(True)[0])
        before = app.state.copy()
        app._on_press(SimpleNamespace(x=pattern_hit[0], y=pattern_hit[1]))
        self.assertEqual(app.state, before)
        self.assertIn("Plug in via USB-C", app._toast["text"])
        texts = " ".join(self.canvas_texts(app))
        self.assertIn("Connect via USB-C to customize", texts)
        self.assertIn("battery 87%", texts)
        self.assertIn("read-only", texts)
        self.assertIn("switch the keyboard to wired mode", texts)
        rescan = rescan_center(app)
        self.assertEqual(app._find_hit(*rescan), ("rescan", True))
        app._on_press(SimpleNamespace(x=rescan[0], y=rescan[1]))
        self.assertEqual(service.rescans, 1)
        self.assertIn("Looking for the keyboard again", app._toast["text"])

    def test_connected_transitions_commands_save_and_external_state(self):
        app, service = self.make_stub()
        state = {"brightness": 160, "effect": 5, "speed": 140, "hue": 30, "saturation": 230}
        service.push(type="status", mode="connected", state=state, protocol="0x000C",
                     demo=False, receiver_present=False, battery=None)
        self.assertTrue(pump_until(self.root, lambda: app.mode == "connected"))
        self.assertEqual(app.state.as_dict(), state)
        self.assertEqual(app._baseline, app.state)
        self.assertFalse(app.dirty)
        self.assertEqual(app.hex_entry.cget("state"), "normal")
        self.assertIn("CONNECTED  ·  WIRED USB  ·  VIA 0x000C", app._status_appearance()[0])
        self.assertTrue(app._is_animating())
        self.assertIsNotNone(app._anim_after_id)
        self.assertIn("Connected. Pick a pattern", " ".join(self.canvas_texts(app)))
        self.assertEqual(app._find_hit(1080, SAVE_RECT[1] + 10), ("save", False))

        app._on_pattern(1)
        self.assertTrue(app.dirty)
        self.assertIsNone(app._anim_after_id)
        self.assertTrue(pump_until(self.root, lambda: any(r[1] == "effect" and r[2] == 1 for r in service.requests)))
        self.assertIn("Live changes stay", " ".join(self.canvas_texts(app)))
        self.assertTrue(app._find_hit(1080, SAVE_RECT[1] + 10)[1])
        app._on_save()
        self.assertTrue(app.saving)
        self.assertEqual(service.saved, 1)
        service.push(type="saved", demo=False)
        self.assertTrue(pump_until(self.root, lambda: not app.saving and app._toast is not None))
        self.assertFalse(app.dirty)
        self.assertEqual(app._baseline, app.state)
        self.assertIn("Saved to keyboard", app._toast["text"])

        # An external change while clean becomes the new baseline.
        state2 = dict(state, effect=11, brightness=80)
        service.push(type="status", mode="connected", state=state2, protocol="0x000C",
                     demo=False, receiver_present=False, battery=None)
        self.assertTrue(pump_until(self.root, lambda: app.state.effect == 11))
        self.assertFalse(app.dirty)
        self.assertEqual(app._baseline, app.state)
        self.assertTrue(app._is_animating())
        self.assertIsNotNone(app._anim_after_id)

    def test_saved_mix_entry_is_hidden_on_stock_firmware(self):
        app, service = self.make_stub()
        state = {"brightness": 180, "effect": 3, "speed": 120, "hue": 20, "saturation": 220}
        service.push(type="status", mode="connected", state=state, protocol="0x000C",
                     demo=False, receiver_present=False, battery=None, perkey_capable=False)
        self.assertTrue(pump_until(self.root, lambda: app.mode == "connected"))
        texts = self.canvas_texts(app)
        self.assertNotIn("Saved per-key mix", texts)
        self.assertIn("03  /  20", texts)
        position = (ROW_X[2] + 80, ROW_TOP + ROW_PITCH * 6 + 12)
        self.assertEqual(app._find_hit(*position), (None, False))
        before = app.state.copy()
        app._on_pattern(perkey.PERKEY_EFFECT)
        self.assertEqual(app.state, before)
        self.assertIn("optional hybrid firmware", app._toast["text"])
        self.assertNotIn(("set", "effect", perkey.PERKEY_EFFECT), service.requests)

    def test_error_overlays_and_rescan_controls(self):
        app, service = self.make_stub()
        service.push(type="status", mode="error", reason="hid_unavailable", detail="missing",
                     receiver_present=False, battery=None)
        self.assertTrue(pump_until(self.root, lambda: app.mode == "error"))
        self.assertEqual(app._status_appearance()[0], "HID DRIVER MISSING")
        texts = " ".join(self.canvas_texts(app))
        self.assertIn("HID support isn’t installed", texts)
        self.assertIn("pip install -r requirements.txt", texts)
        self.assertEqual(app._find_hit(*rescan_center(app)), ("rescan", True))
        app._on_rescan()
        self.assertEqual(service.rescans, 1)

    def test_cable_in_24g_mode_gets_specific_guidance_not_a_broken_interface_error(self):
        app, service = self.make_stub()
        app.state = app.state.copy()
        before = app.state.copy()
        service.push(type="status", mode="error", reason="wired_inactive",
                     detail="handshake timed out", receiver_present=True, battery=87)
        self.assertTrue(pump_until(self.root, lambda: app.mode == "error"))
        self.assertEqual(app.reason, "wired_inactive")
        self.assertEqual(app._status_appearance()[0], "WIRED MODE NEEDED  ·  BATTERY 87%")
        texts = " ".join(self.canvas_texts(app))
        self.assertIn("Switch the keyboard to wired mode", texts)
        self.assertIn("still using its 2.4G receiver", texts)
        self.assertIn("Fn shortcut", texts)
        self.assertIn("still in 2.4G mode", texts)
        self.assertNotIn("The lighting interface didn’t answer", texts)
        self.assertEqual(app.state, before)
        self.assertEqual(app._find_hit(*rescan_center(app)), ("rescan", True))
        app._on_rescan()
        self.assertEqual(service.rescans, 1)

        service.push(type="status", mode="error", reason="enumeration_failed", detail="USB service down",
                     receiver_present=False, battery=None)
        self.assertTrue(pump_until(self.root, lambda: app.reason == "enumeration_failed"))
        texts = " ".join(self.canvas_texts(app))
        self.assertIn("USB CHECK FAILED", texts)
        self.assertIn("Windows couldn’t inspect your USB devices", texts)
        self.assertIn("USB service down", texts)

        service.push(type="status", mode="error", reason="handshake_failed", detail="timeout",
                     receiver_present=False, battery=None)
        self.assertTrue(pump_until(self.root, lambda: app.reason == "handshake_failed"))
        texts = " ".join(self.canvas_texts(app))
        self.assertIn("The lighting interface didn’t answer", texts)
        self.assertIn("Close VIA or other keyboard software", texts)


if __name__ == "__main__":
    unittest.main()
