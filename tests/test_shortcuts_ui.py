"""End-to-end Tk tests for LCD tab previews and the Fn shortcut editor."""

from __future__ import annotations

from pathlib import Path
import tempfile
from unittest import mock

from PIL import Image

from tests import test_ui as ui_helpers
from tests.test_features_ui import FakeTray, FakeVolume, RecordingStartup
from yunzii_light import shortcuts as shortcut_model
from yunzii_light.app import LightStudioApp
from yunzii_light.service import LightService
from yunzii_light.settings import MemorySettingsStore
from yunzii_light.volume import VolumeReading


def click_hit(dialog, action: str) -> None:
    box = dialog.hit_boxes[action]
    dialog._on_click(mock.Mock(x=(box[0] + box[2]) / 2, y=(box[1] + box[3]) / 2))


def texts(canvas) -> list[str]:
    return [
        canvas.itemcget(item, "text")
        for item in canvas.find_all()
        if canvas.type(item) == "text"
    ]


class DialogTestCase(ui_helpers.TkTestCase):
    def make_studio(self):
        self.store = MemorySettingsStore()
        self.tray = FakeTray(self.noop)
        self.volume = FakeVolume(VolumeReading(63, False))
        self.startup = RecordingStartup(False)
        service = LightService(demo=True, poll_interval=0.04)
        self.app = LightStudioApp(
            self.root,
            service,
            settings_store=self.store,
            tray_factory=lambda _enqueue: self.tray,
            volume_provider=self.volume,
            startup_manager=self.startup,
        )
        self.app.start()
        self.assertTrue(
            ui_helpers.pump_until(self.root, lambda: self.app.mode == "connected"),
            "demo service should connect",
        )

    @staticmethod
    def noop(_action) -> None:
        pass

    def open_shortcuts(self):
        self.app.open_shortcuts_dialog()
        dialog = self.app._shortcuts_dialog
        dialog.window.withdraw()
        self.assertTrue(
            ui_helpers.pump_until(
                self.root,
                lambda: self.app.shortcuts_snapshot() is not None and not self.app.shortcuts_busy,
            ),
            "shortcut layers should load",
        )
        return dialog


class ShortcutDialogTests(DialogTestCase):
    def test_layers_load_and_the_tabs_are_editable(self):
        self.make_studio()
        dialog = self.open_shortcuts()
        snapshot = self.app.shortcuts_snapshot()
        self.assertEqual(set(snapshot), {1, 3})
        self.assertEqual(snapshot[1][(1, 13)], 0x7820)
        self.assertEqual(snapshot[1][(1, 8)], 0x7E17)
        self.assertEqual(snapshot[3][(3, 1)], 0x7E0A)
        self.assertIn("Windows", texts(dialog.canvas))
        self.assertIn("macOS", texts(dialog.canvas))

        click_hit(dialog, "layer:3")
        self.root.update()
        self.assertEqual(dialog.layer, 3)
        self.assertIn("macOS", "\n".join(texts(dialog.canvas)))
        self.assertIn("slot:3:1", dialog.hit_boxes)
        self.assertIn("action:7E0A", dialog.hit_boxes)

    def test_assigning_a_shortcut_saves_and_restore_stock_round_trips(self):
        self.make_studio()
        dialog = self.open_shortcuts()

        click_hit(dialog, "layer:3")
        click_hit(dialog, "slot:3:1")
        click_hit(dialog, "action:7E17")
        self.root.update()
        self.assertTrue(
            ui_helpers.pump_until(self.root, lambda: not self.app.shortcuts_busy),
            "the simulated keyboard should acknowledge the shortcut write",
        )
        self.assertEqual(self.app.shortcuts_snapshot()[3][(3, 1)], 0x7E17)
        self.assertEqual(self.app.shortcuts_job_snapshot()["state"], "done")
        self.assertIn(
            "Shortcut saved",
            "\n".join(texts(dialog.canvas)),
            "the dialog should report the completed write",
        )

        # Restoring the stock map is deliberately a two-click action.
        click_hit(dialog, "restore")
        self.root.update()
        self.assertFalse(self.app.shortcuts_busy, "the first restore click only arms the confirmation")
        self.assertEqual(self.app.shortcuts_snapshot()[3][(3, 1)], 0x7E17)
        click_hit(dialog, "restore")
        self.root.update()
        self.assertTrue(
            ui_helpers.pump_until(self.root, lambda: not self.app.shortcuts_busy),
            "restore stock should finish",
        )
        self.assertEqual(
            self.app.shortcuts_snapshot()[3][(3, 1)],
            shortcut_model.STOCK_LAYERS[3][(3, 1)],
        )
        self.assertEqual(self.app.shortcuts_snapshot()[3][(3, 1)], 0x7E0A)


class LcdPreviewTabTests(DialogTestCase):
    def make_sources(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        picture = folder / "sample.png"
        Image.new("RGB", (320, 240), "#33aa88").save(picture)
        animation = folder / "sample.gif"
        frames = [Image.new("RGB", (160, 96), color) for color in ("red", "blue", "lime")]
        frames[0].save(
            animation,
            save_all=True,
            append_images=frames[1:],
            duration=120,
            loop=0,
        )
        return picture, animation

    def open_lcd(self):
        self.app.open_lcd_dialog()
        dialog = self.app._lcd_dialog
        dialog.window.withdraw()
        self.assertTrue(
            ui_helpers.pump_until(self.root, lambda: not self.app.lcd_busy),
            "the initial LCD read should finish",
        )
        return dialog

    def wait_idle(self, message: str):
        self.assertTrue(
            ui_helpers.pump_until(self.root, lambda: not self.app.lcd_busy),
            message,
        )

    def shown_tags(self, dialog) -> set[str]:
        return {
            tag
            for tag in ("lcd_home_clock", "lcd_photo", "lcd_placeholder")
            if dialog.canvas.find_withtag(tag)
        }

    def test_preview_follows_each_tab_including_after_upload_when_idle(self):
        self.make_studio()
        picture_path, animation_path = self.make_sources()
        dialog = self.open_lcd()

        # Nothing is sent merely by opening the dialog or viewing a tab.
        self.assertEqual(dialog.preview_page, "home")
        self.assertEqual(self.shown_tags(dialog), {"lcd_home_clock"})
        self.assertIsNone(self.app.lcd_current_page())

        click_hit(dialog, "page:picture")
        self.assertEqual(dialog.preview_page, "picture", "the tab switch must be instant")
        self.assertEqual(self.shown_tags(dialog), {"lcd_placeholder"})
        self.wait_idle("picture tab command should finish")
        self.assertEqual(self.app.lcd_current_page(), "picture")
        self.assertEqual(dialog.preview_page, "picture")

        click_hit(dialog, "page:gif")
        self.assertEqual(dialog.preview_page, "gif")
        self.assertEqual(self.shown_tags(dialog), {"lcd_placeholder"})
        self.wait_idle("GIF tab command should finish")
        self.assertEqual(self.app.lcd_current_page(), "gif")

        click_hit(dialog, "page:home")
        self.assertEqual(dialog.preview_page, "home")
        self.assertEqual(self.shown_tags(dialog), {"lcd_home_clock"})
        self.wait_idle("Home tab command should finish")
        self.assertEqual(self.app.lcd_current_page(), "home")

        # The preview of a source is local only. Switching away and back must
        # show the loaded source again without sending anything to the device.
        self.assertTrue(dialog.load_picture(picture_path))
        self.assertEqual(dialog.preview_page, "picture")
        self.assertEqual(self.shown_tags(dialog), {"lcd_photo"})
        click_hit(dialog, "page:home")
        self.assertEqual(self.shown_tags(dialog), {"lcd_home_clock"})
        self.wait_idle("Home after loading a picture should finish")
        click_hit(dialog, "page:picture")
        self.assertEqual(self.shown_tags(dialog), {"lcd_photo"})
        self.wait_idle("Picture preview tab should finish")

        self.assertTrue(dialog.load_animation(animation_path))
        self.assertEqual(dialog.preview_page, "gif")
        self.assertEqual(self.shown_tags(dialog), {"lcd_photo"})
        click_hit(dialog, "page:gif")
        self.assertEqual(self.shown_tags(dialog), {"lcd_photo"})
        self.wait_idle("GIF preview tab should finish")
        click_hit(dialog, "page:picture")
        self.assertEqual(self.shown_tags(dialog), {"lcd_photo"})
        self.wait_idle("Picture preview after loading a GIF should finish")
        click_hit(dialog, "page:home")
        self.assertEqual(self.shown_tags(dialog), {"lcd_home_clock"})
        self.wait_idle("Home after GIF preview should finish")
        self.assertEqual(self.app.lcd_current_page(), "home")
