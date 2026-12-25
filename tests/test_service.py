import queue
import time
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
from yunzii_light.service import DemoDevice, LightService
from tests.test_lcd import LcdEchoTransport
from yunzii_light import lcd_protocol as lcdp


WIRED = {
    "vendor_id": VENDOR_ID,
    "product_id": PRODUCT_ID,
    "usage_page": WIRED_USAGE_PAGE,
    "usage": WIRED_USAGE,
    "interface_number": 1,
    "path": b"wired",
}
RECEIVER = {
    "vendor_id": RECEIVER_VID,
    "product_id": RECEIVER_PID,
    "usage_page": 0xFF00,
    "usage": 0x01,
    "interface_number": 1,
    "path": b"dongle",
}


def wait_for(service, predicate, timeout=3.0, seen=None):
    """Wait for the next event matching predicate while draining the queue."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            event = service.events.get(timeout=min(0.05, max(0.001, deadline - time.monotonic())))
        except queue.Empty:
            continue
        if seen is not None:
            seen.append(event)
        if predicate(event):
            return event
    raise AssertionError(f"Timed out waiting for service event; seen={seen!r}")


class FakeViaDevice:
    def __init__(self, state=None):
        self.state = state.copy() if state else LightState(brightness=180, effect=5, speed=120, hue=20, saturation=220)
        self.protocol_version = 0x000C
        self.closed = False
        self.saved_count = 0
        self.fail_on = None
        self.calls = []

    def check(self, operation):
        self.calls.append(operation)
        if self.fail_on is not None:
            exc, self.fail_on = self.fail_on, None
            raise exc

    def handshake(self):
        self.check("handshake")
        return self.protocol_version

    def get_state(self):
        self.check("get_state")
        return self.state.copy()

    def set_brightness(self, value):
        self.check("set_brightness")
        self.state.brightness = value

    def set_effect(self, value):
        self.check("set_effect")
        self.state.effect = value

    def set_speed(self, value):
        self.check("set_speed")
        self.state.speed = value

    def set_color(self, hue, saturation):
        self.check("set_color")
        self.state.hue = hue
        self.state.saturation = saturation

    def save(self):
        self.check("save")
        self.saved_count += 1

    def close(self):
        self.closed = True


class FakeHid:
    """Only enough hidapi surface for enumeration and receiver battery reads."""

    def __init__(self, entries=(), handles=None):
        self.entries = list(entries)
        self.handles = dict(handles or {})
        self.calls = []
        self.device_calls = []
        self.open_paths = []

    def enumerate(self, vid=None, pid=None):
        self.calls.append((vid, pid))
        return [
            entry for entry in self.entries
            if entry.get("vendor_id") == vid and entry.get("product_id") == pid
        ]

    def device(self, *args, **kwargs):
        # hidapi 0.16 opens handles separately: device().open_path(path).
        if args or kwargs:
            raise TypeError("hid.device() takes no open parameters; use open_path(path)")
        self.device_calls.append((args, kwargs))
        return FakeHidOpener(self)


class FakeHidOpener:
    """Mirror hidapi's two-step open so patched code paths are really covered."""

    def __init__(self, owner):
        self.owner = owner
        self.handle = None

    def open_path(self, path):
        self.owner.open_paths.append(path)
        self.handle = self.owner.handles[path]

    def read(self, size, timeout_ms):
        if self.handle is None:
            raise OSError("not open")
        return self.handle.read(size, timeout_ms)

    def write(self, data):
        if self.handle is None:
            raise OSError("not open")
        return self.handle.write(data)

    def close(self):
        if self.handle is not None:
            self.handle.close()


class FakeBatteryHandle:
    def __init__(self, percent=87):
        self.percent = percent
        self.writes = []
        self.closed = False
        self.reads = 0
        self.written = False
        self.read_timeouts = []

    def read(self, size, timeout_ms):
        if timeout_ms <= 0:
            raise AssertionError("hidapi treats timeout 0 as an infinite wait")
        self.read_timeouts.append(timeout_ms)
        self.reads += 1
        if not self.written:
            return b""
        reply = bytearray(64)
        reply[0] = RECEIVER_USAGE_ID
        reply[1] = BATTERY_QUERY
        reply[14] = self.percent
        return bytes(reply)

    def write(self, data):
        self.writes.append(bytes(data))
        self.written = True
        return len(data)

    def close(self):
        self.closed = True


def fast_service(**kwargs):
    params = dict(scan_interval=0.05, poll_interval=0.05, battery_interval=60.0, request_timeout_ms=30)
    params.update(kwargs)
    return LightService(**params)


class DemoTests(unittest.TestCase):
    def test_demo_device_model(self):
        device = DemoDevice()
        original = device.state.copy()
        self.assertEqual(device.handshake(), 0x000C)
        device.set_brightness(10)
        device.set_effect(2)
        device.set_speed(30)
        device.set_color(40, 50)
        device.save()
        self.assertEqual(device.state, LightState(brightness=10, effect=2, speed=30, hue=40, saturation=50))
        self.assertEqual(device.saved_count, 1)
        self.assertNotEqual(original, device.state)
        device.close()
        self.assertTrue(device.closed)
        with self.assertRaises(ValueError):
            device.set_brightness(256)

    def test_demo_service_connects_applies_and_saves(self):
        service = LightService(demo=True, poll_interval=0.05)
        self.addCleanup(service.close)
        service.start()
        connected = wait_for(service, lambda e: e.get("mode") == "connected")
        self.assertTrue(connected["demo"])
        self.assertEqual(connected["protocol"], "0x000C")
        self.assertEqual(connected["state"]["effect"], 5)
        self.assertEqual(connected["state"]["brightness"], 215)
        service.set_field("brightness", 44)
        service.set_field("effect", 9)
        service.set_field("speed", 88)
        service.set_field("hue", 99)
        service.set_field("saturation", 111)
        service.save()
        saved = wait_for(service, lambda e: e.get("type") == "saved")
        self.assertTrue(saved["demo"])
        self.assertTrue(service.is_alive)
        service.close()
        self.assertFalse(service.is_alive)

    def test_invalid_field_is_rejected(self):
        service = LightService(demo=True)
        self.addCleanup(service.close)
        with self.assertRaises(KeyError):
            service.set_field("definitely_not_lighting", 1)


class WiredServiceTests(unittest.TestCase):
    def test_commands_use_fifo_and_save_after_all_fields(self):
        initial = LightState(brightness=180, effect=5, speed=120, hue=20, saturation=220)
        created = []
        hid = FakeHid([WIRED])

        def factory(info, timeout_ms):
            device = FakeViaDevice(initial)
            created.append(device)
            return device

        service = fast_service(hid_module=hid, factory=factory)
        self.addCleanup(service.close)
        service.start()
        connected = wait_for(service, lambda e: e.get("mode") == "connected")
        self.assertEqual(connected["state"], initial.as_dict())
        self.assertEqual(connected["protocol"], "0x000C")
        self.assertFalse(connected["demo"])
        self.assertEqual(len(created), 1)

        service.set_field("brightness", 51)
        service.set_field("effect", 4)
        service.set_field("speed", 99)
        service.set_field("hue", 100)
        service.set_field("saturation", 111)
        service.save()
        wait_for(service, lambda e: e.get("type") == "saved")
        device = created[0]
        self.assertEqual(device.state, LightState(brightness=51, effect=4, speed=99, hue=100, saturation=111))
        self.assertEqual(device.saved_count, 1)
        # Every individual colour write must preserve the other component.
        color_calls = [call for call in device.calls if call == "set_color"]
        self.assertEqual(len(color_calls), 2)

        service.set_field("brightness", 999)
        service.set_field("speed", -5)
        service.save()
        wait_for(service, lambda e: e.get("type") == "saved")
        self.assertEqual(device.state.brightness, 255)
        self.assertEqual(device.state.speed, 0)
        self.assertEqual(device.saved_count, 2)

    def test_poll_picks_up_hardware_side_changes(self):
        device = FakeViaDevice()
        hid = FakeHid([WIRED])
        service = fast_service(hid_module=hid, factory=lambda info, timeout: device)
        self.addCleanup(service.close)
        service.start()
        wait_for(service, lambda e: e.get("mode") == "connected")
        device.state.effect = 7
        device.state.speed = 200
        changed = wait_for(
            service,
            lambda e: e.get("mode") == "connected" and e["state"].get("effect") == 7,
        )
        self.assertEqual(changed["state"]["speed"], 200)
        self.assertFalse(device.closed)

    def test_unplug_reconnects_automatically_and_refresh_works(self):
        seen = []

        def factory(info, timeout_ms):
            state = LightState(effect=1 if len(seen) == 0 else 9, brightness=150)
            device = FakeViaDevice(state)
            seen.append(device)
            return device

        hin = FakeHid([WIRED])
        service = fast_service(hid_module=hin, factory=factory)
        self.addCleanup(service.close)
        service.start()
        wait_for(service, lambda e: e.get("mode") == "connected")
        first = seen[0]
        first.fail_on = protocol.TransportDisconnected("The keyboard was unplugged")
        lost = wait_for(service, lambda e: e.get("mode") == "disconnected" and e.get("reason") == "lost")
        self.assertIn("unplugged", lost["detail"])
        self.assertTrue(first.closed)
        reconnected = wait_for(service, lambda e: e.get("mode") == "connected")
        self.assertEqual(reconnected["state"]["effect"], 9)
        self.assertGreaterEqual(len(seen), 2)
        self.assertTrue(service.is_alive)

        count_before_refresh = len(seen)
        service.reconnect_now()
        refresh_lost = wait_for(service, lambda e: e.get("mode") == "disconnected" and e.get("reason") == "lost")
        self.assertIn("Refreshing", refresh_lost["detail"])
        wait_for(service, lambda e: e.get("mode") == "connected")
        self.assertGreater(len(seen), count_before_refresh)

    def test_handshake_failure_is_reported_and_candidate_closed(self):
        created = []

        def factory(info, timeout_ms):
            device = FakeViaDevice()
            device.fail_on = protocol.ProtocolError("test handshake refusal")
            created.append(device)
            return device

        service = fast_service(hid_module=FakeHid([WIRED]), factory=factory, scan_interval=0.2)
        self.addCleanup(service.close)
        service.start()
        event = wait_for(service, lambda e: e.get("mode") == "error")
        self.assertEqual(event["reason"], "handshake_failed")
        self.assertIn("test handshake refusal", event["detail"])
        self.assertTrue(created[0].closed)
        self.assertTrue(service.is_alive)

    def test_unanswered_wired_endpoint_in_24g_mode_is_explained_then_auto_reconnects(self):
        battery = FakeBatteryHandle(73)
        hid = FakeHid([WIRED, RECEIVER], {b"dongle": battery})
        created = []

        def factory(info, timeout_ms):
            device = FakeViaDevice()
            if not created:
                device.fail_on = protocol.ProtocolError("wired endpoint inactive in wireless mode")
            created.append(device)
            return device

        service = fast_service(hid_module=hid, factory=factory, scan_interval=0.05)
        self.addCleanup(service.close)
        service.start()
        event = wait_for(service, lambda e: e.get("mode") == "error")
        self.assertEqual(event["reason"], "wired_inactive")
        self.assertTrue(event["receiver_present"])
        self.assertEqual(event["battery"], 73)
        self.assertIn("wireless mode", event["detail"])
        self.assertTrue(created[0].closed)
        self.assertGreaterEqual(len(battery.writes), 1)

        # Once the keyboard's mode switch selects USB, the next scan connects
        # normally without the user reopening the application.
        connected = wait_for(service, lambda e: e.get("mode") == "connected")
        self.assertFalse(connected["receiver_present"])
        self.assertEqual(len(created), 2)
        self.assertTrue(service.is_alive)

    def test_enumeration_failure_is_not_called_a_missing_driver(self):
        class ExplodingHid(FakeHid):
            def enumerate(self, vid=None, pid=None):
                raise OSError("USB service unavailable")

        service = fast_service(hid_module=ExplodingHid(), scan_interval=0.2)
        self.addCleanup(service.close)
        service.start()
        event = wait_for(service, lambda e: e.get("mode") == "error")
        self.assertEqual(event["reason"], "enumeration_failed")
        self.assertIn("USB service unavailable", event["detail"])
        self.assertTrue(service.is_alive)

    def test_missing_backend_reports_hid_unavailable(self):
        with mock.patch(
            "yunzii_light.service.list_wired_interfaces",
            side_effect=protocol.HidBackendUnavailable("The hidapi package is not installed."),
        ):
            service = fast_service(hid_module=object(), scan_interval=0.2)
            self.addCleanup(service.close)
            service.start()
            event = wait_for(service, lambda e: e.get("mode") == "error")
        self.assertEqual(event["reason"], "hid_unavailable")
        self.assertIn("hidapi", event["detail"])


class DisconnectedServiceTests(unittest.TestCase):
    def test_receiver_battery_is_reported_and_manual_rescan_connects(self):
        battery = FakeBatteryHandle(87)
        hid = FakeHid([RECEIVER], {b"dongle": battery})
        created = []

        def factory(info, timeout_ms):
            device = FakeViaDevice()
            created.append(device)
            return device

        service = fast_service(hid_module=hid, factory=factory, scan_interval=0.05)
        self.addCleanup(service.close)
        service.start()
        status = wait_for(service, lambda e: e.get("mode") == "disconnected")
        self.assertTrue(status["receiver_present"])
        self.assertEqual(status["battery"], 87)
        self.assertEqual(status["reason"], "no_device")
        self.assertEqual(len(battery.writes), 1)
        self.assertEqual(len(battery.writes[0]), 64)
        self.assertEqual(battery.writes[0][:2], bytes((RECEIVER_USAGE_ID, BATTERY_QUERY)))
        self.assertTrue(battery.closed)
        self.assertEqual(hid.open_paths, [b"dongle"])
        self.assertTrue(battery.read_timeouts)
        self.assertTrue(all(timeout > 0 for timeout in battery.read_timeouts))
        self.assertEqual(created, [])
        self.assertTrue(any(call == (RECEIVER_VID, RECEIVER_PID) for call in hid.calls))

        hid.entries.append(WIRED)
        service.reconnect_now()
        wait_for(service, lambda e: e.get("mode") == "scanning")
        connected = wait_for(service, lambda e: e.get("mode") == "connected")
        self.assertEqual(connected["protocol"], "0x000C")
        self.assertEqual(len(created), 1)

    def test_no_device_has_helpful_snapshot(self):
        service = fast_service(hid_module=FakeHid([]))
        self.addCleanup(service.close)
        service.start()
        status = wait_for(service, lambda e: e.get("mode") == "disconnected")
        self.assertEqual(status["reason"], "no_device")
        self.assertFalse(status["receiver_present"])
        self.assertIsNone(status["battery"])

    def test_reconnect_requests_while_unplugged_are_harmless(self):
        service = fast_service(hid_module=FakeHid([]), scan_interval=0.2)
        self.addCleanup(service.close)
        service.start()
        wait_for(service, lambda e: e.get("mode") == "disconnected")
        service.reconnect_now()
        wait_for(service, lambda e: e.get("mode") == "scanning")
        status = wait_for(service, lambda e: e.get("mode") == "disconnected")
        self.assertEqual(status["reason"], "no_device")
        service.close()
        self.assertFalse(service.is_alive)


class LcdServiceTests(unittest.TestCase):
    def _wired_service(self, initial=None):
        created = []
        hid = FakeHid([WIRED])

        def factory(_info, _timeout_ms):
            device = FakeViaDevice(initial)
            device.transport = LcdEchoTransport()
            created.append(device)
            return device

        service = fast_service(hid_module=hid, factory=factory)
        self.addCleanup(service.close)
        service.start()
        wait_for(service, lambda event: event.get("mode") == "connected")
        return service, created

    def test_page_and_clock_jobs_use_the_real_lcd_sender_in_background(self):
        service, devices = self._wired_service()
        transport = devices[0].transport
        service.lcd_set_page("home")
        seen = []
        done = wait_for(
            service,
            lambda event: event.get("type") == "lcd_done" and event.get("action") == "page",
            seen=seen,
        )
        self.assertEqual(done["title"], "screen change")
        started = [e for e in seen if e.get("type") == "lcd_started"]
        self.assertEqual(started[0]["total"], 2)
        self.assertEqual(len(transport.writes), 2)
        self.assertEqual(transport.writes[0], lcdp.tx_page("home")[0].frame)
        progress = [e for e in seen if e.get("type") == "lcd_progress"]
        self.assertEqual(progress[-1]["done"], progress[-1]["total"])
        self.assertFalse(service.lcd_busy)

        service.lcd_sync_clock()
        wait_for(
            service,
            lambda event: event.get("type") == "lcd_done" and event.get("action") == "clock",
        )
        self.assertEqual(len(transport.writes), 8)
        self.assertEqual(transport.writes[2][:4], bytes.fromhex("40 00 00 07"))
        # The service still serves normal lighting requests after the LCD job.
        service.set_field("brightness", 77)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and devices[0].state.brightness != 77:
            time.sleep(0.01)
        self.assertEqual(devices[0].state.brightness, 77)

    def test_picture_upload_is_queued_and_reports_completion(self):
        service, devices = self._wired_service()
        pixels = bytes((i * 13) % 256 for i in range(lcdp.LCD_FRAME_BYTES))
        self.assertEqual(len(pixels), 30720)
        service.lcd_upload_picture(pixels, title="holiday.png")
        seen = []
        done = wait_for(
            service,
            lambda event: event.get("type") == "lcd_done" and event.get("action") == "upload_picture",
            seen=seen,
        )
        self.assertEqual(done["title"], "holiday.png")
        self.assertFalse(done["demo"])
        started = [e for e in seen if e.get("type") == "lcd_started"]
        self.assertEqual(len(started), 1)
        self.assertEqual(started[0]["total"], 552)
        progress = [e for e in seen if e.get("type") == "lcd_progress"]
        self.assertGreaterEqual(len(progress), 2)
        self.assertEqual(progress[0]["done"], 1)
        self.assertEqual((progress[-1]["done"], progress[-1]["total"]), (552, 552))
        transport = devices[0].transport
        self.assertEqual(len(transport.writes), 552)
        self.assertEqual(transport.writes[0], lcdp.tx_picture(pixels)[0].frame)
        self.assertEqual(service._lcd_steps({"action": "upload_gif", "frames": (pixels,), "fps": 8})[-2:], lcdp.tx_page("gif"))
        self.assertEqual(service._lcd_steps({"action": "delete_picture"}), lcdp.tx_clear_picture())
        self.assertFalse(service.lcd_busy)

    def test_demo_lcd_jobs_never_create_an_lcd_sender_and_finish(self):
        service = LightService(demo=True, poll_interval=0.05)
        self.addCleanup(service.close)
        service.start()
        wait_for(service, lambda event: event.get("mode") == "connected")
        service.lcd_set_page("gif")
        seen = []
        done = wait_for(service, lambda event: event.get("type") == "lcd_done", seen=seen)
        self.assertTrue(done["demo"])
        self.assertEqual(done["action"], "page")
        started = [e for e in seen if e.get("type") == "lcd_started"]
        self.assertTrue(started[0]["demo"])
        self.assertEqual(started[0]["total"], 2)
        self.assertGreaterEqual(len([e for e in seen if e.get("type") == "lcd_progress"]), 1)
        service.lcd_sync_clock()
        wait_for(service, lambda event: event.get("action") == "clock")
        self.assertFalse(service.lcd_busy)

    def test_clear_gif_uses_the_dedicated_vendor_command(self):
        service, devices = self._wired_service()
        transport = devices[0].transport
        service.lcd_clear_gif()
        seen = []
        done = wait_for(
            service,
            lambda event: event.get("type") == "lcd_done" and event.get("action") == "delete_gif",
            seen=seen,
        )
        self.assertEqual(done["title"], "GIF removal")
        self.assertEqual(transport.writes, [step.frame for step in lcdp.tx_clear_gif()])
        started = [e for e in seen if e.get("type") == "lcd_started"]
        self.assertEqual(started[0]["total"], 4)
        self.assertFalse(service.lcd_busy)

    def test_cancel_interrupts_gif_upload_and_keeps_the_keyboard_connected(self):
        service, devices = self._wired_service()
        transport = devices[0].transport
        pixels = bytes(lcdp.LCD_FRAME_BYTES)
        service.lcd_upload_gif([pixels], 20, title="slow.gif")
        wait_for(service, lambda event: event.get("type") == "lcd_progress")
        self.assertTrue(service.lcd_busy)
        self.assertTrue(service.lcd_cancel())
        seen = []
        cancelled = wait_for(
            service,
            lambda event: event.get("type") == "lcd_cancelled",
            timeout=1.5,
            seen=seen,
        )
        self.assertEqual(cancelled["action"], "upload_gif")
        self.assertEqual(cancelled["title"], "slow.gif")
        self.assertIn("may be incomplete", cancelled["message"])
        self.assertFalse(service.lcd_busy)
        # Stop happens after a completed ACK, long before all ~960 packets.
        self.assertGreaterEqual(len(transport.writes), 1)
        self.assertLess(len(transport.writes), 20)
        writes_after_cancel = len(transport.writes)
        time.sleep(0.05)
        self.assertEqual(len(transport.writes), writes_after_cancel)
        # Cancellation is not an unplug: normal VIA traffic keeps working.
        service.set_field("brightness", 77)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and devices[0].state.brightness != 77:
            time.sleep(0.01)
        self.assertEqual(devices[0].state.brightness, 77)
        self.assertFalse(any(e.get("type") == "lcd_error" for e in seen))
        self.assertTrue(service.is_alive)

    def test_cancel_without_an_active_lcd_job_is_a_no_op(self):
        service = LightService(demo=True)
        self.addCleanup(service.close)
        self.assertFalse(service.lcd_cancel())

    def test_lcd_jobs_without_a_wired_endpoint_explain_what_to_do(self):
        service = fast_service(hid_module=FakeHid([]))
        self.addCleanup(service.close)
        service.start()
        wait_for(service, lambda event: event.get("mode") == "disconnected")
        service.lcd_set_page("home")
        error = wait_for(service, lambda event: event.get("type") == "lcd_error")
        self.assertIn("USB-C", error["message"])
        self.assertEqual(error["action"], "page")
        self.assertEqual(error["title"], "screen change")
        self.assertFalse(service.lcd_busy)

    def test_public_lcd_input_validation(self):
        service = LightService(demo=True)
        self.addCleanup(service.close)
        with self.assertRaises(KeyError):
            service.lcd_set_page("firmware")
        with self.assertRaises(ValueError):
            service.lcd_upload_picture(b"tiny")
        with self.assertRaises(ValueError):
            service.lcd_upload_gif([bytes(lcdp.LCD_FRAME_BYTES)], 0)
        with self.assertRaises(ValueError):
            service.lcd_upload_gif([b"tiny"], 10)


if __name__ == "__main__":
    unittest.main()
