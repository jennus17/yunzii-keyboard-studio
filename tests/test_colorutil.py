import unittest

from yunzii_light import colorutil
from yunzii_light.constants import ANIMATED_EFFECTS, PALETTE, PATTERNS, LightState, pattern_for


class ColorUtilTests(unittest.TestCase):
    def test_hsv_rgb_primaries(self):
        self.assertEqual(colorutil.hsv_to_rgb(0, 255, 255), (255, 0, 0))
        # Hue is an 8-bit channel, so 120° / 240° have no exact integer value.
        # The nearest representable hues land within a few counts of pure G/B.
        green = colorutil.hsv_to_rgb(85, 255, 255)
        blue = colorutil.hsv_to_rgb(170, 255, 255)
        self.assertEqual(green[1:], (255, 0))
        self.assertLessEqual(green[0], 2)
        self.assertEqual((blue[0], blue[2]), (0, 255))
        self.assertLessEqual(blue[1], 4)
        self.assertEqual(colorutil.hsv_to_rgb(0, 0, 255), (255, 255, 255))
        self.assertEqual(colorutil.hsv_to_rgb(0, 0, 0), (0, 0, 0))

    def test_brightness_and_wrapping_hue(self):
        self.assertEqual(colorutil.hsv_to_rgb(0, 255, 128),(128, 0, 0))
        self.assertEqual(colorutil.hsv_to_rgb(256, 255, 255), colorutil.hsv_to_rgb(0, 255, 255))
        self.assertEqual(colorutil.state_hex(0, 0, 255), "#FFFFFF")
        self.assertEqual(colorutil.state_hex(0, 0, 0), "#000000")

    def test_parse_hex_accepts_common_forms(self):
        self.assertEqual(colorutil.parse_hex("#FF8A3D"), (255, 138, 61))
        self.assertEqual(colorutil.parse_hex("ff8a3d"), (255, 138, 61))
        self.assertEqual(colorutil.parse_hex(" #f83 "), (255, 136, 51))

    def test_parse_hex_rejects_bad_values(self):
        for text in ("", "#12", "#GGGGGG", "#1234567", "blue", None, "#12 34 56"):
            with self.subTest(text=text):
                with self.assertRaises((ValueError, AttributeError)):
                    colorutil.parse_hex(text)  # type: ignore[arg-type]

    def test_hex_round_trip_through_hardware_bytes(self):
        for text in ("#FF8A3D", "#FFFFFF", "#000000", "#123456", "#00FF00", "#FF4C9A"):
            with self.subTest(text=text):
                hue, saturation, value = colorutil.hex_to_hsv(text)
                r, g, b = colorutil.parse_hex(text)
                approx = colorutil.state_rgb(hue, saturation, value)
                for got, wanted in zip(approx, (r, g, b)):
                    self.assertLessEqual(abs(got - wanted), 2)

    def test_palette_is_ten_distinct_colors(self):
        self.assertEqual(len(PALETTE), 10)
        self.assertEqual(len({entry.name for entry in PALETTE}), 10)
        self.assertEqual(len({entry.rgb for entry in PALETTE}), 10)
        for entry in PALETTE:
            hue, saturation = colorutil.palette_hsv(entry)
            self.assertIn(hue, range(256))
            self.assertGreater(saturation, 100)

    def test_blending_and_clamping(self):
        self.assertEqual(colorutil.clamp_byte(-20), 0)
        self.assertEqual(colorutil.clamp_byte(999), 255)
        self.assertEqual(colorutil.mix_rgb((0, 100, 200), (200, 200, 0), 0.5), (100, 150, 100))
        self.assertEqual(colorutil.shade((100, 100, 100), 0.5), (50, 50, 50))
        self.assertAlmostEqual(colorutil.relative_luminance((255, 255, 255)), 1.0, places=4)
        self.assertEqual(colorutil.relative_luminance((0, 0, 0)), 0.0)


class PatternCatalogTests(unittest.TestCase):
    def test_stock_catalog_has_twenty_modes(self):
        self.assertEqual(len(PATTERNS), 20)
        self.assertEqual(len({p.official for p in PATTERNS}), 20)
        self.assertEqual(PATTERNS[0].official, "All Off")
        self.assertEqual(PATTERNS[1].official, "Solid Color")
        self.assertEqual(PATTERNS[5].official, "Cycle Left/Right")
        self.assertEqual(PATTERNS[19].official, "Solid Splash")

    def test_animated_flags(self):
        self.assertNotIn(0, ANIMATED_EFFECTS)
        self.assertNotIn(1, ANIMATED_EFFECTS)
        self.assertEqual(ANIMATED_EFFECTS, frozenset(range(2, 20)))

    def test_unknown_effect_has_fallback(self):
        fallback = pattern_for(999)
        self.assertIn("999", fallback.name)
        self.assertTrue(fallback.official)

    def test_light_state_clamps_and_copies(self):
        state = LightState.from_dict({"brightness": 999, "effect": -5, "speed": "120", "hue": 17})
        self.assertEqual(state.brightness, 255)
        self.assertEqual(state.effect, 0)
        self.assertEqual(state.speed, 120)
        self.assertEqual(state.hue, 17)
        clone = state.copy()
        clone.brightness = 1
        self.assertEqual(state.brightness, 255)
        self.assertEqual(LightState.from_dict(state.as_dict()), state)
        with self.assertRaises(KeyError):
            state.update("not_a_field", 1)


if __name__ == "__main__":
    unittest.main()
