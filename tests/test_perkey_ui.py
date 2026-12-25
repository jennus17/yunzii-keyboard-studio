"""End-to-end UI checks for the per-key colour editor in demo mode."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from tests import test_ui as ui_helpers
from yunzii_light import perkey, perkey_ui
from yunzii_light.colorutil import hsv_to_rgb, palette_hsv, state_hex
from yunzii_light.constants import PALETTE


def canvas_texts(widget):
    canvas = widget.canvas
    return [
        canvas.itemcget(item, "text")
        for item in canvas.find_all()
        if canvas.type(item) == "text"
    ]


class PerkeyDialogTests(ui_helpers.TkTestCase):
    def open_dialog(self):
        self.app.open_perkey_dialog()
        self.root.update()
        dialog = self.app._perkey_dialog
        self.assertIsNotNone(dialog)
        self.assertTrue(ui_helpers.pump_until(
            self.root,
            lambda: (dialog._loaded or not dialog._available) and not dialog._busy,
            timeout=4.0,
        ))
        return dialog

    def test_header_fits_and_demo_editor_has_a_live_hybrid_preview(self):
        app, _service = self.make_demo()
        actions = [row[4] for row in app._hit_header]
        self.assertEqual(actions, ["perkey", "lcd", "shortcuts", "settings"])
        self.assertLess(max(row[3] for row in app._hit_header), 850)

        dialog = self.open_dialog()
        self.assertTrue(dialog._available)
        self.assertFalse(dialog._busy)
        self.assertFalse(dialog.dirty)
        self.assertEqual(len(dialog.saved), perkey.LED_COUNT)
        self.assertEqual(len(dialog.draft), perkey.LED_COUNT)
        self.assertIn("save", dialog.hit_boxes)
        self.assertIn("preset:0", dialog.hit_boxes)
        self.assertIn("palette:0", dialog.hit_boxes)
        texts = canvas_texts(dialog)
        self.assertIn("HYBRID FIRMWARE  ·  85 LEDS", texts)
        self.assertIn(
            "Give every key its own color. Your keycaps and shortcuts stay untouched.",
            texts,
        )
        self.assertIn("81 KEYS  ·  85 LEDS", texts)
        # The on-screen hex field is a real dark Entry, not a painted white box.
        self.assertEqual(dialog.hex_entry.cget("background"), "#0A111B")

    def test_editing_is_a_draft_and_save_writes_the_keyboard(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        original = tuple(app._perkey_colors)
        dialog.select_key(30)
        dialog._hex_var.set("#FF0000")
        dialog._apply_hex_event()
        selected = perkey.key_color(dialog.draft, 30)
        self.assertGreater(selected[2], 240)
        self.assertLessEqual(selected[0], 3)
        self.assertTrue(dialog.dirty)
        self.assertEqual(tuple(app._perkey_colors), original)

        dialog._discard()
        self.assertFalse(dialog.dirty)
        self.assertEqual(tuple(dialog.draft), original)

        wanted = tuple(perkey.preset_colors("Sunset"))
        dialog._choose_preset(1)
        self.assertTrue(dialog.dirty)
        self.assertEqual(tuple(app._perkey_colors), original)
        dialog._save()
        self.assertTrue(ui_helpers.pump_until(
            self.root,
            lambda: app.state.effect == perkey.PERKEY_EFFECT
            and app._perkey_colors == wanted
            and not app.perkey_busy
            and not dialog._busy,
            timeout=5.0,
        ))
        self.assertFalse(dialog.dirty)
        self.assertEqual(tuple(dialog.saved), wanted)
        self.assertEqual(tuple(app._perkey_colors), wanted)
        self.assertIn("Saved to the keyboard", dialog._message)
        self.assertNotIn("Unsaved edits", dialog._status_line(True)[0])

        # Switching to an ordinary pattern works and keeps the saved per-key
        # colours on the keyboard for the next visit to this window.
        app._on_pattern(1)
        self.assertTrue(ui_helpers.pump_until(
            self.root, lambda: app.state.effect == 1 and app._flush_after_id is None,
            timeout=4.0,
        ))
        dialog._close_requested()
        self.root.update()
        self.assertIsNone(app._perkey_dialog)
        again = self.open_dialog()
        self.assertEqual(tuple(again.saved), wanted)

    def test_stock_firmware_is_read_only_and_explains_the_upgrade(self):
        app, service = self.make_demo()
        app._perkey_available = False
        app._perkey_colors = None
        app._perkey_busy = False
        dialog = self.open_dialog()
        self.assertFalse(dialog._available)
        self.assertFalse(dialog._can_edit())
        texts = canvas_texts(dialog)
        self.assertIn("STOCK FIRMWARE  ·  READ ONLY", texts)
        self.assertIn("HYBRID FIRMWARE REQUIRED", texts)
        self.assertIn("This tool does not edit keycaps or shortcuts.", texts)
        self.assertNotIn("reload", dialog.hit_boxes)
        dialog._choose_preset(0)
        dialog._save()
        self.assertEqual(tuple(dialog.draft), tuple(dialog.saved))
        self.assertIsNone(app._perkey_colors)
        self.assertIn("Install the hybrid firmware", dialog._message)

    def test_clear_key_only_changes_the_selected_key_draft(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        before = dialog.draft
        dialog.select_key(30)
        dialog._clear_key()
        self.assertEqual(perkey.key_color(dialog.draft, 30), (0, 0, 0))
        self.assertEqual(dialog.draft[0], before[0])
        self.assertTrue(dialog.dirty)
        self.assertEqual(tuple(app._perkey_colors), tuple(dialog.saved))
        dialog._discard()
        self.assertEqual(dialog.draft, before)

    @staticmethod
    def key_point(dialog, index):
        x1, y1, x2, y2 = dialog.key_box(index)
        return SimpleNamespace(x=(x1 + x2) / 2, y=(y1 + y2) / 2)

    def test_paint_tool_changes_the_brush_and_drag_paints_a_stroke_as_a_draft(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        before = dialog.draft
        service_before = tuple(app._perkey_colors)
        self.assertIn("tool:select", dialog.hit_boxes)
        self.assertIn("tool:paint", dialog.hit_boxes)
        self.assertIn("fill_all", dialog.hit_boxes)
        self.assertTrue(dialog.set_tool("paint"))
        self.assertEqual(dialog.tool, "paint")
        self.assertFalse(dialog.set_tool("spray"))
        self._texts = canvas_texts(dialog)
        self.assertIn("PAINT BRUSH", self._texts)
        self.assertIn("Enter to set brush", self._texts)
        self.assertIn("Painting: click a key or drag across keys. Pick a palette color to change the brush.", self._texts)

        # Choosing a colour in Paint mode changes the brush, not the selected key.
        dialog._activate("palette:2")  # lemon
        hue, saturation = palette_hsv(PALETTE[2])
        expected = (hue, saturation, 245)
        self.assertEqual(dialog._brush, expected)
        self.assertEqual(dialog.draft, before)
        self.assertFalse(dialog.dirty)
        self.assertEqual(dialog.hex_entry.get(), state_hex(*expected))
        self.assertIn("Lemon is now your brush", " ".join(canvas_texts(dialog)))

        # Moving without a held button is not a stroke.
        dialog._on_drag(self.key_point(dialog, 29))
        self.assertEqual(dialog.draft, before)

        keys = [29, 30, 31]  # Q, W, E
        dialog._on_press(self.key_point(dialog, keys[0]))
        dialog._on_drag(self.key_point(dialog, keys[1]))
        dialog._on_drag(self.key_point(dialog, keys[1]))  # same key again: harmless
        dialog._on_drag(self.key_point(dialog, keys[2]))
        dialog._on_release(self.key_point(dialog, keys[2]))
        for index in keys:
            self.assertEqual(perkey.key_color(dialog.draft, index), expected)
        self.assertEqual(perkey.key_color(dialog.draft, 32), perkey.key_color(before, 32))
        self.assertTrue(dialog.dirty)
        self.assertEqual(dialog.tool, "paint")
        self.assertEqual(tuple(app._perkey_colors), service_before)

        # Releasing ends the stroke: another hover does not paint.
        dialog._on_drag(self.key_point(dialog, 32))
        self.assertEqual(perkey.key_color(dialog.draft, 32), perkey.key_color(before, 32))
        dialog._discard()
        self.assertEqual(dialog.draft, before)
        self.assertFalse(dialog.dirty)

    def test_fast_drag_interpolates_between_events_and_paints_every_crossed_key(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        before = dialog.draft
        self.assertTrue(dialog.set_tool("paint"))
        brush = dialog._brush
        # A single large pointer jump across the Q–P row. Tk/Windows may
        # deliver only the endpoints during a quick drag.
        dialog._on_press(self.key_point(dialog, 29))  # Q
        dialog._on_drag(self.key_point(dialog, 38))   # P
        dialog._on_release(self.key_point(dialog, 38))
        for index in range(29, 39):
            self.assertEqual(perkey.key_color(dialog.draft, index), brush)
        for index in (28, 39, 0, 80):
            self.assertEqual(perkey.key_color(dialog.draft, index),
                             perkey.key_color(before, index))
        self.assertEqual(tuple(app._perkey_colors), tuple(dialog.saved))
        dialog._discard()

    def test_click_in_gap_or_on_outer_margin_does_not_select_a_neighbour(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        dialog.select_key(5)
        x1, y1, x2, y2 = dialog.key_box(29)  # Q
        # This point belonged to Q's old layout cell outside the painted cap.
        dialog._on_press(SimpleNamespace(x=x1 - 1, y=(y1 + y2) / 2))
        dialog._on_release(None)
        self.assertEqual(dialog.selected_key, 5)
        # The centre of the visible cap still selects Q.
        dialog._on_press(self.key_point(dialog, 29))
        dialog._on_release(None)
        self.assertEqual(dialog.selected_key, 29)

    def test_hex_in_paint_mode_sets_only_the_brush(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        before = dialog.draft
        self.assertTrue(dialog.set_tool("paint"))
        dialog._hex_var.set("#FF0000")
        dialog._apply_hex_event()
        self.assertEqual(dialog.draft, before)
        self.assertFalse(dialog.dirty)
        self.assertEqual(hsv_to_rgb(*dialog._brush), (255, 0, 0))
        self.assertEqual(dialog.hex_entry.get(), "#FF0000")
        self.assertIn("Brush updated", dialog._message)

        dialog._hex_var.set("not a color")
        dialog._apply_hex_event()
        self.assertEqual(dialog.draft, before)
        self.assertEqual(dialog._hex_error, "Use a hex color like #FF8A3D.")

        dialog._hex_var.set("#FF0000")
        dialog._apply_hex_event()
        dialog._on_press(self.key_point(dialog, 14))  # the 1 key
        dialog._on_release(self.key_point(dialog, 14))
        self.assertEqual(hsv_to_rgb(*perkey.key_color(dialog.draft, 14)), (255, 0, 0))
        self.assertTrue(dialog.dirty)

    def test_fill_all_uses_brush_and_clear_brush_turns_every_key_off(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        before = dialog.draft
        self.assertTrue(dialog.set_tool("paint"))
        dialog._activate("palette:7")  # orchid
        hue, saturation = palette_hsv(PALETTE[7])
        expected = (hue, saturation, 245)
        self.assertEqual(dialog.draft, before)  # picking the brush alone changes nothing
        dialog._activate("fill_all")
        self.assertTrue(dialog.dirty)
        for index in range(len(perkey.KEYS)):
            self.assertEqual(perkey.key_color(dialog.draft, index), expected)
            for led in perkey.KEY_LED_INDICES[index]:
                self.assertEqual(dialog.draft[led], expected)
        for led in perkey.AUXILIARY_LEDS:
            self.assertEqual(dialog.draft[led], before[led])
        self.assertIn("Filled all 81 keys with " + state_hex(*expected), dialog._message)
        self.assertEqual(tuple(app._perkey_colors), tuple(dialog.saved))

        # Clear this key acts as an eraser; Fill all keys then turns everything off.
        dialog.select_key(5)
        dialog._activate("clear_key")
        self.assertEqual(dialog._brush, (0, 0, 0))
        dialog._activate("fill_all")
        self.assertEqual(tuple(dialog.draft), tuple(perkey.blank_colors()))
        self.assertTrue(dialog.dirty)
        self.assertIn("off", dialog._message)

    def test_twelve_presets_fit_in_two_rows_and_apply_as_one_draft(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        texts = canvas_texts(dialog)
        self.assertEqual(len(perkey.PRESET_NAMES), 12)
        boxes = []
        for index, name in enumerate(perkey.PRESET_NAMES):
            self.assertIn(f"preset:{index}", dialog.hit_boxes)
            self.assertIn(name, texts)
            box = dialog.hit_boxes[f"preset:{index}"]
            boxes.append(box)
            self.assertGreaterEqual(box[0], 20)
            self.assertLessEqual(box[2], 1020)
            self.assertLessEqual(box[3], 800)
        for index, a in enumerate(boxes):
            for b in boxes[index + 1:]:
                overlap = a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
                self.assertFalse(overlap)
        dialog._activate("preset:11")
        self.assertEqual(tuple(dialog.draft), tuple(perkey.preset_colors("Frost")))
        self.assertTrue(dialog.dirty)
        self.assertIn("Frost", dialog._message)
        self.assertIn("save", dialog.hit_boxes)

    def test_hue_and_saturation_sliders_adjust_only_the_selected_key(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        dialog.select_key(29)  # Q
        before = dialog.draft
        start = perkey.key_color(before, 29)
        saved_before = tuple(app._perkey_colors)
        self.assertIn("hue", dialog.hit_boxes)
        self.assertIn("saturation", dialog.hit_boxes)
        texts = canvas_texts(dialog)
        self.assertIn("HUE", texts)
        self.assertIn("SATURATION", texts)
        self.assertIn(f"{int(round(start[0] * 360 / 256))}°", texts)
        self.assertIn(f"{int(round(start[1] * 100 / 255))}%", texts)
        self.assertFalse(dialog.set_hue(-1))
        self.assertFalse(dialog.set_saturation(256))
        self.assertFalse(dialog.set_hue(True))  # bools are not byte values

        hx1, hy1, hx2, hy2 = dialog.hit_boxes["hue"]
        sx1, sy1, sx2, sy2 = dialog.hit_boxes["saturation"]
        self.assertLessEqual(hy2, sy1)  # separate, easy-to-hit rows
        self.assertLessEqual(sy2, dialog.hit_boxes["palette:0"][1])
        def slider_x(value):
            return perkey_ui.HS_X0 + (perkey_ui.HS_X1 - perkey_ui.HS_X0) * (value / 255)

        hue_x = slider_x(64)
        dialog._on_press(SimpleNamespace(x=hue_x, y=(hy1 + hy2) / 2))
        self.assertEqual(dialog._slider_drag, "hue")
        dialog._on_release(None)
        self.assertIsNone(dialog._slider_drag)
        changed = perkey.key_color(dialog.draft, 29)
        self.assertEqual(changed, (64, start[1], start[2]))
        for index in range(len(perkey.KEYS)):
            if index != 29:
                self.assertEqual(perkey.key_color(dialog.draft, index),
                                 perkey.key_color(before, index))
        self.assertTrue(dialog.dirty)
        self.assertEqual(tuple(app._perkey_colors), saved_before)
        self.assertEqual(dialog.hex_entry.get(), state_hex(*changed))

        # Drag the saturation thumb across its track; hue and brightness stay put.
        sat_x = slider_x(102)
        dialog._on_press(SimpleNamespace(x=sat_x, y=(sy1 + sy2) / 2))
        dialog._on_drag(SimpleNamespace(x=slider_x(160), y=(sy1 + sy2) / 2))
        dialog._on_release(None)
        dragged = perkey.key_color(dialog.draft, 29)
        self.assertEqual(dragged[0], 64)
        self.assertEqual(dragged[1], 160)
        self.assertEqual(dragged[2], start[2])
        self.assertNotEqual(changed, dragged)

        # A key that was turned off has no visible saturation yet. Moving hue
        # still gives immediate feedback instead of a silent all-black change.
        dialog.select_key(5)
        dialog._activate("clear_key")
        self.assertTrue(dialog.set_hue(100))
        self.assertEqual(perkey.key_color(dialog.draft, 5), (100, 255, 245))
        dialog._discard()
        self.assertEqual(dialog.draft, before)

    def test_paint_mode_hue_and_saturation_edit_only_the_brush(self):
        app, service = self.make_demo()
        dialog = self.open_dialog()
        before = dialog.draft
        self.assertTrue(dialog.set_tool("paint"))
        dialog._activate("palette:3")  # Lagoon
        original = dialog._brush
        self.assertTrue(dialog.set_hue(200))
        self.assertEqual(dialog._brush, (200, original[1], original[2]))
        self.assertEqual(dialog.draft, before)
        self.assertFalse(dialog.dirty)
        self.assertEqual(dialog.hex_entry.get(), state_hex(*dialog._brush))
        self.assertIn("Brush updated", dialog._message)
        self.assertTrue(dialog.set_saturation(80))
        self.assertEqual(dialog._brush, (200, 80, original[2]))
        self.assertEqual(dialog.draft, before)
        texts = canvas_texts(dialog)
        self.assertIn("PAINT BRUSH", texts)
        self.assertIn(f"{int(round(200 * 360 / 256))}°", texts)
        self.assertIn(f"{int(round(80 * 100 / 255))}%", texts)

    def test_stock_firmware_disables_paint_fill_and_the_new_tools(self):
        app, service = self.make_demo()
        app._perkey_available = False
        app._perkey_colors = None
        app._perkey_busy = False
        dialog = self.open_dialog()
        self.assertFalse(dialog.set_tool("paint"))
        self.assertEqual(dialog.tool, "select")
        for action in ("fill_all", "tool:select", "tool:paint", "preset:11", "hue", "saturation"):
            self.assertNotIn(action, dialog.hit_boxes)
        before = dialog.draft
        dialog._activate("fill_all")
        self.assertEqual(dialog.draft, before)
        self.assertFalse(dialog.set_hue(50))
        self.assertFalse(dialog.set_saturation(50))


if __name__ == "__main__":
    unittest.main()
