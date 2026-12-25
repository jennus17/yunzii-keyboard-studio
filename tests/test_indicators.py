import sys
import threading
import time
import unittest
from unittest import mock

from tests.test_ui import TkTestCase, pump_until
from yunzii_light.app import KEY_LEFT, KEY_UNIT, LightStudioApp
from yunzii_light import indicator_status
from yunzii_light.indicator_status import (
    IndicatorState,
    SystemIndicatorProvider,
    read_caps_lock,
)
from yunzii_light.protocol import (
    PRODUCT_ID,
    RECEIVER_PID,
    RECEIVER_VID,
    VENDOR_ID,
)
from yunzii_light.service import LightService


class IndicatorProviderTests(unittest.TestCase):
    def test_defaults_are_unknown_not_off(self):
        state = IndicatorState()
        self.assertIsNone(state.caps_lock)
        self.assertIsNone(state.win_locked)
        self.assertIsNone(state.link_24g)
        self.assertIsNone(state.bluetooth)

    @unittest.skipUnless(sys.platform == "win32", "Windows toggle API")
    def test_real_caps_reader_returns_a_bool(self):
        self.assertIsInstance(read_caps_lock(), bool)

    def test_caps_reader_uses_persistent_toggle_state_not_async_burst(self):
        class User32:
            async_calls = 0

            def GetAsyncKeyState(self, vk):
                self.async_calls += 1
                return 0x0001

            def GetKeyState(self, vk):
                if vk != 0x14:
                    raise AssertionError("VK_CAPITAL was not requested")
                return 0x0001

        api = User32()
        with mock.patch.object(indicator_status.sys, "platform", "win32"):
            self.assertTrue(read_caps_lock(api))
            self.assertTrue(read_caps_lock(api))
        self.assertEqual(api.async_calls, 0)

    def test_caps_reader_reports_unknown_if_per_thread_state_fails(self):
        class BrokenUser32:
            def GetKeyState(self, vk):
                raise OSError("GetKeyState unavailable")

        with mock.patch.object(indicator_status.sys, "platform", "win32"):
            self.assertIsNone(read_caps_lock(BrokenUser32()))

    def test_real_caps_and_receiver_are_reported(self):
        scans = []
        entries = [
            {"vendor_id": RECEIVER_VID, "product_id": RECEIVER_PID,
             "product_string": "YUNZII B75 PRO MAX 2.4G"},
            {"vendor_id": VENDOR_ID, "product_id": PRODUCT_ID,
             "product_string": "YUNZII B75 PRO MAX Keyboard"},
        ]
        provider = SystemIndicatorProvider(
            link_ttl=60,
            hid_enumerate=lambda: scans.append(1) or entries,
            caps_reader=lambda: True,
        )
        state = provider.read()
        self.assertTrue(state.caps_lock)
        self.assertTrue(state.link_24g)
        self.assertFalse(state.bluetooth)
        self.assertIsNone(state.win_locked)
        self.assertEqual(len(scans), 1)

    def test_link_scan_is_cached_but_caps_is_polled_every_time(self):
        caps = [True]
        scans = []
        provider = SystemIndicatorProvider(
            link_ttl=60,
            hid_enumerate=lambda: scans.append(1) or [],
            caps_reader=lambda: caps[0],
        )
        self.assertTrue(provider.read().caps_lock)
        caps[0] = False
        self.assertFalse(provider.read().caps_lock)
        self.assertEqual(len(scans), 1)
        provider._next_link_scan = 0.0
        self.assertFalse(provider.read().link_24g)
        self.assertEqual(len(scans), 2)

    def test_other_yunzii_b75_interface_reports_bluetooth(self):
        entries = [
            {"vendor_id": VENDOR_ID, "product_id": PRODUCT_ID,
             "product_string": "YUNZII B75 PRO MAX Keyboard"},
            {"vendor_id": 0x1234, "product_id": 0x5678,
             "product_string": "YUNZII B75 PRO MAX BT"},
        ]
        provider = SystemIndicatorProvider(
            link_ttl=60, hid_enumerate=lambda: entries, caps_reader=lambda: False
        )
        state = provider.read()
        self.assertFalse(state.link_24g)
        self.assertTrue(state.bluetooth)

    def test_failed_enumeration_stays_unknown(self):
        def fail():
            raise OSError("HID backend unavailable")

        provider = SystemIndicatorProvider(link_ttl=60, hid_enumerate=fail,
                                            caps_reader=lambda: False)
        state = provider.read()
        self.assertIsNone(state.link_24g)
        self.assertIsNone(state.bluetooth)
        self.assertFalse(state.caps_lock)

    def test_failed_caps_reader_is_unknown_while_links_still_work(self):
        def fail():
            raise OSError("GetKeyState unavailable")

        entries = [{"vendor_id": RECEIVER_VID, "product_id": RECEIVER_PID,
                    "product_string": "YUNZII B75 PRO MAX 2.4G"}]
        provider = SystemIndicatorProvider(link_ttl=60, hid_enumerate=lambda: entries,
                                            caps_reader=fail)
        state = provider.read()
        self.assertIsNone(state.caps_lock)
        self.assertTrue(state.link_24g)

    def test_background_link_scan_does_not_block_reads_and_publishes_when_done(self):
        started = threading.Event()
        release = threading.Event()
        scans = []
        entries = [{"vendor_id": RECEIVER_VID, "product_id": RECEIVER_PID,
                    "product_string": "YUNZII B75 PRO MAX 2.4G"}]

        def enumerate_links():
            scans.append(1)
            started.set()
            release.wait(2)
            return entries

        provider = SystemIndicatorProvider(
            link_ttl=60,
            hid_enumerate=enumerate_links,
            caps_reader=lambda: True,
            background_links=True,
        )
        before = time.monotonic()
        state = provider.read()
        self.assertLess(time.monotonic() - before, 0.2)
        self.assertTrue(started.wait(1))
        self.assertIsNone(state.link_24g)  # unknown, never a fabricated "off"
        release.set()
        deadline = time.monotonic() + 1
        while provider.read().link_24g is not True and time.monotonic() < deadline:
            time.sleep(0.005)
        state = provider.read()
        self.assertTrue(state.link_24g)
        self.assertFalse(state.bluetooth)
        self.assertEqual(len(scans), 1)

    def test_slow_background_scan_is_not_started_twice(self):
        started = threading.Event()
        release = threading.Event()
        scans = []

        def enumerate_links():
            scans.append(1)
            started.set()
            release.wait(2)
            return []

        provider = SystemIndicatorProvider(
            link_ttl=60,
            hid_enumerate=enumerate_links,
            caps_reader=lambda: False,
            background_links=True,
        )
        provider.read()
        self.assertTrue(started.wait(1))
        provider._next_link_scan = 0.0
        provider.read()
        self.assertEqual(len(scans), 1)
        release.set()
        deadline = time.monotonic() + 1
        while provider._link_scanning and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertFalse(provider._link_scanning)

    def test_close_waits_for_an_in_flight_background_scan(self):
        started = threading.Event()
        release = threading.Event()

        def enumerate_links():
            started.set()
            release.wait(2)
            return []

        provider = SystemIndicatorProvider(
            link_ttl=60,
            hid_enumerate=enumerate_links,
            caps_reader=lambda: False,
            background_links=True,
        )
        provider.read()
        self.assertTrue(started.wait(1))
        timer = threading.Timer(0.03, release.set)
        timer.start()
        try:
            before = time.monotonic()
            provider.close()
            elapsed = time.monotonic() - before
            self.assertGreaterEqual(elapsed, 0.02)
            self.assertFalse(provider._link_scanning)
        finally:
            release.set()
            timer.cancel()


class ChangingProvider:
    def __init__(self, state):
        self.state = state
        self.calls = 0

    def read(self):
        self.calls += 1
        return self.state


class BrokenProvider:
    def __init__(self):
        self.calls = 0

    def read(self):
        self.calls += 1
        raise OSError("enumeration disappeared")


class IndicatorUiTests(TkTestCase):
    def _make(self, provider):
        service = LightService(demo=True, poll_interval=0.05)
        self.app = LightStudioApp(self.root, service, indicator_provider=provider)
        self.app.start()
        self.assertTrue(pump_until(self.root, lambda: self.app.mode == "connected"))
        return self.app

    def _states_in(self, app, label):
        canvas = app.canvas
        return {
            canvas.itemcget(item, "fill").upper()
            for item in canvas.find_withtag(f"status_{label}")
            if canvas.type(item) == "oval"
        }

    def test_title_and_status_leds_follow_the_live_provider(self):
        provider = ChangingProvider(IndicatorState(
            caps_lock=True, win_locked=None, link_24g=False, bluetooth=True
        ))
        app = self._make(provider)
        self.assertTrue(pump_until(self.root, lambda: self.app._indicator_state == provider.state))
        self.assertEqual(self.root.title(), "Yunzii Keyboard Studio")

        canvas = app.canvas
        self.assertIn("#4ED7AA", self._states_in(app, "CAPS"))
        self.assertNotIn("#59DB8D", self._states_in(app, "2.4G"))
        self.assertIn("#5DA9FF", self._states_in(app, "BT"))
        # WIN is deliberately hollow: the firmware flag is not host-readable.
        self.assertIn("#0A1623", self._states_in(app, "WIN"))
        self.assertIn("#6A839C", {
            canvas.itemcget(item, "outline").upper()
            for item in canvas.find_withtag("status_WIN")
            if canvas.type(item) == "oval"
        })

        # The indicator block lives in the gap to the right of the main keys,
        # not down in the empty corner of the case.
        x1, _, x2, _ = canvas.bbox("status_indicator")
        indicator_x = KEY_LEFT + 15.0 + 15.25 * KEY_UNIT
        self.assertAlmostEqual((x1 + x2) / 2, indicator_x, delta=1.0)
        self.assertGreater((x1 + x2) / 2, KEY_LEFT + 15.0 + 14.5 * KEY_UNIT)

        provider.state = IndicatorState(
            caps_lock=False, win_locked=None, link_24g=True, bluetooth=False
        )
        self.assertTrue(pump_until(self.root, lambda: self.app._indicator_state == provider.state))
        self.assertNotIn("#4ED7AA", self._states_in(app, "CAPS"))
        self.assertIn("#59DB8D", self._states_in(app, "2.4G"))
        self.assertNotIn("#5DA9FF", self._states_in(app, "BT"))
        self.assertGreaterEqual(provider.calls, 2)

    def test_indicator_reader_error_leaves_unknown_lights_and_keeps_polling(self):
        provider = BrokenProvider()
        app = self._make(provider)
        self.assertTrue(pump_until(self.root, lambda: provider.calls >= 2))
        self.assertEqual(app._indicator_state, IndicatorState())
        self.assertTrue(app._indicator_after_id)
        self.assertNotIn("#4ED7AA", self._states_in(app, "CAPS"))


if __name__ == "__main__":
    unittest.main()
