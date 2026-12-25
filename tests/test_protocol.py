import sys
import unittest
from unittest import mock

from yunzii_light import protocol
from yunzii_light.constants import (
    BATTERY_QUERY,
    PRODUCT_ID,
    RECEIVER_PID,
    RECEIVER_USAGE_ID,
    RECEIVER_VID,
    VENDOR_ID,
    WIRED_USAGE,
    WIRED_USAGE_PAGE,
    LightState,
)


class ScriptedTransport:
    def __init__(self, handler=None):
        self.calls = []
        self.handler = handler
        self.closed = False

    def exchange(self, request, timeout_ms=350):
        self.calls.append(bytes(request))
        assert len(request) == 64
        if self.handler:
            return self.handler(request)
        # VIA replies echo the command and the affected value id.  Setters and
        # save requests both expect that acknowledgement.
        return bytes(request)

    def close(self):
        self.closed = True


def lighting_handler(request):
    command = request[0]
    if command == 0x01:
        return b"\x01\x00\x0C"
    if command == 0x08:
        values = {1: 200, 2: 5, 3: 140, 4: 33}
        return bytes((0x08, 3, request[2], values[request[2]])) + (
            bytes((222,)) if request[2] == 4 else b""
        )
    return request[:3] if command == 0x07 else request[:2]


class ViaDeviceTests(unittest.TestCase):
    def test_handshake_accepts_stock_protocol(self):
        for version in (0x0009, 0x000C, 0x000D):
            with self.subTest(version=version):
                transport = ScriptedTransport(lambda _r, v=version: bytes((1, v >> 8, v & 0xFF)))
                device = protocol.ViaDevice(transport)
                self.assertEqual(device.handshake(), version)
                self.assertEqual(device.protocol_version, version)
                request = transport.calls[0]
                self.assertEqual(len(request), 64)
                self.assertEqual(request[:1], b"\x01")
                self.assertFalse(any(request[1:]))

    def test_handshake_rejects_old_protocol(self):
        transport = ScriptedTransport(lambda _r: b"\x01\x00\x08")
        with self.assertRaises(protocol.UnsupportedProtocol) as ctx:
            protocol.ViaDevice(transport).handshake()
        self.assertEqual(ctx.exception.version, 0x0008)
        self.assertIn("0x0008", str(ctx.exception))

    def test_get_state_reads_all_five_values(self):
        transport = ScriptedTransport(lighting_handler)
        state = protocol.ViaDevice(transport).get_state()
        self.assertEqual(state, LightState(brightness=200, effect=5, speed=140, hue=33, saturation=222))
        self.assertEqual(len(transport.calls), 4)
        self.assertEqual([r[2] for r in transport.calls], [1, 2, 3, 4])
        for request in transport.calls:
            self.assertEqual(request[:2], b"\x08\x03")

    def test_setters_build_exact_via_bytes(self):
        transport = ScriptedTransport()
        device = protocol.ViaDevice(transport)
        device.set_brightness(123)
        device.set_effect(5)
        device.set_speed(77)
        device.set_color(12, 234)
        expected_prefixes = [
            bytes((7, 3, 1, 123)),
            bytes((7, 3, 2, 5)),
            bytes((7, 3, 3, 77)),
            bytes((7, 3, 4, 12, 234)),
        ]
        for request, prefix in zip(transport.calls, expected_prefixes):
            self.assertEqual(len(request), 64)
            self.assertEqual(request[: len(prefix)], prefix)
            self.assertFalse(any(request[len(prefix):]))

    def test_save_targets_only_lighting_channel(self):
        transport = ScriptedTransport()
        protocol.ViaDevice(transport).save()
        request = transport.calls[-1]
        self.assertEqual(request[:3], b"\x09\x03\x00")
        self.assertFalse(any(request[3:]))

    def test_values_must_be_bytes(self):
        device = protocol.ViaDevice(ScriptedTransport())
        for bad in (-1, 256, 1.5, "5", None, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    device.set_brightness(bad)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            device.set_color(0, 300)

    def test_unhandled_and_malformed_replies_raise(self):
        cases = {
            "unhandled": b"\xff\x00",
            "wrong command": b"\x09\x00",
            "short version": b"\x01",
            "short value": b"\x08\x03",
            "wrong field": b"\x08\x03\x02\x00",
            "wrong channel": b"\x08\x02\x01\x00",
            "bad set ack": b"\x07\x03",
            "bad save ack": b"\x09",
            "empty": b"",
        }
        for name, reply in cases.items():
            with self.subTest(name=name):
                device = protocol.ViaDevice(ScriptedTransport(lambda _r, reply=reply: reply))
                with self.assertRaises(protocol.ProtocolError):
                    if name in ("unhandled", "wrong command", "short version"):
                        device.handshake()
                    elif name in ("short value", "wrong field", "wrong channel"):
                        device.get_state()
                    elif name == "bad set ack":
                        device.set_effect(2)
                    elif name == "bad save ack":
                        device.save()
                    else:
                        device.get_state()

    def test_request_builder_and_reply_payload(self):
        request = protocol._build_via_request(1, b"\x00")
        self.assertEqual(len(request), 64)
        self.assertEqual(request[:2], b"\x01\x00")
        with self.assertRaises(ValueError):
            protocol._build_via_request(1, b"x" * 64)
        self.assertEqual(protocol._reply_payload(b"\x00\x01\x00\x0c"), b"\x01\x00\x0c")
        self.assertEqual(protocol._reply_payload(b"\x01\x00\x0c"), b"\x01\x00\x0c")
        self.assertEqual(protocol._reply_payload(b""), b"")

    def test_close_delegates(self):
        transport = ScriptedTransport()
        protocol.ViaDevice(transport).close()
        self.assertTrue(transport.closed)


class FakeHandle:
    def __init__(self, replies=()):
        self.replies = list(replies)
        self.writes = []
        self.closed = False
        self.opened = False
        self.open_path_calls = []
        self.open_error = None
        self.read_timeouts = []
        self.nonblocking = False

    def open_path(self, path):
        self.open_path_calls.append(path)
        if self.open_error:
            raise self.open_error
        self.opened = True

    def write(self, data):
        if not self.opened:
            raise OSError("not open")
        self.writes.append(bytes(data))
        return len(data)

    def read(self, size, timeout_ms):
        if not self.opened:
            raise OSError("not open")
        if timeout_ms <= 0 and not self.nonblocking:
            raise AssertionError("hidapi treats timeout 0 as an infinite wait")
        self.read_timeouts.append(timeout_ms)
        if self.replies:
            return self.replies.pop(0)
        return b""

    def set_nonblocking(self, enabled):
        self.nonblocking = bool(enabled)

    def close(self):
        self.closed = True


class FakeHid:
    def __init__(self, handle=None, entries=None, raise_on_open=None, raise_on_device=None):
        self.handle = handle or FakeHandle()
        self.entries = entries or []
        self.raise_on_open = raise_on_open
        self.raise_on_device = raise_on_device
        self.calls = []
        self.device_calls = []

    def enumerate(self, vid=None, pid=None):
        self.calls.append((vid, pid))
        return list(self.entries)

    def device(self, *args, **kwargs):
        # Match hidapi 0.16: constructing a device does not open anything.
        # A path passed to the constructor is silently NOT opened.
        if args or kwargs:
            raise TypeError("hid.device() takes no open parameters; use device().open_path(path)")
        self.device_calls.append((args, kwargs))
        if self.raise_on_device:
            raise self.raise_on_device
        if self.raise_on_open:
            self.handle.open_error = self.raise_on_open
        return self.handle


class HidTransportTests(unittest.TestCase):
    def test_transport_pads_writes_and_skips_unrelated_reports(self):
        handle = FakeHandle([b"\x09\x03", b"\x01\x00\x0c"])
        module = FakeHid(handle)
        transport = protocol.HidTransport("wired-1", hid_module=module)
        self.assertEqual(handle.open_path_calls, ["wired-1"])
        self.assertEqual(module.device_calls, [((), {})])
        self.assertTrue(handle.opened)
        self.assertEqual(transport.exchange(b"\x01"), b"\x01\x00\x0c")
        self.assertEqual(len(handle.writes[0]), 65)
        self.assertEqual(handle.writes[0][:2], b"\x00\x01")
        self.assertFalse(any(handle.writes[0][2:]))
        self.assertTrue(all(timeout > 0 for timeout in handle.read_timeouts))
        transport.close()
        transport.close()
        self.assertTrue(handle.closed)
        with self.assertRaises(protocol.TransportDisconnected):
            transport.exchange(b"\x01")

    def test_transport_timeout(self):
        handle = FakeHandle()
        transport = protocol.HidTransport("x", hid_module=FakeHid(handle))
        with self.assertRaises(protocol.TransportTimeout):
            transport.exchange(b"\x01", timeout_ms=2)
        self.assertTrue(handle.read_timeouts)
        self.assertTrue(all(timeout > 0 for timeout in handle.read_timeouts))

    def test_transport_wraps_io_errors(self):
        class Broken(FakeHandle):
            def write(self, data):
                raise OSError("device gone")

        transport = protocol.HidTransport("x", hid_module=FakeHid(Broken()))
        with self.assertRaises(protocol.TransportDisconnected):
            transport.exchange(b"\x01")

        class BrokenRead(FakeHandle):
            def read(self, size, timeout_ms):
                raise OSError("read failed")

        transport = protocol.HidTransport("x", hid_module=FakeHid(BrokenRead()))
        with self.assertRaises(protocol.TransportDisconnected):
            transport.exchange(b"\x01")

    def test_open_failure_is_device_unavailable(self):
        handle = FakeHandle()
        with self.assertRaises(protocol.DeviceUnavailable):
            protocol.HidTransport("x", hid_module=FakeHid(handle, raise_on_open=OSError("busy")))
        self.assertEqual(handle.open_path_calls, ["x"])
        self.assertTrue(handle.closed)
        with self.assertRaises(protocol.DeviceUnavailable):
            protocol.HidTransport(
                "x", hid_module=FakeHid(raise_on_device=OSError("device creation failed"))
            )

    def test_interface_filters(self):
        entries = [
            {"vendor_id": VENDOR_ID, "product_id": PRODUCT_ID, "usage_page": WIRED_USAGE_PAGE,
             "usage": WIRED_USAGE, "path": b"right"},
            {"vendor_id": VENDOR_ID, "product_id": PRODUCT_ID, "usage_page": 0xFF87, "usage": 0x20},
            {"vendor_id": VENDOR_ID, "product_id": PRODUCT_ID, "usage_page": WIRED_USAGE_PAGE, "usage": 0x62},
            {"vendor_id": 1, "product_id": PRODUCT_ID, "usage_page": WIRED_USAGE_PAGE, "usage": WIRED_USAGE},
        ]
        module = FakeHid(entries=entries)
        found = protocol.list_wired_interfaces(module)
        self.assertEqual([entry["path"] for entry in found], [b"right"])
        self.assertEqual(module.calls, [(VENDOR_ID, PRODUCT_ID)])

    def test_enumeration_failure_is_device_unavailable(self):
        class BadEnum(FakeHid):
            def enumerate(self, vid=None, pid=None):
                raise OSError("enum failed")

        with self.assertRaises(protocol.DeviceUnavailable) as ctx:
            protocol.list_wired_interfaces(BadEnum())
        self.assertNotIsInstance(ctx.exception, protocol.HidBackendUnavailable)

    def test_missing_backend_has_distinct_error(self):
        with mock.patch.dict(sys.modules, {"hid": None}):
            with self.assertRaises(protocol.HidBackendUnavailable):
                protocol._load_hid()


class BatteryTests(unittest.TestCase):
    def _entry(self, **overrides):
        entry = {
            "vendor_id": RECEIVER_VID, "product_id": RECEIVER_PID, "usage_page": 0xFF00,
            "usage": 0x01, "interface_number": 1, "path": b"dongle",
        }
        entry.update(overrides)
        return entry

    def test_receiver_filter(self):
        module = FakeHid(entries=[self._entry(), self._entry(usage_page=0xFF87),
                                  self._entry(usage=0x02), self._entry(interface_number=2)])
        found = protocol.list_receivers(module)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["path"], b"dongle")

    def test_receiver_enumeration_failure_is_silent(self):
        class BadEnum(FakeHid):
            def enumerate(self, vid=None, pid=None):
                raise OSError("gone")

        self.assertEqual(protocol.list_receivers(BadEnum()), [])

    def test_battery_query_and_parse(self):
        class BatteryHandle:
            def __init__(self, percent):
                self.reply = bytearray(64)
                self.reply[0] = RECEIVER_USAGE_ID
                self.reply[1] = BATTERY_QUERY
                self.reply[14] = percent
                self.writes = []
                self.written = False
                self.closed = False
                self.open_path_calls = []
                self.read_timeouts = []

            def open_path(self, path):
                self.open_path_calls.append(path)

            def read(self, size, timeout_ms):
                if timeout_ms <= 0:
                    raise AssertionError("hidapi treats timeout 0 as an infinite wait")
                self.read_timeouts.append(timeout_ms)
                if not self.written:
                    return b""
                return bytes(self.reply)

            def write(self, data):
                self.writes.append(bytes(data))
                self.written = True
                return len(data)

            def close(self):
                self.closed = True

        for percent, wanted in ((87, 87), (0, None), (101, None)):
            with self.subTest(percent=percent):
                handle = BatteryHandle(percent)
                module = FakeHid(handle)
                result = protocol.read_receiver_battery(self._entry(), hid_module=module, timeout_ms=30)
                self.assertEqual(result, wanted)
                self.assertEqual(handle.open_path_calls, [b"dongle"])
                self.assertTrue(all(timeout > 0 for timeout in handle.read_timeouts))
                self.assertEqual(len(handle.writes[0]), 64)
                self.assertEqual(handle.writes[0][:2], bytes((RECEIVER_USAGE_ID, BATTERY_QUERY)))
                self.assertTrue(handle.closed)

    def test_battery_failure_is_silent(self):
        with mock.patch.object(FakeHid, "device", side_effect=OSError("open failed")):
            self.assertIsNone(
                protocol.read_receiver_battery(self._entry(), hid_module=FakeHid(), timeout_ms=5)
            )
        class RefusingHandle(FakeHandle):
            def open_path(self, path):
                raise OSError("busy")

        handle = RefusingHandle()
        self.assertIsNone(
            protocol.read_receiver_battery(
                self._entry(), hid_module=FakeHid(handle), timeout_ms=5
            )
        )
        self.assertTrue(handle.closed)


if __name__ == "__main__":
    unittest.main()
