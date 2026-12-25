import math
import unittest
from unittest.mock import MagicMock

from yunzii_light import art, perkey
from yunzii_light.constants import PATTERNS, LightState


class ArtTests(unittest.TestCase):
    def test_every_effect_returns_valid_colors_and_levels(self):
        positions = ((0.0, 0.0), (3.5, 1.0), (8.25, 3.25), (12.0, 4.2), (16.5, 6.5))
        for effect in range(len(PATTERNS)):
            state = LightState(brightness=213, effect=effect, speed=150, hue=33, saturation=220)
            for x, y in positions:
                for t in (0.0, 0.37, 2.0, 15.4):
                    with self.subTest(effect=effect, x=x, y=y, t=t):
                        rgb, level = art.effect_rgb(state, x, y, t)
                        self.assertEqual(len(rgb), 3)
                        self.assertTrue(all(isinstance(c, int) and 0 <= c <= 255 for c in rgb))
                        self.assertIsInstance(level, float)
                        self.assertTrue(math.isfinite(level))
                        self.assertGreaterEqual(level, 0.0)
                        self.assertLessEqual(level, 1.0)

    def test_off_effect_and_zero_brightness_are_black(self):
        for state in (
            LightState(brightness=255, effect=0, hue=0, saturation=255),
            LightState(brightness=0, effect=9, hue=0, saturation=255),
        ):
            for effect_position in ((0.0, 0.0), (8.0, 3.0), (16.0, 6.0)):
                rgb, level = art.effect_rgb(state, *effect_position, 1.3)
                self.assertEqual(rgb, (0, 0, 0))
                self.assertEqual(level, 0.0)

    def test_solid_color_respects_hue_saturation_brightness(self):
        red = LightState(brightness=255, effect=1, speed=0, hue=0, saturation=255)
        self.assertEqual(art.effect_rgb(red, 4.0, 2.0, 99.0)[0], (255, 0, 0))
        dim = LightState(brightness=64, effect=1, speed=0, hue=0, saturation=255)
        self.assertEqual(art.effect_rgb(dim, 4.0, 2.0, 99.0)[0], (64, 0, 0))
        white = LightState(brightness=255, effect=1, speed=0, hue=0, saturation=0)
        self.assertEqual(art.effect_rgb(white, 4.0, 2.0, 99.0)[0], (255, 255, 255))

    def test_effects_are_actually_animated_where_marked(self):
        # Check complete frames: reactive effects produce small, local flashes,
        # so an arbitrary single key can legitimately stay dark for both times.
        samples = [
            (x * 0.5, y * 0.5)
            for x in range(33)
            for y in range(13)
        ]
        for effect, pattern in enumerate(PATTERNS):
            state = LightState(brightness=230, effect=effect, speed=120, hue=10, saturation=230)
            early = [art.effect_rgb(state, x, y, 0.0)[0] for x, y in samples]
            later = [art.effect_rgb(state, x, y, 1.7)[0] for x, y in samples]
            with self.subTest(effect=effect, official=pattern.official):
                if pattern.animated:
                    self.assertNotEqual(early, later)
                elif effect in (0, 1):
                    self.assertEqual(early, later)

    def test_pattern_markup_matches_catalog_and_fallback(self):
        for effect, pattern in enumerate(PATTERNS):
            self.assertEqual(art.pattern_markup(effect), (pattern.name, pattern.description))
        self.assertIn("42", art.pattern_markup(42)[0])
        self.assertIn("reported", art.pattern_markup(42)[1])

    def test_color_helpers(self):
        self.assertEqual(art.rgb_hex((255, 138, 61)), "#FF8A3D")
        self.assertEqual(art.blend("#000000", "#FFFFFF", 0.5), "#808080")
        self.assertEqual(art.blend("#FF0000", "#0000FF", 0.0), "#FF0000")
        self.assertEqual(art.blend("#FF0000", "#0000FF", 1.0), "#0000FF")
        self.assertGreater(len(art.rounded_points(0, 0, 100, 100, 10)), 12)

    def test_per_key_colors_light_the_key_that_owns_each_led(self):
        """Regression: LED order is not reading order (V is LED 63, not 61)."""
        # All fully lit Keys use this cap colour; unlit keys have a different one.
        expected_cap = art.blend("#0C1420", "#FF0000", 0.4)
        for key_index in range(len(perkey.KEYS)):
            with self.subTest(key=perkey.KEY_NAMES[key_index]):
                colors = perkey.paint_key(perkey.blank_colors(), key_index, (0, 255, 255))
                canvas = MagicMock()
                art.draw_keyboard(
                    canvas, left=50, top=139, unit=33,
                    state=LightState(effect=perkey.PERKEY_EFFECT),
                    t=0.0, lit=True, key_colors=colors,
                )
                colored_caps = [
                    call.args[0] for call in canvas.create_polygon.call_args_list
                    if call.kwargs.get("fill") == expected_cap
                ]
                self.assertEqual(len(colored_caps), 1)
                xs = colored_caps[0][0::2]
                ys = colored_caps[0][1::2]
                box = (min(xs), min(ys), max(xs), max(ys))
                wanted_box = perkey.key_box(key_index, left=50, top=139, unit=33)
                for got, wanted in zip(box, wanted_box):
                    self.assertAlmostEqual(got, wanted, places=5)


if __name__ == "__main__":
    unittest.main()
