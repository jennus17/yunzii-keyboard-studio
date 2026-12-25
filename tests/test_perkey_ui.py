"""End-to-end UI checks for the per-key colour editor in demo mode."""

from __future__ import annotations

import unittest

from tests import test_ui as ui_helpers
from yunzii_light import perkey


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


if __name__ == "__main__":
    unittest.main()
