"""Regression tests for the local LCD picture and GIF workbench."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tests import test_ui as ui_helpers
from tests.test_features_ui import FeatureUiTests
from yunzii_light import lcd_image, lcd_protocol, lcd_ui
from yunzii_light.settings import AppSettings


def make_picture(path: Path, size=(320, 240)):
    width, height = size
    image = Image.new("RGB", size)
    pixels = image.load()
    for y in range(height):
        for x in range(width):
            pixels[x, y] = (x * 255 // max(1, width - 1), y * 255 // max(1, height - 1), 96)
    image.save(path, format="PNG")
    return path


def make_animation(path: Path):
    colors = [(50, 190, 120), (220, 80, 90), (50, 130, 230), (240, 170, 50)]
    frames = [Image.new("RGB", (96, 64), color) for color in colors]
    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        duration=[100, 200, 300, 100],
        loop=0,
        disposal=2,
    )
    return path


def canvas_texts(dialog) -> list[str]:
    canvas = dialog.canvas
    return [
        str(canvas.itemcget(item, "text"))
        for item in canvas.find_all()
        if canvas.type(item) == "text"
    ]


class LcdWorkbenchImageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tmp = Path(self.temp.name)
        self.picture_path = make_picture(self.tmp / "gradient.png")
        self.animation_path = make_animation(self.tmp / "steps.gif")

    def test_brightness_gamma_are_bounded_and_keep_white_and_black(self):
        source = Image.new("RGB", (160, 96), (128, 128, 128))
        neutral = lcd_image.adjust_rgb(source)
        self.assertEqual(neutral.getpixel((20, 20)), (128, 128, 128))
        brighter = lcd_image.adjust_rgb(source, brightness=50)
        self.assertGreater(brighter.getpixel((20, 20))[0], 150)
        self.assertEqual(brighter.getpixel((20, 20)), (brighter.getpixel((20, 20))[0],) * 3)
        self.assertEqual(lcd_image.adjust_rgb(source, brightness=-100).getpixel((20, 20)), (0, 0, 0))
        white = Image.new("RGB", (160, 96), (255, 255, 255))
        self.assertEqual(lcd_image.adjust_rgb(white, brightness=100).getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(lcd_image.adjust_rgb(Image.new("RGB", (160, 96), (0, 0, 0)), gamma=2).getpixel((0, 0)), (0, 0, 0))
        lifted = lcd_image.adjust_rgb(source, gamma=1.75)
        self.assertGreater(lifted.getpixel((20, 20))[0], 140)
        self.assertLess(lcd_image.adjust_rgb(source, gamma=0.6).getpixel((20, 20))[0], 120)

    def test_bad_adjustments_are_rejected_with_image_problem(self):
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.fit_image(Image.new("RGB", (160, 96)), brightness=101)
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.fit_image(Image.new("RGB", (160, 96)), gamma=0.4)
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.fit_image(Image.new("RGB", (160, 96)), zoom=3.1)
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.fit_image(Image.new("RGB", (160, 96)), focus_x=1.1)

    def test_zoom_pan_and_color_change_the_lcd_copy_not_the_source(self):
        original = self.picture_path.read_bytes()
        neutral = lcd_image.load_picture(self.picture_path, fit="fit")
        self.assertEqual(neutral.image.size, (160, 96))
        self.assertEqual(len(neutral.pixels), lcd_image.LCD_FRAME_BYTES)
        self.assertEqual(neutral.image.tobytes(), neutral.compare_image.tobytes())
        self.assertEqual(self.picture_path.read_bytes(), original)

        centered = lcd_image.load_picture(self.picture_path, fit="crop", zoom=1.5)
        self.assertEqual(centered.image.size, (160, 96))
        self.assertEqual(centered.compare_image.size, (160, 96))
        self.assertNotEqual(centered.image.tobytes(), neutral.image.tobytes())
        self.assertEqual(centered.compare_image.tobytes(),
                         lcd_image.load_picture(self.picture_path, fit="crop", zoom=1.5).compare_image.tobytes())

        left = lcd_image.load_picture(
            self.picture_path, fit="crop", zoom=1.5, focus_x=0.0, focus_y=0.4
        )
        right = lcd_image.load_picture(
            self.picture_path, fit="crop", zoom=1.5, focus_x=1.0, focus_y=0.4
        )
        self.assertNotEqual(left.image.tobytes(), right.image.tobytes())

        adjusted = lcd_image.load_picture(
            self.picture_path, fit="crop", zoom=1.5, brightness=50, gamma=1.75
        )
        self.assertEqual(adjusted.image.size, (160, 96))
        self.assertNotEqual(adjusted.image.tobytes(), centered.image.tobytes())
        self.assertEqual(adjusted.compare_image.tobytes(), centered.image.tobytes())
        self.assertEqual(adjusted.brightness, 50)
        self.assertEqual(adjusted.gamma, 1.75)
        self.assertEqual(self.picture_path.read_bytes(), original)

    def test_source_timing_repeats_frames_without_changing_source_or_duration(self):
        uniform = lcd_image.load_animation(
            self.animation_path, timing="uniform", fps=12, max_frames=48
        )
        self.assertEqual(uniform.source_frames, 4)
        self.assertEqual(uniform.source_durations_ms, (100, 200, 300, 100))
        self.assertEqual(uniform.frame_indices, (0, 1, 2, 3))
        self.assertEqual(uniform.fps, 12)
        self.assertEqual(uniform.playback_duration_ms, round(4 * 1000 / 12))
        self.assertEqual(len(uniform.pixels), 4)
        self.assertEqual(len(uniform.frames), 4)

        natural = lcd_image.load_animation(
            self.animation_path, timing="source", max_frames=48
        )
        self.assertEqual(natural.fps, 60)
        self.assertEqual(natural.frame_indices, (0,) * 6 + (1,) * 12 + (2,) * 18 + (3,) * 6)
        self.assertEqual(natural.playback_duration_ms, natural.duration_ms)
        self.assertEqual(natural.duration_ms, 700)
        self.assertEqual(len(natural.pixels), 42)
        self.assertEqual(len(natural.frame_delays_ms), 42)
        self.assertEqual(set(natural.frame_delays_ms), {17})
        self.assertEqual(natural.compare_frames[0].tobytes(), uniform.compare_frames[0].tobytes())

    def test_trimmed_source_mode_keeps_delays_for_only_selected_frames(self):
        trimmed = lcd_image.load_animation(
            self.animation_path, timing="source", start_frame=1, end_frame=2, max_frames=48
        )
        self.assertEqual(trimmed.trim_start, 1)
        self.assertEqual(trimmed.trim_end, 2)
        self.assertEqual(trimmed.source_frames, 4)
        self.assertEqual(trimmed.source_durations_ms, (100, 200, 300, 100))
        self.assertEqual(trimmed.duration_ms, 500)
        self.assertEqual(trimmed.fps, 60)
        self.assertEqual(trimmed.frame_indices, (1,) * 12 + (2,) * 18)
        self.assertEqual(trimmed.playback_duration_ms, 500)
        self.assertNotIn(0, trimmed.frame_indices)
        self.assertNotIn(3, trimmed.frame_indices)
        self.assertNotEqual(trimmed.frames[0].tobytes(), trimmed.frames[-1].tobytes())

    def test_uniform_sampling_and_validation(self):
        sampled = lcd_image.load_animation(
            self.animation_path, timing="uniform", max_frames=2
        )
        self.assertEqual(len(sampled.frames), 2)
        self.assertEqual(sampled.frame_indices, (0, 3))
        self.assertEqual(sampled.playback_duration_ms, round(2 * 1000 / sampled.fps))
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.load_animation(self.animation_path, start_frame=2, end_frame=1)
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.load_animation(self.animation_path, start_frame=-1)
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.load_animation(self.animation_path, timing="mystery")
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.load_animation(self.animation_path, fps=61)
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.load_animation(self.animation_path, brightness=200)


class LcdWorkbenchUiTests(ui_helpers.TkTestCase):
    def open_demo(self):
        FeatureUiTests.make_feature_demo(self)
        self.app.open_lcd_dialog()
        dialog = self.app._lcd_dialog
        self.assertIsNotNone(dialog)
        dialog.window.withdraw()
        return dialog

    def wait(self, predicate, timeout=4.0):
        return ui_helpers.pump_until(self.root, predicate, timeout=timeout)

    def test_adjust_sliders_are_debounced_and_recipe_is_reopened(self):
        with tempfile.TemporaryDirectory() as folder:
            path = make_picture(Path(folder) / "mountain.png")
            dialog = self.open_demo()
            self.assertTrue(dialog.load_picture(path))
            neutral = dialog.prepared.image.tobytes()
            self.assertTrue(self.wait(lambda: dialog._persist_after_id is None))
            dialog._tab = "adjust"
            dialog._redraw()
            self.assertIn("brightness", dialog._slider_specs)
            self.assertIn("gamma", dialog._slider_specs)
            self.assertIn("zoom", dialog._slider_specs)
            _, right, *_ = dialog._slider_specs["brightness"]
            dialog._set_slider_from_x("brightness", right)
            self.assertEqual(dialog._brightness, 100)
            self.assertIsNotNone(dialog._edit_after_id)
            # While dragging, the cheap UI updates without decoding the source.
            self.assertEqual(dialog.prepared.image.tobytes(), neutral)
            self.assertTrue(self.wait(lambda: dialog._edit_after_id is None))
            self.assertNotEqual(dialog.prepared.image.tobytes(), neutral)
            self.assertTrue(self.wait(lambda: dialog._persist_after_id is None))
            self.assertTrue(self.store.load().lcd_recent_files)
            self.assertTrue(self.store.load().lcd_recipes)
            # Exercise the actual JSON representation too. Recipe keys are
            # case-normalised; Windows display paths keep their original case.
            round_tripped = AppSettings.from_dict(self.store.load().to_dict())
            self.assertEqual(round_tripped.lcd_recent_files, self.store.load().lcd_recent_files)
            self.assertEqual(round_tripped.lcd_recipes, self.store.load().lcd_recipes)

            dialog.close()
            self.app.open_lcd_dialog()
            reopened = self.app._lcd_dialog
            reopened.window.withdraw()
            self.assertTrue(reopened.load_picture(path))
            self.assertEqual(reopened._brightness, 100)
            self.assertEqual(reopened._focus_x, 0.5)
            self.assertEqual(reopened.prepared.image.tobytes(), dialog.prepared.image.tobytes())
            reopened.close()

    def test_closing_dialog_flushes_recent_file_and_cancels_pending_edit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = make_picture(Path(folder) / "pending.png")
            dialog = self.open_demo()
            self.assertTrue(dialog.load_picture(path))
            dialog._tab = "adjust"
            dialog._redraw()
            _, right, *_ = dialog._slider_specs["brightness"]
            dialog._set_slider_from_x("brightness", right)
            self.assertIsNotNone(dialog._edit_after_id)
            dialog.close()
            self.assertIsNone(dialog._edit_after_id)
            self.assertIsNone(dialog._persist_after_id)
            saved = self.store.load()
            self.assertIn(str(path.resolve()), saved.lcd_recent_files)
            recipe = saved.lcd_recipes[dialog._recipe_key(path)]
            self.assertEqual(recipe["brightness"], 100)

    def test_trim_slider_start_and_end_do_not_cross(self):
        with tempfile.TemporaryDirectory() as folder:
            path = make_animation(Path(folder) / "steps.gif")
            dialog = self.open_demo()
            self.assertTrue(dialog.load_animation(path))
            dialog._tab = "gif"
            dialog._redraw()
            self.assertIn("trim_start", dialog._slider_specs)
            self.assertIn("trim_end", dialog._slider_specs)
            # Both ends begin at 0..3. Moving only the start must not raise a
            # NameError or move the end, and updates are coalesced.
            start1, start2, *_ = dialog._slider_specs["trim_start"]
            dialog._set_slider_from_x("trim_start", start2)
            self.assertIsNotNone(dialog._edit_after_id)
            self.assertTrue(self.wait(lambda: dialog._edit_after_id is None))
            self.assertEqual((dialog._trim_start, dialog._trim_end), (3, 3))
            self.assertEqual(dialog.prepared.frame_indices, (3,))
            self.assertEqual(dialog.prepared.trim_start, 3)
            self.assertEqual(dialog.prepared.trim_end, 3)
            dialog._set_slider_from_x("trim_start", start1)
            self.assertTrue(self.wait(lambda: dialog._edit_after_id is None))
            self.assertEqual((dialog._trim_start, dialog._trim_end), (0, 3))
            self.assertEqual(dialog.prepared.frame_indices, (0, 1, 2, 3))
            dialog._set_slider_from_x("trim_end", start2)
            self.assertTrue(self.wait(lambda: dialog._edit_after_id is None))
            self.assertEqual((dialog._trim_start, dialog._trim_end), (0, 3))
            self.assertTrue(self.wait(lambda: dialog._persist_after_id is None))
            self.assertEqual(self.store.load().lcd_recipes[dialog._recipe_key(path)]["trim_start"], 0)
            dialog.close()

    def test_timing_and_framing_changes_persist_for_gif(self):
        with tempfile.TemporaryDirectory() as folder:
            path = make_animation(Path(folder) / "steps.gif")
            dialog = self.open_demo()
            self.assertTrue(dialog.load_animation(path))
            dialog._tab = "gif"
            dialog._redraw()
            self.assertIn("timing:source", dialog.hit_boxes)
            dialog._set_timing("source")
            self.assertEqual(dialog._timing, "source")
            self.assertEqual(dialog.prepared.fps, 60)
            self.assertEqual(len(dialog.prepared.frames), 42)
            dialog._set_timing("uniform")
            self.assertEqual(dialog._timing, "uniform")
            self.assertNotEqual(len(dialog.prepared.frames), 42)
            dialog._tab = "adjust"
            dialog._redraw()
            _, right, *_ = dialog._slider_specs["zoom"]
            dialog._set_slider_from_x("zoom", right)
            self.assertEqual(dialog._fit, "crop")
            self.assertTrue(self.wait(lambda: dialog._edit_after_id is None))
            self.assertEqual(dialog._zoom, 3.0)
            self.assertTrue(self.wait(lambda: dialog._persist_after_id is None))
            recipe = self.store.load().lcd_recipes[dialog._recipe_key(path)]
            self.assertEqual(recipe["timing"], "uniform")
            self.assertEqual(recipe["zoom"], 3.0)
            self.assertEqual(recipe["fit"], "crop")
            dialog.close()

            self.app.open_lcd_dialog()
            reopened = self.app._lcd_dialog
            reopened.window.withdraw()
            self.assertTrue(reopened.load_animation(path))
            self.assertEqual(reopened._timing, "uniform")
            self.assertEqual(reopened._zoom, 3.0)
            self.assertEqual(reopened._fit, "crop")
            reopened.close()

    def test_recent_files_are_capped_and_missing_entries_are_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [make_picture(Path(folder) / f"picture-{i}.png") for i in range(lcd_ui.RECENT_FILE_LIMIT + 2)]
            dialog = self.open_demo()
            for path in paths:
                self.assertTrue(dialog.load_picture(path))
            self.assertEqual(len(dialog._recent_files()), lcd_ui.RECENT_FILE_LIMIT)
            self.assertEqual(dialog._recent_files()[0], str(paths[-1].resolve()))
            self.assertNotIn(str(paths[0].resolve()), dialog._recent_files())
            self.assertTrue(self.wait(lambda: dialog._persist_after_id is None))
            # A removed recent file is offered as an error, not as a new job.
            paths[-1].unlink()
            self.assertFalse(dialog._open_recent(0))
            self.assertEqual(len(dialog._recent_files()), lcd_ui.RECENT_FILE_LIMIT - 1)
            self.assertIn("no longer available", dialog._message)
            self.assertFalse(self.app.lcd_job_snapshot().get("action"))
            dialog.close()

    def test_transfer_estimate_is_shown_and_follows_the_prepared_source(self):
        with tempfile.TemporaryDirectory() as folder:
            picture = make_picture(Path(folder) / "estimate.png")
            animation = make_animation(Path(folder) / "estimate.gif")
            dialog = self.open_demo()

            self.assertIsNone(dialog._transfer_estimate_seconds())
            self.assertTrue(dialog.load_picture(picture))
            dialog._redraw()
            texts = " ".join(canvas_texts(dialog))
            self.assertIn("Estimated transfer: about 2 seconds", texts)
            self.assertIn("Nothing is sent while you adjust.", texts)
            self.assertAlmostEqual(
                dialog._transfer_estimate_seconds(),
                lcd_protocol.estimate_transfer_seconds(lcd_protocol.tx_picture(dialog.prepared.pixels)),
            )

            self.assertTrue(dialog.load_animation(animation))
            dialog._redraw()
            first = dialog._transfer_estimate_seconds()
            self.assertIsNotNone(first)
            first_text = f"Estimated transfer: about {lcd_ui.format_transfer_estimate(first)}"
            self.assertIn(first_text, " ".join(canvas_texts(dialog)))

            dialog._set_timing("source")
            second = dialog._transfer_estimate_seconds()
            self.assertIsNotNone(second)
            self.assertNotEqual(first, second)
            self.assertIn(
                f"Estimated transfer: about {lcd_ui.format_transfer_estimate(second)}",
                " ".join(canvas_texts(dialog)),
            )
            # The estimate includes the final page switch, just like the job does.
            expected_steps = (
                lcd_protocol.tx_gif(list(dialog.prepared.pixels), dialog._fps)
                + lcd_protocol.tx_page("gif")
            )
            self.assertAlmostEqual(second, lcd_protocol.estimate_transfer_seconds(expected_steps))
            dialog.close()


class LcdTransferEstimateFormatTests(unittest.TestCase):
    def test_estimate_labels_round_up_and_are_never_zero(self):
        self.assertEqual(lcd_ui.format_transfer_estimate(0.01), "1 second")
        self.assertEqual(lcd_ui.format_transfer_estimate(1.434), "2 seconds")
        self.assertEqual(lcd_ui.format_transfer_estimate(19.666), "20 seconds")
        self.assertEqual(lcd_ui.format_transfer_estimate(60), "1 min")
        self.assertEqual(lcd_ui.format_transfer_estimate(109.1), "1 min 50 s")
        self.assertEqual(lcd_ui.format_transfer_estimate(362), "6 min 2 s")


if __name__ == "__main__":
    unittest.main()
