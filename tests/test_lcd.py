"""Tests for the LCD packet language, image preparation, and reliable transport."""

from __future__ import annotations

import datetime as dt
import tempfile
import unittest
from collections import deque
from pathlib import Path

from PIL import Image

from yunzii_light import lcd_image, lcd_protocol as p, protocol
from yunzii_light.lcd_device import ACK_BUSY, ACK_OK, LcdCancelled, LcdDevice
from tests.test_protocol import FakeHid, FakeHandle


class LcdFrameTests(unittest.TestCase):
    def test_crc16_known_vector(self):
        self.assertEqual(p.crc16_modbus(b"123456789"), 0x4B37)

    def test_clock_and_date_reference_frames(self):
        steps = p.tx_time(dt.datetime(2026, 7, 1, 17, 4, 9))
        self.assertEqual(len(steps), 6)
        self.assertEqual(
            steps[0].frame[:14].hex(" ").upper(), "40 00 00 07 F6 02 00 A5 5A 09 00 03 C3 E1"
        )
        self.assertEqual(
            steps[1].frame[:10].hex(" ").upper(), "41 00 00 03 62 00 00 11 04 09"
        )
        self.assertEqual(steps[2].frame[:5], bytes.fromhex("42 00 00 38 7A"))
        self.assertEqual(steps[3].frame[7:14], bytes.fromhex("A5 5A 0A 00 04 01 50"))
        self.assertEqual(
            steps[4].frame[:11].hex(" ").upper(), "41 00 00 04 6A 00 00 1A 03 07 01"
        )
        self.assertEqual(steps[5].frame[:5], bytes.fromhex("42 00 00 38 7A"))
        self.assertTrue(all(len(step.frame) == 63 for step in steps))
        self.assertTrue(all(step.settle == 0 for step in steps))
        self.assertEqual([s.label for s in steps][:3], ["time announce", "time 17:04:09", "finish"])
        self.assertIn("date 2026-07-01", steps[4].label)

    def test_clock_can_refresh_multiple_rounds(self):
        one = p.tx_time(dt.datetime(2026, 1, 2, 3, 4, 5), rounds=1)
        three = p.tx_time(dt.datetime(2026, 1, 2, 3, 4, 5), rounds=3)
        self.assertEqual(len(three), len(one) * 3)
        self.assertEqual(three[:6], one)
        self.assertEqual(three[6], one[0])
        with self.assertRaises(ValueError):
            p.tx_time(rounds=0)

    def test_page_switches(self):
        expected = {"home": "A5 5A 0B", "picture": "A5 5A 0D", "gif": "A5 5A 0F"}
        for name, inner_prefix in expected.items():
            with self.subTest(name=name):
                steps = p.tx_page(name)
                self.assertEqual(len(steps), 2)
                frame = steps[0].frame
                self.assertEqual(len(frame), 63)
                self.assertEqual(frame[:4], bytes.fromhex("40 00 00 07"))
                self.assertEqual(frame[7], 0xA5)
                self.assertEqual(frame[7:12], bytes.fromhex(inner_prefix + " 00 00"))
                self.assertEqual(frame[12:14], p.crc16_modbus(frame[9:12]).to_bytes(2, "big"))
                self.assertEqual(
                    int.from_bytes(frame[4:6], "little"),
                    (sum(frame[:4]) + sum(frame[6:])) & 0xFFFF,
                )
                self.assertEqual(steps[1].frame[:5], bytes.fromhex("42 00 00 38 7A"))
        self.assertEqual(
            p.tx_page("home")[0].frame[:14].hex(" ").upper(),
            "40 00 00 07 53 01 00 A5 5A 0B 00 00 02 00",
        )
        self.assertNotEqual(p.tx_page("home")[0].frame[12:14], p.tx_page("gif")[0].frame[12:14])
        with self.assertRaises(ValueError):
            p.tx_page("bootloader")

    def test_picture_reference_frames_and_length(self):
        pixels = bytes(range(256)) * 120
        self.assertEqual(len(pixels), p.LCD_FRAME_BYTES)
        steps = p.tx_picture(pixels)
        self.assertEqual(len(steps), 552)
        self.assertEqual(
            steps[0].frame[:15].hex(" ").upper(), "40 00 00 08 CF 02 00 A5 5A 10 00 01 C5 B1 01"
        )
        self.assertEqual(
            steps[1].frame[:14].hex(" ").upper(), "41 00 00 07 21 03 00 A5 5A 0C 78 00 C3 93"
        )
        self.assertEqual(steps[2].frame[:4], bytes.fromhex("41 00 00 38"))
        self.assertEqual(
            int.from_bytes(steps[2].frame[4:6], "little"),
            (sum(steps[2].frame[:4]) + sum(steps[2].frame[6:])) & 0xFFFF,
        )
        self.assertEqual(steps[-2].frame[1:4], bytes.fromhex("E0 77 20"))
        self.assertEqual(steps[-1].frame[:5], bytes.fromhex("42 00 00 38 7A"))
        self.assertEqual(steps[0].settle, 0.3)
        self.assertEqual(steps[1].settle, 0.03)
        self.assertEqual(steps[2].settle, 0.0)
        self.assertTrue(all(len(step.frame) == 63 for step in steps))
        self.assertTrue(all(step.frame[0] in p.ALLOWED_OPS for step in steps))
        joins = b"".join(step.frame[7:63] for step in steps[2:-1])
        self.assertEqual(joins[: len(pixels)], pixels)
        self.assertFalse(any(joins[len(pixels) :]))

    def test_clear_gif_uses_the_vendor_verified_special_sequence(self):
        steps = p.tx_clear_gif()
        self.assertEqual(len(steps), 4)
        self.assertTrue(all(len(step.frame) == 63 for step in steps))
        self.assertTrue(all(step.settle == 0 for step in steps))
        self.assertEqual(steps[0].frame[:7].hex(" ").upper(), "40 00 00 09 71 01 00")
        self.assertEqual(
            steps[0].frame[7:16].hex(" ").upper(), "A5 5A 12 00 01 05 10 01 00"
        )
        self.assertEqual(steps[1].frame[:7].hex(" ").upper(), "42 00 00 38 7A 00 00")
        self.assertEqual(steps[2].frame[:7].hex(" ").upper(), "40 00 00 09 23 02 00")
        self.assertEqual(
            steps[2].frame[7:16].hex(" ").upper(), "A5 5A 13 00 02 C4 01 01 00"
        )
        self.assertEqual(steps[3].frame[:7].hex(" ").upper(), "42 00 00 38 7A 00 00")

    def test_picture_replace_prepends_delete(self):
        steps = p.tx_picture(bytes(p.LCD_FRAME_BYTES), replace=True)
        append = p.tx_picture(bytes(p.LCD_FRAME_BYTES))
        deletion = p.tx_clear_picture()
        self.assertEqual(len(steps), len(append) + len(deletion))
        self.assertEqual(steps[: len(deletion)], deletion)
        self.assertEqual(steps[len(deletion) :], append)
        with self.assertRaises(ValueError):
            p.tx_picture(b"short")

    def test_gif_layout_banks_fps_and_settles(self):
        frame = bytes(p.LCD_FRAME_BYTES)
        steps = p.tx_gif([frame] * 17, 20)
        self.assertEqual(len(steps), 9729)
        self.assertTrue(all(len(step.frame) == 63 for step in steps))
        self.assertEqual(sum(step.settle == 3.0 for step in steps), 2)  # frames 0 and 16
        # 15 short frame headers + 30 bank packets per frame + setup/count/rate.
        self.assertEqual(sum(step.settle == 0.03 for step in steps), 15 + 17 * 30 + 3)
        longest = max(step.settle for step in steps)
        self.assertEqual(longest, 3.0)
        last_bank_offsets = [
            int.from_bytes(s.frame[1:3], "little")
            for s in steps
            if s.label.startswith("gif frame 16 bank ")
        ]
        # 160x96 RGB565 = 30720 bytes = exactly 30 banks of 1024 bytes.
        self.assertEqual(len(last_bank_offsets), 570)  # 30 banks x 19 packets apiece
        self.assertLess(max(last_bank_offsets), 1024)
        self.assertIn(p.PK_GIF_RATE, steps[-2].frame[9:])
        self.assertIn(20, steps[-2].frame[9:])
        for bad in ((frame,) * 0, tuple([frame] * 161)):
            # Empty input and over-long lists both get rejected before transport.
            args = bad
            with self.assertRaises(ValueError):
                p.tx_gif(args, 10)
        for bad_fps in (0, 61, True, "10"):
            with self.subTest(bad_fps=bad_fps):
                with self.assertRaises(ValueError):
                    p.tx_gif([frame], bad_fps)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            p.tx_gif([b"x"], 10)

    def test_allowlist_blocks_unsafe_operations(self):
        for op in (0x43, 0x44, 0xB0, 0x13, 0):
            with self.subTest(op=op):
                with self.assertRaises(p.ForbiddenLcdCommand):
                    p.frame(op)
        for command in (0x13, 0x15, 0x18, 0x1A, 0x1C, 0x20, 0x31, 0x55):
            with self.subTest(command=command):
                with self.assertRaises(p.ForbiddenLcdCommand):
                    p.inner(command, 0)
        # GIF setup commands are accepted only when explicitly marked as GIF.
        with self.assertRaises(p.ForbiddenLcdCommand):
            p.inner(p.PK_GIF_LENGTH, 2, b"\x01\x00")
        self.assertEqual(p.inner(p.PK_GIF_LENGTH, 2, b"\x01\x00", gif=True)[2], p.PK_GIF_LENGTH)

    def test_outer_and_inner_length_checks(self):
        with self.assertRaises(ValueError):
            p.frame(0x40, payload=b"x" * 57)
        with self.assertRaises(ValueError):
            p.frame(0x40, length=256)
        with self.assertRaises(ValueError):
            p.inner(p.PK_TIME, 0x10000)
        self.assertEqual(len(p.frame(0x40)), 63)


class LcdImageTests(unittest.TestCase):
    def test_rgb565_encoding_known_colors_and_round_trip(self):
        source = Image.new("RGB", (160, 96), (0, 0, 0))
        pixels = lcd_image.to_rgb565(source)
        self.assertEqual(len(pixels), 30720)
        source.putpixel((0, 0), (255, 0, 0))
        source.putpixel((1, 0), (0, 255, 0))
        source.putpixel((2, 0), (0, 0, 255))
        source.putpixel((3, 0), (255, 255, 255))
        pixels = lcd_image.to_rgb565(source)
        self.assertEqual(pixels[:8], bytes.fromhex("F800 07E0 001F FFFF".replace(" ", "")))
        decoded = lcd_image.from_rgb565(pixels)
        self.assertEqual(decoded.size, (160, 96))
        self.assertEqual(decoded.getpixel((0, 0)), (255, 0, 0))
        self.assertEqual(decoded.getpixel((1, 0)), (0, 255, 0))
        self.assertEqual(decoded.getpixel((2, 0)), (0, 0, 255))
        self.assertEqual(decoded.getpixel((3, 0)), (255, 255, 255))
        with self.assertRaises(ValueError):
            lcd_image.to_rgb565(Image.new("RGB", (16, 16)))
        with self.assertRaises(ValueError):
            lcd_image.from_rgb565(b"bad")

    def test_fit_modes_preserve_or_fill_frame(self):
        wide = Image.new("RGB", (320, 80), (200, 40, 40))
        fitted = lcd_image.fit_image(wide, "fit")
        self.assertEqual(fitted.size, (160, 96))
        self.assertEqual(fitted.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(fitted.getpixel((80, 48)), (200, 40, 40))
        self.assertEqual(fitted.getpixel((80, 0)), (0, 0, 0))
        crop = lcd_image.fit_image(wide, "crop")
        self.assertEqual(crop.size, (160, 96))
        self.assertEqual(crop.getpixel((0, 0)), (200, 40, 40))
        self.assertEqual(crop.getpixel((159, 95)), (200, 40, 40))
        stretch = lcd_image.fit_image(wide, "stretch")
        self.assertEqual(stretch.getpixel((0, 0)), (200, 40, 40))
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.fit_image(wide, "squish")

    def test_rotation_direction_and_expand(self):
        source = Image.new("RGB", (200, 100), (255, 0, 0))
        source.paste((0, 0, 255), (100, 0, 200, 100))  # blue right half
        result = lcd_image.fit_image(source, "fit", rotation=90)
        self.assertEqual(result.size, (160, 96))
        # Clockwise turn: the old left (red) edge rises to the top.
        self.assertEqual(result.getpixel((80, 25)), (255, 0, 0))
        self.assertEqual(result.getpixel((80, 75)), (0, 0, 255))
        self.assertEqual(result.getpixel((20, 48)), (0, 0, 0))
        with self.assertRaises(lcd_image.ImageProblem):
            lcd_image.fit_image(source, rotation=45)

    def test_transparency_and_exif_orientation(self):
        transparent = Image.new("RGBA", (160, 96), (12, 34, 56, 0))
        transparent.putpixel((80, 48), (100, 150, 200, 255))
        result = lcd_image.fit_image(transparent, "stretch")
        self.assertEqual(result.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(result.getpixel((80, 48)), (100, 150, 200))
        oriented = Image.new("RGB", (100, 50), (255, 0, 0))
        exif = Image.Exif()
        exif[0x0112] = 6  # rotate 90 degrees clockwise on display
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "phone.jpg"
            oriented.save(path, exif=exif)
            loaded = lcd_image.load_picture(path, "stretch")
            self.assertEqual(loaded.image.size, (160, 96))
            # EXIF 6 turns a wide red image into a tall one, then stretch fills.
            self.assertEqual(loaded.source_size, (100, 50))
            self.assertEqual(loaded.image.getpixel((80, 48)), (254, 0, 0))

    def test_load_picture_returns_ready_bytes_and_rejects_junk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = Image.new("RGB", (160, 96), (0, 0, 0))
            image.putpixel((0, 0), (255, 255, 255))
            path = root / "sample.png"
            image.save(path)
            prepared = lcd_image.load_picture(path)
            self.assertEqual(prepared.title, "sample.png")
            self.assertEqual(prepared.source_size, (160, 96))
            self.assertEqual(len(prepared.pixels), 30720)
            self.assertEqual(prepared.pixels[:2], b"\xFF\xFF")
            self.assertEqual(prepared.fit, "fit")
            self.assertEqual(prepared.rotation, 0)
            self.assertEqual(prepared.image.getpixel((0, 0)), (255, 255, 255))
            for name, content in (("missing.png", None), ("bad.png", b"not an image")):
                bad = root / name
                if content is not None:
                    bad.write_bytes(content)
                with self.subTest(name=name):
                    with self.assertRaises(lcd_image.ImageProblem):
                        lcd_image.load_picture(bad)

    def test_animation_reads_frames_durations_and_fps(self):
        frames = [Image.new("RGB", (16, 16), color) for color in ((255, 0, 0), (0, 255, 0), (0, 0, 255))]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "blink.gif"
            frames[0].save(
                path,
                save_all=True,
                append_images=frames[1:],
                duration=[100, 200, 300],
                loop=0,
                disposal=2,
            )
            prepared = lcd_image.load_animation(path)
            self.assertEqual(len(prepared.frames), 3)
            self.assertEqual(len(prepared.pixels), 3)
            self.assertEqual(prepared.source_frames, 3)
            self.assertEqual(prepared.duration_ms, 600)
            self.assertEqual(prepared.fps, 5)  # 3 frames over 600 ms, rounded
            self.assertEqual(prepared.title, "blink.gif")
            self.assertTrue(all(len(px) == 30720 for px in prepared.pixels))
            self.assertTrue(all(frame.size == (160, 96) for frame in prepared.frames))
            # The red, green, blue frames survived flattening + scaling.
            self.assertEqual(prepared.frames[0].getpixel((80, 48)), (255, 0, 0))
            self.assertEqual(prepared.frames[1].getpixel((80, 48)), (0, 255, 0))
            self.assertEqual(prepared.frames[2].getpixel((80, 48)), (0, 0, 255))

            sampled = lcd_image.load_animation(path, max_frames=2)
            self.assertEqual(len(sampled.frames), 2)
            self.assertEqual(sampled.source_frames, 3)
            explicit = lcd_image.load_animation(path, fps=12, max_frames=2)
            self.assertEqual(explicit.fps, 12)
            for bad_fps in (0, 61, True):
                with self.subTest(bad_fps=bad_fps):
                    with self.assertRaises(lcd_image.ImageProblem):
                        lcd_image.load_animation(path, fps=bad_fps)  # type: ignore[arg-type]

            still = Path(tmp) / "still.png"
            frames[0].save(still)
            with self.assertRaises(lcd_image.ImageProblem):
                lcd_image.load_animation(still)
            with self.assertRaises(lcd_image.ImageProblem):
                lcd_image.load_animation(Path(tmp) / "missing.gif")


def _ack(frame, status=ACK_OK):
    return frame[:3] + b"\x00\x00\x00" + bytes((status,))


class LcdEchoTransport:
    """A scripted raw-HID endpoint for the LCD channel."""

    def __init__(self, scripts=()):
        self.scripts = deque(scripts)
        self.writes = []
        self.incoming = deque()
        self.read_timeouts = []

    def write_report(self, report):
        self.writes.append(bytes(report))
        action = self.scripts.popleft() if self.scripts else "ack"
        if action == "ack":
            self.incoming.append(_ack(report))
        elif action == "busy":
            self.incoming.append(_ack(report, ACK_BUSY))
        elif action == "short":
            self.incoming.append(report[:3] + b"\x00\x00\x00")
        elif action == "wrong":
            self.incoming.append(b"\x42\x99\x00\x00\x00\x00\x55" + b"\x00" * 56)
        # "silent" deliberately answers nothing.

    def read_report(self, timeout_ms=100):
        self.read_timeouts.append(timeout_ms)
        if self.incoming:
            return self.incoming.popleft()
        return b""


class LcdDeviceTests(unittest.TestCase):
    def test_run_acks_every_step_with_settles_and_progress(self):
        transport = LcdEchoTransport()
        sleeps = []
        progress = []
        device = LcdDevice(transport, sleep=sleeps.append)
        steps = p.tx_picture(b"\x12" * p.LCD_FRAME_BYTES)
        device.run(steps, lambda done, total, label: progress.append((done, total, label)))
        self.assertEqual(len(transport.writes), len(steps))
        self.assertTrue(all(len(frame) == 63 for frame in transport.writes))
        self.assertEqual(transport.writes[0][:7], bytes.fromhex("40 00 00 08 CF 02 00"))
        self.assertEqual(sleeps, [0.3, 0.03])
        self.assertEqual(progress[0][0:2], (1, len(steps)))
        self.assertEqual(progress[-1][0:2], (len(steps), len(steps)))
        self.assertEqual(progress[0][2], "picture announce")

    def test_busy_reply_retries_after_busy_delay(self):
        transport = LcdEchoTransport(["busy", "ack"])
        sleeps = []
        device = LcdDevice(transport, sleep=sleeps.append, busy_delay=0.125, ack_timeout=0.05)
        step = p.tx_page("home")[0]
        device.run([step])
        self.assertEqual(len(transport.writes), 2)
        self.assertIn(0.125, sleeps)

    def test_silent_reply_is_retried_then_raises_timeout(self):
        transport = LcdEchoTransport(["silent", "ack"])
        sleeps = []
        device = LcdDevice(transport, sleep=sleeps.append, ack_timeout=0.002)
        device.run(p.tx_page("home")[:1])
        self.assertEqual(len(transport.writes), 2)
        self.assertEqual(sleeps, [0.03])
        self.assertEqual(transport.read_timeouts[0], 0)
        self.assertTrue(any(t > 0 for t in transport.read_timeouts))
        self.assertTrue(all(t >= 1 for t in transport.read_timeouts if t > 0))

        transport = LcdEchoTransport(["silent", "silent", "silent"])
        sleeps.clear()
        device = LcdDevice(transport, sleep=sleeps.append, ack_timeout=0.002, max_attempts=3)
        with self.assertRaises(protocol.TransportTimeout):
            device.run(p.tx_page("home")[:1])
        self.assertEqual(len(transport.writes), 3)
        self.assertEqual(sleeps, [0.03, 0.03])

    def test_non_busy_echo_returns_and_short_echo_is_a_protocol_error(self):
        transport = LcdEchoTransport(["short"])
        device = LcdDevice(transport, sleep=lambda _: None, ack_timeout=0.05)
        with self.assertRaises(protocol.ProtocolError):
            device.run(p.tx_page("home")[:1])
        self.assertEqual(len(transport.writes), 1)

    def test_echo_must_match_frame_prefix(self):
        transport = LcdEchoTransport(["wrong", "ack"])
        sleeps = []
        # A mismatched frame is ignored until the ack timeout, then retried.
        device = LcdDevice(transport, sleep=sleeps.append, ack_timeout=0.003)
        device.run(p.tx_page("home")[:1])
        self.assertEqual(len(transport.writes), 2)
        self.assertEqual(sleeps, [0.03])

    def test_drains_stale_input_before_each_write(self):
        transport = LcdEchoTransport()
        transport.incoming.append(b"\x99" * 63)
        device = LcdDevice(transport, sleep=lambda _: None, ack_timeout=0.05)
        device.run(p.tx_page("home")[:1])
        self.assertEqual(len(transport.writes), 1)
        self.assertEqual(transport.read_timeouts[0], 0)
        self.assertTrue(any(t > 0 for t in transport.read_timeouts))
        self.assertTrue(all(t >= 1 for t in transport.read_timeouts if t > 0))

    def test_cancel_event_stops_after_the_current_complete_packet(self):
        import threading

        cancel = threading.Event()

        class CancelAfterFirstWrite(LcdEchoTransport):
            def write_report(self, report):
                super().write_report(report)
                cancel.set()

        transport = CancelAfterFirstWrite()
        device = LcdDevice(transport, sleep=lambda _: None, cancel_event=cancel)
        with self.assertRaises(LcdCancelled):
            device.run(p.tx_page("home"))
        self.assertEqual(len(transport.writes), 1, "the already-acknowledged packet must finish")

    def test_cancel_before_start_sends_nothing(self):
        import threading

        cancel = threading.Event()
        cancel.set()
        transport = LcdEchoTransport()
        with self.assertRaises(LcdCancelled):
            LcdDevice(transport, sleep=lambda _: None, cancel_event=cancel).run(p.tx_page("home"))
        self.assertEqual(transport.writes, [])

    def test_cancel_interrupts_a_long_gif_settle(self):
        class CancellingEvent:
            def __init__(self):
                self.waited = []

            def is_set(self):
                return bool(self.waited)

            def wait(self, seconds):
                self.waited.append(seconds)
                return True

        event = CancellingEvent()
        transport = LcdEchoTransport()
        # This is the first frame-header step: it normally waits three seconds.
        step = next(
            candidate
            for candidate in p.tx_gif([bytes(p.LCD_FRAME_BYTES)], 20)
            if candidate.settle >= 3.0
        )
        self.assertGreaterEqual(step.settle, 3.0)
        device = LcdDevice(transport, cancel_event=event)
        with self.assertRaises(LcdCancelled):
            device.run([step, p.tx_page("home")[0]])
        self.assertEqual(len(transport.writes), 1)
        self.assertEqual(event.waited, [step.settle])

    def test_cancel_event_wakes_hid_drains_nonblocking(self):
        handle = FakeHandle()
        transport = LcdEchoTransport()
        device = LcdDevice(transport, sleep=lambda _: None)
        device._drain()
        self.assertEqual(transport.read_timeouts, [0])
        # HidTransport exposes the same immediate-read path to the real sender.
        raw = protocol.HidTransport("wired", hid_module=FakeHid(handle))
        self.assertEqual(raw.read_report(0), b"")
        self.assertEqual(handle.read_timeouts[-1], 0)
        self.assertTrue(handle.nonblocking)
        raw.close()

    def test_invalid_or_unlisted_frame_is_never_written(self):
        transport = LcdEchoTransport()
        device = LcdDevice(transport)
        with self.assertRaises(ValueError):
            device._xfer(b"too short")
        self.assertEqual(transport.writes, [])
        forbidden = bytearray(63)
        forbidden[0] = 0xB0
        with self.assertRaises(p.ForbiddenLcdCommand):
            device._xfer(bytes(forbidden))
        self.assertEqual(transport.writes, [])
        # Can't run manually assembled frames that didn't pass the allow-list.
        with self.assertRaises(p.ForbiddenLcdCommand):
            device.run([p.LcdStep(bytes(forbidden), "unsafe")])
        self.assertEqual(transport.writes, [])

    def test_io_failures_become_transport_disconnected(self):
        class Broken(LcdEchoTransport):
            def write_report(self, report):
                raise OSError("unplugged")

        with self.assertRaises(protocol.TransportDisconnected):
            LcdDevice(Broken()).run(p.tx_page("home")[:1])


class LcdRawHidTests(unittest.TestCase):
    def test_raw_transport_adds_report_id_and_reads_echo(self):
        ack = _ack(p.frame(0x42)) + b"\x00" * (63 - 7)
        handle = FakeHandle([b"", ack])
        transport = protocol.HidTransport("wired", hid_module=FakeHid(handle))
        transport.write_report(p.frame(0x42))
        self.assertEqual(len(handle.writes[0]), 65)
        self.assertEqual(handle.writes[0][:1], b"\x00")
        self.assertEqual(handle.writes[0][1:4], bytes.fromhex("42 00 00"))
        # FakeHandle returns queued responses; first empty read is a timeout.
        self.assertEqual(transport.read_report(10), b"")
        reply = transport.read_report(10)
        self.assertEqual(reply[:3], bytes.fromhex("42 00 00"))
        self.assertEqual(reply[6], ACK_OK)
        with self.assertRaises(ValueError):
            transport.write_report(b"x" * 65)
        transport.close()
        with self.assertRaises(protocol.TransportDisconnected):
            transport.read_report(1)
        with self.assertRaises(protocol.TransportDisconnected):
            transport.write_report(p.frame(0x42))

    def test_raw_transport_wraps_errors(self):
        class BadRead(FakeHandle):
            def read(self, size, timeout):
                raise OSError("gone")

        with self.assertRaises(protocol.TransportDisconnected):
            protocol.HidTransport("x", hid_module=FakeHid(BadRead())).read_report()
        class BadWrite(FakeHandle):
            def write(self, data):
                raise OSError("gone")

        with self.assertRaises(protocol.TransportDisconnected):
            protocol.HidTransport("x", hid_module=FakeHid(BadWrite())).write_report(b"x")


class LcdTransferEstimateTests(unittest.TestCase):
    def test_estimate_includes_required_pauses_and_usb_report_allowance(self):
        picture = p.tx_picture(bytes(p.LCD_FRAME_BYTES))
        self.assertEqual(len(picture), 552)
        self.assertAlmostEqual(sum(step.settle for step in picture), 0.33)
        self.assertAlmostEqual(p.estimate_transfer_seconds(picture), 1.434)
        # Calibrated with the reference project: 4,581 reports took about 19 s.
        gif = p.tx_gif([bytes(p.LCD_FRAME_BYTES)] * 8, 16) + p.tx_page("gif")
        self.assertEqual(len(gif), 4583)
        self.assertAlmostEqual(p.estimate_transfer_seconds(gif), 19.666)
        self.assertAlmostEqual(
            p.estimate_transfer_seconds([]), 0.0
        )
        with self.assertRaises(ValueError):
            p.estimate_transfer_seconds(picture, report_seconds=-0.1)

    def test_estimate_grows_with_more_gif_frames(self):
        def estimate(count):
            steps = p.tx_gif([bytes(p.LCD_FRAME_BYTES)] * count, 12) + p.tx_page("gif")
            return p.estimate_transfer_seconds(steps)

        self.assertLess(estimate(4), estimate(16))
        self.assertLess(estimate(16), estimate(48))
        self.assertGreater(estimate(48), 100)
        # Periodic settling pauses create steps larger than the ordinary frame delta.
        self.assertGreater(estimate(17) - estimate(16), estimate(2) - estimate(1))


if __name__ == "__main__":
    unittest.main()
