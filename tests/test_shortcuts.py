"""Shortcut-model and real VIA keymap command coverage."""

import unittest

from tests.test_protocol import ScriptedTransport
from tests.test_service import FakeHid, FakeViaDevice, WIRED, fast_service, wait_for
from yunzii_light import protocol, shortcuts
from yunzii_light.service import LightService


class ShortcutProtocolTests(unittest.TestCase):
    def test_layer_count_reads_the_via_reply(self):
        transport = ScriptedTransport(lambda _r: bytes((0x11, 0x06, 0, 0)))
        device = protocol.ViaDevice(transport)
        self.assertEqual(device.get_layer_count(), 6)
        self.assertEqual(transport.calls[0][:2], b"\x11\x00")

    def test_get_keycode_builds_address_and_decodes_big_endian_value(self):
        transport = ScriptedTransport(
            lambda _r: bytes((0x04, 1, 3, 13, 0x78, 0x20))
        )
        device = protocol.ViaDevice(transport)
        self.assertEqual(device.get_keycode(1, 3, 13), 0x7820)
        self.assertEqual(transport.calls[0][:6], b"\x04\x01\x03\x0d\x00\x00")

    def test_set_keycode_builds_exact_request_and_acknowledgement(self):
        transport = ScriptedTransport(lambda _r: bytes((0x05, 1, 3, 13)))
        device = protocol.ViaDevice(transport)
        device.set_keycode(1, 3, 13, 0x7E18)
        self.assertEqual(transport.calls[0][:6], b"\x05\x01\x03\x0d\x7e\x18")

    def test_keymap_replies_are_validated(self):
        for name, action, reply in (
            ("unhandled layer count", lambda d: d.get_layer_count(), b"\x00\x06"),
            ("missing layer count", lambda d: d.get_layer_count(), b"\x11"),
            ("unhandled get", lambda d: d.get_keycode(1, 3, 13), b"\x00\x01\x03\x0d\x78\x20"),
            ("short get", lambda d: d.get_keycode(1, 3, 13), b"\x04\x01\x03\x0d\x78"),
            ("wrong get address", lambda d: d.get_keycode(1, 3, 13), b"\x04\x01\x03\x02\x78\x20"),
            ("unhandled set", lambda d: d.set_keycode(1, 3, 13, 0x7E18), b"\x00\x01\x03\x0d"),
            ("wrong set address", lambda d: d.set_keycode(1, 3, 13, 0x7E18), b"\x05\x01\x03\x02"),
        ):
            with self.subTest(name=name):
                device = protocol.ViaDevice(ScriptedTransport(lambda _r, reply=reply: reply))
                with self.assertRaises(protocol.ProtocolError):
                    action(device)

    def test_keymap_arguments_are_range_checked(self):
        device = protocol.ViaDevice(ScriptedTransport(lambda _r: bytes((0x05, 1, 3, 13))))
        for args in ((-1, 0, 0, 1), (1, 256, 0, 1), (1, 0, 0, 0x10000)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    device.set_keycode(*args)
        with self.assertRaises(ValueError):
            device.set_keycode(1, 3, 13, True)


class ShortcutModelTests(unittest.TestCase):
    def test_stock_read_uses_only_Windows_and_macOS_Fn_layers(self):
        device = KeymapDevice()
        snapshot = shortcuts.read_shortcuts(device)
        self.assertEqual(
            shortcuts.event_snapshot(snapshot),
            shortcuts.event_snapshot(shortcuts.stock_shortcuts()),
        )
        self.assertEqual({layer for layer, _row, _col in device.reads}, {1, 3})
        self.assertEqual(device.reads[0], (1, 0, 1))
        self.assertEqual(device.reads[-1], (3, 5, 14))

    def test_short_layer_count_is_rejected(self):
        device = KeymapDevice(layer_count=3)
        with self.assertRaises(protocol.ProtocolError):
            shortcuts.read_shortcuts(device)

    def test_write_updates_only_requested_fn_binding_and_verifies_readback(self):
        device = KeymapDevice()
        before = shortcuts.stock_shortcuts()
        result = shortcuts.write_shortcuts(device, [(1, 3, 13, 0x7E18)])
        self.assertEqual(device.stock[1][(3, 13)], 0x7E18)
        self.assertEqual(device.writes, [(1, 3, 13, 0x7E18)])
        self.assertEqual(result, shortcuts.read_shortcuts(device))
        for layer in shortcuts.EDITABLE_LAYERS:
            for coord, old in before[layer].items():
                if (layer, coord) != (1, (3, 13)):
                    self.assertEqual(device.stock[layer][coord], old)
        self.assertEqual(device.stock[0], dict(KeymapDevice.BASE[0]))

    def test_failed_readback_rolls_back_already_written_bindings(self):
        device = KeymapDevice(fail_verify_on=(1, 2, 14))
        with self.assertRaises(protocol.ProtocolError):
            shortcuts.write_shortcuts(device, [(1, 3, 13, 0x7E18), (1, 2, 14, 0x7E17)])
        self.assertEqual(device.stock[1][(3, 13)], 0x7823)
        self.assertEqual(device.stock[1][(2, 14)], 0x7E1B)

    def test_validation_rejects_non_shortcut_positions_and_actions(self):
        for change in (
            [(0, 1, 3, 0x7820)],
            [(1, 3, 12, 0x7820)],
            [(1, 3, 13, 0x7E0C)],
            [(1, 3, 13, True)],
            [(1, 3, 13, 0x7820), (1, 3, 13, 0x7E18)],
        ):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    shortcuts.validate_changes(change)

    def test_event_snapshot_round_trips_layers(self):
        before = shortcuts.stock_shortcuts()
        raw = shortcuts.event_snapshot(before)
        self.assertEqual(len(raw["windows"]), len(shortcuts.EDITABLE_COORDS))
        self.assertEqual(shortcuts.event_snapshot(shortcuts.normalize_snapshot(raw)), raw)
        self.assertEqual(shortcuts.event_snapshot({1: {}, 3: {}}),
                         {"windows": [[r, c, 1] for r, c in sorted(shortcuts.EDITABLE_COORDS)],
                          "macos": [[r, c, 1] for r, c in sorted(shortcuts.EDITABLE_COORDS)]})


class KeymapDevice:
    """A tiny in-memory stand-in for the two Fn pages read over VIA."""

    BASE = {0: {(0, 0): 0x29, (1, 1): 0x1E, (3, 12): 0x31, (3, 13): 0x28}}

    def __init__(self, layer_count=6, fail_verify_on=None):
        self.layer_count = layer_count
        self.fail_verify_on = fail_verify_on
        self.stock = shortcuts.stock_shortcuts()
        self.stock[0] = dict(self.BASE[0])
        self.reads = []
        self.writes = []

    def get_layer_count(self):
        return self.layer_count

    def get_keycode(self, layer, row, col):
        if self.fail_verify_on == (layer, row, col) and self.writes:
            return shortcuts.TRANSPARENT
        self.reads.append((layer, row, col))
        return self.stock.get(layer, {}).get((row, col), shortcuts.TRANSPARENT)

    def set_keycode(self, layer, row, col, code):
        self.writes.append((layer, row, col, code))
        self.stock.setdefault(layer, {})[(row, col)] = code


class ShortcutFakeViaDevice(FakeViaDevice):
    def __init__(self):
        super().__init__()
        self.layers = shortcuts.stock_shortcuts()

    def get_layer_count(self):
        self.check("get_layer_count")
        return 6

    def get_keycode(self, layer, row, col):
        self.check("get_keycode")
        return self.layers.get(layer, {}).get((row, col), shortcuts.TRANSPARENT)

    def set_keycode(self, layer, row, col, code):
        self.check("set_keycode")
        self.layers.setdefault(layer, {})[(row, col)] = code


class ShortcutServiceTests(unittest.TestCase):
    def make_service(self):
        fake = ShortcutFakeViaDevice()
        hid = FakeHid([WIRED])
        self.service = fast_service(hid_module=hid, factory=lambda _info, _timeout: fake)
        self.addCleanup(self.service.close)
        self.service.start()
        wait_for(self.service, lambda e: e.get("mode") == "connected")
        return self.service, fake

    def test_real_service_reads_and_writes_via_keymap(self):
        service, fake = self.make_service()
        service.shortcuts_read()
        started = wait_for(service, lambda e: e.get("type") == "shortcuts_started")
        self.assertEqual(started["action"], "read")
        done = wait_for(service, lambda e: e.get("type") == "shortcuts_done")
        self.assertEqual(len(done["layers"]["windows"]), len(shortcuts.EDITABLE_COORDS))
        self.assertIn([2, 13, 0x7821], done["layers"]["windows"])
        self.assertTrue(service.is_alive)

        service.shortcuts_write([(1, 3, 13, 0x7E18)])
        started = wait_for(service, lambda e: e.get("type") == "shortcuts_started")
        self.assertEqual(started["action"], "write")
        done = wait_for(service, lambda e: e.get("type") == "shortcuts_done")
        self.assertEqual(fake.layers[1][(3, 13)], 0x7E18)
        self.assertIn([3, 13, 0x7E18], done["layers"]["windows"])

    def test_disconnected_shortcut_request_is_rejected_cleanly(self):
        service = LightService(demo=False, hid_module=FakeHid([]), scan_interval=0.05,
                               request_timeout_ms=30)
        self.addCleanup(service.close)
        service.start()
        wait_for(service, lambda e: e.get("mode") == "disconnected")
        service.shortcuts_read()
        error = wait_for(service, lambda e: e.get("type") == "shortcuts_error")
        self.assertIn("USB-C", error["message"])
        self.assertTrue(service.is_alive)
