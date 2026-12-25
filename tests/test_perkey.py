"""Tests for per-key colour data, the hybrid VialRGB wire protocol, and demo.

The software tests exercise a faithful in-memory model of the hybrid command
handler.  They do not replace a hardware check on a real B75 PRO MAX.
"""

import queue
import time
import unittest

from yunzii_light import perkey, protocol
from yunzii_light.constants import LightState
from yunzii_light.layout import KEYS
from yunzii_light.service import LightService


def sample_colors(offset=0):
    return [
        ((index * 7 + offset) & 0xFF, 80 + (index * 5) % 150, 90 + (index * 3) % 140)
        for index in range(perkey.LED_COUNT)
    ]


class HybridTransport:
    """A 64-byte VIA report model implementing the hybrid firmware's handler."""

    def __init__(self, *, version=0x000C, colors=None, mode=1, speed=130,
                 hue=30, saturation=200, brightness=175):
        self.protocol_version = version
        self.colors = [tuple(c) for c in (colors if colors is not None else sample_colors())]
        self.mode = mode
        self.speed = speed
        self.hue = hue
        self.saturation = saturation
        self.brightness = brightness
        self.calls = []
        self.closed = False
        self.saved_count = 0
        self.info_version = 1
        self.led_count = 85
        self.supports_readback = True
        self.timeout_on_probe = False
        self.corrupt_readback = False

    def exchange(self, request, timeout_ms=350):
        self.calls.append(bytes(request))
        assert len(request) == 64
        reply = bytearray(request)
        command = request[0]
        if command == 0x01:
            return bytes((1, self.protocol_version >> 8, self.protocol_version & 0xFF))
        if command == 0x09:
            self.saved_count += 1
            return bytes(reply)
        if command == 0x08:
            subcommand = request[1]
            if subcommand == 3:  # ordinary VIA RGB Matrix get_value fallback
                value_id = request[2]
                values = {1: self.brightness, 2: self.mode, 3: self.speed, 4: self.hue}
                if value_id in values:
                    reply[3] = values[value_id]
                    if value_id == 4:
                        reply[4] = self.saturation
                return bytes(reply)
            if subcommand == 0x40:  # get_info
                if self.timeout_on_probe:
                    raise protocol.TransportTimeout("probe timed out")
                reply[2] = self.info_version & 0xFF
                reply[3] = self.info_version >> 8
                reply[4] = 255
                return bytes(reply)
            if subcommand == 0x41:  # get_mode
                reply[2:8] = bytes((
                    self.mode & 0xFF, self.mode >> 8, self.speed,
                    self.hue, self.saturation, self.brightness,
                ))
                return bytes(reply)
            if subcommand == 0x43:  # get_number_leds
                reply[2:4] = bytes((self.led_count & 0xFF, self.led_count >> 8))
                return bytes(reply)
            if subcommand == 0x45:  # get_direct_colors (project extension)
                if not self.supports_readback:
                    return bytes(reply[:4])
                first = request[2] | (request[3] << 8)
                count = min(9, max(0, len(self.colors) - first))
                reply[4] = count
                for i in range(count):
                    color = self.colors[first + i]
                    if self.corrupt_readback and first + i == 0:
                        color = (color[0], color[1], (color[2] + 1) & 0xFF)
                    reply[5 + i * 3:8 + i * 3] = bytes(color)
                return bytes(reply)
            return bytes(reply)
        if command == 0x07:
            subcommand = request[1]
            if subcommand == 0x41:  # set_mode
                self.mode = request[2] | (request[3] << 8)
                self.speed, self.hue, self.saturation, self.brightness = request[4:8]
                return bytes(reply)
            if subcommand == 0x42:  # direct_fastset
                first = request[2] | (request[3] << 8)
                count = request[4]
                for i in range(count):
                    if first + i < len(self.colors):
                        offset = 5 + i * 3
                        self.colors[first + i] = tuple(request[offset:offset + 3])
                return bytes(reply)
        return bytes(reply)

    def close(self):
        self.closed = True


class PerKeyDataTests(unittest.TestCase):
    def test_flattened_logical_layout_maps_every_key_exactly_once(self):
        self.assertEqual(len(KEYS), 81)
        self.assertEqual(len(perkey.KEY_LED_INDICES), 81)
        self.assertEqual(len(perkey.KEY_NAMES), 81)
        self.assertTrue(all(perkey.KEY_NAMES))
        flattened = [led for group in perkey.KEY_LED_INDICES for led in group]
        self.assertEqual(len(flattened), len(set(flattened)))
        self.assertEqual(set(flattened) | set(perkey.AUXILIARY_LEDS), set(range(85)))
        self.assertEqual(perkey.KEY_LED_INDICES[55], (55, 56))  # Enter
        self.assertEqual(perkey.KEY_LED_INDICES[57], (58, 59))  # left Shift
        self.assertEqual(perkey.AUXILIARY_LEDS, (83, 84))
        self.assertEqual(perkey.KEY_NAMES[57], "Left Shift")
        self.assertEqual(perkey.KEY_NAMES[68], "Right Shift")
        self.assertEqual(perkey.KEY_NAMES[71], "Left Ctrl")
        self.assertEqual(perkey.KEY_NAMES[77], "Right Ctrl")
        self.assertEqual(perkey.KEY_NAMES[73], "Left Alt")
        self.assertEqual(perkey.KEY_NAMES[75], "Right Alt")
        self.assertEqual(perkey.KEY_NAMES[74], "Space")
        self.assertEqual(perkey.KEY_NAMES[70], "PgDn")

    def test_validate_colors_is_immutable_and_byte_safe(self):
        values = sample_colors()
        checked = perkey.validate_colors(values)
        self.assertIsInstance(checked, tuple)
        self.assertTrue(all(isinstance(c, tuple) and len(c) == 3 for c in checked))
        self.assertEqual(list(checked), values)
        bad_values = (
            [], values[:-1], values + [(0, 0, 0)], [None] * 85,
            [(0, 0)] + values[1:], [(0, 0, 0, 0)] + values[1:],
            [(-1, 0, 0)] + values[1:], [(256, 0, 0)] + values[1:],
            [(True, 0, 0)] + values[1:], [(1.5, 0, 0)] + values[1:],
            [("2", 0, 0)] + values[1:],
        )
        for candidate in bad_values:
            with self.subTest(candidate=repr(candidate)[:60]):
                with self.assertRaises(ValueError):
                    perkey.validate_colors(candidate)
        with self.assertRaises(ValueError):
            perkey.validate_colors(None)

    def test_paint_clear_and_key_color_use_sibling_leds_without_mutation(self):
        initial = perkey.validate_colors(sample_colors())
        before = list(initial)
        painted = perkey.paint_key(initial, 55, (11, 22, 33))
        self.assertEqual(initial, tuple(before))  # original is untouched
        self.assertEqual(painted[55], (11, 22, 33))
        self.assertEqual(painted[56], (11, 22, 33))
        self.assertEqual(painted[54], initial[54])
        self.assertEqual(painted[57], initial[57])
        self.assertEqual(perkey.key_color(painted, 55), (11, 22, 33))
        cleared = perkey.clear_key(painted, 55)
        self.assertEqual(cleared[55], (0, 0, 0))
        self.assertEqual(cleared[56], (0, 0, 0))
        self.assertEqual(cleared[54], initial[54])
        for bad in (-1, 81, True, 1.2, "1"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    perkey.paint_key(initial, bad, (1, 2, 3))
        with self.assertRaises(ValueError):
            perkey.paint_key(initial, 0, (300, 0, 0))

    def test_key_at_position_matches_the_grid_and_rejects_outside(self):
        _matrix, x, y, width, height, _legend = KEYS[12]
        self.assertEqual(perkey.key_at_position(x + width / 2, y + height / 2), 12)
        self.assertEqual(perkey.key_at_position(x + width - 0.01, y + height - 0.01), 12)
        self.assertIsNone(perkey.key_at_position(-1.0, 0.0))
        self.assertIsNone(perkey.key_at_position(x + width + 0.01, y + height + 0.01))

    def test_fill_colors_sets_every_key_emitter_but_leaves_aux_and_input_alone(self):
        initial = perkey.validate_colors(sample_colors())
        before = tuple(initial)
        filled = perkey.fill_colors(initial, (17, 201, 233))
        self.assertEqual(initial, before)
        self.assertEqual(len(filled), 85)
        self.assertEqual(perkey.validate_colors(filled), tuple(filled))
        for index, color in enumerate(filled):
            if index in perkey.EDITABLE_LEDS:
                self.assertEqual(color, (17, 201, 233))
            else:
                self.assertIn(index, perkey.AUXILIARY_LEDS)
                self.assertEqual(color, initial[index])
        erased = perkey.fill_colors(initial, (0, 0, 0))
        for index, color in enumerate(erased):
            self.assertEqual(color, (0, 0, 0) if index in perkey.EDITABLE_LEDS else initial[index])
        with self.assertRaises(ValueError):
            perkey.fill_colors(initial, (256, 0, 0))
        with self.assertRaises(ValueError):
            perkey.fill_colors(initial[:-1], (1, 2, 3))

    def test_presets_cover_all_85_leds_including_siblings_and_leave_aux_dark(self):
        for name in perkey.PRESET_NAMES:
            with self.subTest(name=name):
                colors = perkey.preset_colors(name)
                self.assertEqual(len(colors), 85)
                self.assertEqual(perkey.validate_colors(colors), tuple(colors))
                self.assertEqual(colors[83:], [(0, 0, 0), (0, 0, 0)])
                for group in perkey.KEY_LED_INDICES:
                    self.assertTrue(all(colors[i] == colors[group[0]] for i in group))
                    self.assertNotEqual(colors[group[0]], (0, 0, 0))
                self.assertEqual(colors, perkey.preset_colors(name))
        self.assertNotEqual(perkey.preset_colors("Aurora"), perkey.preset_colors("Sunset"))
        self.assertNotEqual(perkey.preset_colors("Lagoon"), perkey.preset_colors("Rainbow"))
        with self.assertRaises(ValueError):
            perkey.preset_colors("nope")
        self.assertEqual(perkey.blank_colors(), [(0, 0, 0)] * 85)

    def test_extended_palette_library_has_twelve_distinct_gradients(self):
        self.assertEqual(len(perkey.PRESET_NAMES), 12)
        self.assertEqual(len(set(perkey.PRESET_NAMES)), 12)
        self.assertEqual(
            perkey.PRESET_NAMES[4:],
            ("Ember", "Sakura", "Ocean", "Neon", "Candy", "Forest", "Twilight", "Frost"),
        )
        mixes = [tuple(perkey.preset_colors(name)) for name in perkey.PRESET_NAMES]
        self.assertEqual(len(set(mixes)), 12)
        # A gradient varies across the board rather than repeating one colour.
        for name in perkey.PRESET_NAMES[4:]:
            colors = perkey.preset_colors(name)
            self.assertGreater(len({colors[group[0]] for group in perkey.KEY_LED_INDICES}), 12, name)


class HybridProtocolTests(unittest.TestCase):
    def setUp(self):
        self.initial = sample_colors(offset=13)
        self.transport = HybridTransport(colors=self.initial)
        self.device = protocol.ViaDevice(self.transport)

    def test_handshake_detects_direct_mode_and_caches_saved_colours(self):
        self.assertEqual(self.device.handshake(), 0x000C)
        self.assertTrue(self.device.perkey_capable)
        self.assertEqual(self.device.vialrgb_version, 1)
        self.assertEqual(self.device.perkey_colors, tuple(tuple(c) for c in self.initial))
        suffixes = [request[1] for request in self.transport.calls[1:]]
        self.assertEqual(suffixes[:2], [0x40, 0x43])
        self.assertEqual(len(self.transport.calls), 13)  # handshake + 3 + 10 chunks
        self.assertTrue(all(request[0] == 0x08 for request in self.transport.calls[1:]))
        state = self.device.get_state()
        self.assertEqual(state, LightState(brightness=175, effect=20, speed=130,
                                           hue=30, saturation=200))

    def test_stock_echo_reply_does_not_enable_per_key_mode(self):
        transport = HybridTransport()
        transport.info_version = 0
        device = protocol.ViaDevice(transport)
        device.handshake()
        self.assertFalse(device.perkey_capable)
        self.assertIsNone(device.vialrgb_version)
        self.assertIsNone(device.perkey_colors)
        self.assertEqual(device.get_state().effect, 1)  # falling back to VIA
        self.assertEqual(transport.calls[-1][:2], b"\x08\x03")

    def test_incomplete_hybrid_is_not_probe_capable(self):
        cases = (
            ("wrong version", "info_version", 2),
            ("wrong LED count", "led_count", 84),
            ("no readback extension", "supports_readback", False),
        )
        for label, attr, value in cases:
            with self.subTest(label=label):
                transport = HybridTransport()
                setattr(transport, attr, value)
                device = protocol.ViaDevice(transport)
                device.handshake()
                self.assertFalse(device.perkey_capable)
                self.assertIsNone(device.vialrgb_version)
                self.assertIsNone(device.perkey_colors)

    def test_probe_timeout_propagates_instead_of_looking_like_stock(self):
        transport = HybridTransport()
        transport.timeout_on_probe = True
        with self.assertRaises(protocol.TransportTimeout):
            protocol.ViaDevice(transport).handshake()

    def test_direct_stream_uses_10_chunks_and_exact_report_layout(self):
        self.device.handshake()
        self.transport.calls.clear()
        wanted = sample_colors(offset=41)
        self.device.vialrgb_write_direct_colors(wanted)
        self.assertEqual(len(self.transport.calls), 10)
        expected_first = [0, 9, 18, 27, 36, 45, 54, 63, 72, 81]
        expected_count = [9] * 9 + [4]
        for request, first, count in zip(self.transport.calls, expected_first, expected_count):
            self.assertEqual(request[:1], b"\x07")
            self.assertEqual(request[1:5], bytes((0x42, first & 0xFF, first >> 8, count)))
            payload = bytearray()
            for color in wanted[first:first + count]:
                payload.extend(color)
            self.assertEqual(request[5:5 + len(payload)], payload)
            self.assertFalse(any(request[5 + len(payload):]))
        self.assertEqual(self.transport.colors, wanted)
        self.assertEqual(self.transport.mode, 1)  # no mode change from raw write

    def test_apply_switches_to_direct_and_verifies_readback(self):
        self.device.handshake()
        self.transport.calls.clear()
        wanted = perkey.preset_colors("Sunset")
        self.device.apply_perkey_colors(wanted)
        self.assertEqual(self.transport.mode, 1)
        self.assertEqual(self.transport.colors, wanted)
        self.assertEqual((self.transport.speed, self.transport.hue,
                          self.transport.saturation, self.transport.brightness),
                         (130, 30, 200, 175))
        self.assertEqual(self.transport.saved_count, 0)  # caller must save explicitly
        mode_writes = [r for r in self.transport.calls
                       if r[0] == 0x07 and r[1] == 0x41]
        self.assertEqual(len(mode_writes), 1)
        self.assertEqual(mode_writes[0][2:8], bytes((1, 0, 130, 30, 200, 175)))
        self.assertEqual(self.transport.calls[-1][1], 0x45)
        self.assertEqual(self.device.get_state().effect, 20)

    def test_readback_mismatch_is_an_error_and_never_called_saved(self):
        self.device.handshake()
        self.transport.corrupt_readback = True
        with self.assertRaisesRegex(protocol.ProtocolError, "did not return the colours"):
            self.device.apply_perkey_colors(perkey.preset_colors("Lagoon"))
        self.assertEqual(self.transport.saved_count, 0)

    def test_colour_validation_happens_before_any_set_report(self):
        self.device.handshake()
        self.transport.calls.clear()
        for bad in ([], [(0, 0, 0)] * 84, [(0, 0, 256)] * 85):
            with self.subTest(bad=len(bad)):
                with self.assertRaises(ValueError):
                    self.device.vialrgb_write_direct_colors(bad)
        self.assertEqual(self.transport.calls, [])

    def test_20_stock_patterns_round_trip_through_vialrgb_ids(self):
        expected = (
            0, 2, 6, 8, 13, 14, 15, 16, 17, 18,
            19, 20, 21, 22, 29, 30, 31, 37, 39, 41,
        )
        self.assertEqual(protocol._PATTERN_TO_VIALRGB, expected)
        self.device.handshake()
        for pattern in range(20):
            with self.subTest(pattern=pattern):
                self.device.set_effect(pattern)
                self.assertEqual(self.transport.mode, expected[pattern])
                self.assertEqual(self.device.get_state().effect, pattern)
        self.device.set_effect(20)  # Direct uses the cached colour buffer
        self.assertEqual(self.transport.mode, 1)
        self.assertEqual(self.transport.colors,
                         [tuple(c) for c in self.initial])

    def test_mode_setters_preserve_other_values(self):
        self.device.handshake()
        self.device.set_effect(2)
        self.device.set_speed(77)
        self.device.set_color(88, 99)
        self.device.set_brightness(123)
        expected = LightState(brightness=123, effect=2, speed=77, hue=88, saturation=99)
        self.assertEqual(self.device.get_state(), expected)
        self.assertEqual(self.transport.mode, 6)

    def test_save_keeps_the_existing_via_save_envelope(self):
        self.device.handshake()
        self.device.save()
        self.assertEqual(self.transport.calls[-1][:3], b"\x09\x03\x00")
        self.assertEqual(self.transport.saved_count, 1)

    def test_direct_effect_requires_saved_colours_and_capability(self):
        with self.assertRaises(protocol.ProtocolError):
            self.device.apply_perkey_colors(sample_colors())
        with self.assertRaises(protocol.ProtocolError):
            self.device.set_effect(20)


class PerKeyServiceTests(unittest.TestCase):
    @staticmethod
    def wait_for(service, predicate, timeout=3.0):
        deadline = time.monotonic() + timeout
        seen = []
        while time.monotonic() < deadline:
            try:
                event = service.events.get(timeout=0.05)
            except queue.Empty:
                continue
            seen.append(event)
            if predicate(event):
                return event
        raise AssertionError(f"Timed out waiting for event; seen={seen!r}")

    def test_demo_reads_paints_saves_and_returns_to_main_with_dirty_cleared(self):
        service = LightService(demo=True, poll_interval=0.05)
        self.addCleanup(service.close)
        service.start()
        connected = self.wait_for(service, lambda e: e.get("mode") == "connected")
        self.assertTrue(connected["perkey_capable"])
        original = perkey.validate_colors(connected["perkey_colors"])
        self.assertEqual(len(original), 85)
        self.assertFalse(service.perkey_busy)

        service.perkey_read()
        self.wait_for(service, lambda e: e.get("type") == "perkey_started" and e["action"] == "read")
        done = self.wait_for(service, lambda e: e.get("type") == "perkey_done")
        self.assertEqual(done["action"], "read")
        self.assertEqual(done["colors"], original)
        self.assertFalse(service.perkey_busy)

        changed = tuple(perkey.paint_key(original, 55, (33, 99, 201)))
        service.perkey_apply(changed)
        started = self.wait_for(service, lambda e: e.get("type") == "perkey_started" and e["action"] == "write")
        self.assertEqual(started["action"], "write")
        done = self.wait_for(service, lambda e: e.get("type") == "perkey_done")
        self.assertEqual(done["action"], "write")
        self.assertEqual(done["colors"], changed)
        status = self.wait_for(service, lambda e: e.get("mode") == "connected" and
                               e["state"]["effect"] == perkey.PERKEY_EFFECT)
        self.assertEqual(status["perkey_colors"], changed)
        self.assertEqual(status["state"]["effect"], 20)
        self.assertFalse(service.perkey_busy)
        # Enter has two emitters and both must survive the full service round-trip.
        self.assertEqual(changed[55], (33, 99, 201))
        self.assertEqual(changed[56], (33, 99, 201))

    def test_bad_colour_count_is_rejected_before_queueing(self):
        service = LightService(demo=True, poll_interval=0.05)
        self.addCleanup(service.close)
        with self.assertRaises(ValueError):
            service.perkey_apply([(0, 0, 0)] * 84)
        self.assertTrue(service.events.empty())


class PointerGeometryTests(unittest.TestCase):
    """Pointer hit testing must follow the keycap art, not the layout grid."""

    def test_every_keycap_centre_hits_exactly_its_own_key(self):
        for index in range(len(KEYS)):
            x1, y1, x2, y2 = perkey.key_box(index, left=60, top=120, unit=31.5)
            self.assertEqual(
                perkey.key_at_canvas_position((x1 + x2) / 2, (y1 + y2) / 2,
                                              left=60, top=120, unit=31.5),
                index,
            )

    def test_old_rectangular_grid_edges_now_miss(self):
        left, top, unit = 60.0, 120.0, 31.5
        x1, y1, x2, y2 = perkey.key_box(0, left=left, top=top, unit=unit)
        # These points were inside the old raw layout cell, but lie on the
        # canvas/bezel margin or inside the rounded-off corner of the keycap.
        self.assertIsNone(perkey.key_at_canvas_position(x1 - 2, (y1 + y2) / 2,
                                                        left=left, top=top, unit=unit))
        self.assertIsNone(perkey.key_at_canvas_position(x1 + 1, y1 + 1,
                                                        left=left, top=top, unit=unit))
        # Gaps between caps are deliberately not painted.
        q = perkey.key_box(29, left=left, top=top, unit=unit)
        self.assertIsNone(perkey.key_at_canvas_position(q[2] + 1, (q[1] + q[3]) / 2,
                                                        left=left, top=top, unit=unit))
        # At radius distance from the rounded corner inside the cap it hits.
        self.assertEqual(perkey.key_at_canvas_position(x1 + 7, y1 + 7,
                                                       left=left, top=top, unit=unit), 0)


if __name__ == "__main__":
    unittest.main()
