from __future__ import annotations

import os
import queue
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from yunzii_light import art, startup
from yunzii_light.display import (
    DISPLAY_COLORS,
    DisplayConfig,
    KeyOverride,
    normalize_display_color,
    normalize_legend,
)
from yunzii_light.layout import KEY_COUNT, KEYS
from yunzii_light.settings import (
    AppSettings,
    MemorySettingsStore,
    SettingsStore,
    default_settings_path,
)
from yunzii_light.startup import (
    MemoryStartup,
    RegistryStartup,
    StartupError,
    startup_command,
)
from yunzii_light.tray import TrayIcon
from yunzii_light.volume import VolumeReading, WindowsMasterVolume


Q_INDEX = next(index for index, key in enumerate(KEYS) if key[5] == "Q")
SPACE_INDEX = next(index for index, key in enumerate(KEYS) if key[5] == "")
E_INDEX = next(index for index, key in enumerate(KEYS) if key[5] == "E")


class DisplayConfigTests(unittest.TestCase):
    def test_legend_is_single_line_and_limited_to_ten_characters(self):
        self.assertEqual(normalize_legend(None), "")
        self.assertEqual(normalize_legend("  Q  "), "Q")
        self.assertEqual(normalize_legend("  PLAY\nNEXT  "), "PLAY NEXT")
        self.assertEqual(normalize_legend("ABCDEFGHIJKLMN"), "ABCDEFGHIJ")
        self.assertEqual(normalize_legend("1234567890"), "1234567890")

    def test_legend_override_handles_defaults_hidden_labels_and_colors(self):
        config = DisplayConfig()
        self.assertEqual(config.set_legend(Q_INDEX, "  Q  ", "Q"), "Q")
        self.assertFalse(config.keys, "Typing the default should not create an override")

        self.assertEqual(config.set_legend(Q_INDEX, "   ", "Q"), "")
        self.assertEqual(config.label_for(Q_INDEX, "Q"), "")
        self.assertEqual(config.color_for(Q_INDEX), None)
        self.assertEqual(config.keys[Q_INDEX], KeyOverride(legend=""))

        self.assertEqual(config.set_legend(Q_INDEX, "LAUNCH NOW!!", "Q"), "LAUNCH NOW")
        self.assertEqual(config.label_for(Q_INDEX, "Q"), "LAUNCH NOW")
        self.assertEqual(config.set_color(Q_INDEX, " #d9f26b "), "#D9F26B")
        self.assertEqual(
            config.keys[Q_INDEX], KeyOverride(legend="LAUNCH NOW", color="#D9F26B")
        )
        self.assertEqual(config.label_for(Q_INDEX, "Q"), "LAUNCH NOW")

        self.assertIsNone(config.set_color(Q_INDEX, None))
        self.assertEqual(config.keys[Q_INDEX], KeyOverride(legend="LAUNCH NOW"))
        self.assertEqual(config.set_legend(Q_INDEX, "Q", "Q"), "Q")
        self.assertNotIn(Q_INDEX, config.keys)

        # The space bar has a blank default: blank stays default, text overrides it.
        config.set_legend(SPACE_INDEX, " ", "")
        self.assertEqual(config.keys, {})
        config.set_legend(SPACE_INDEX, "SPACE", "")
        self.assertEqual(config.label_for(SPACE_INDEX, ""), "SPACE")

    def test_invalid_colors_and_indices_leave_display_untouched(self):
        config = DisplayConfig()
        config.set_legend(Q_INDEX, "LAUNCH", "Q")
        before = config.copy()
        for invalid in ("red", "#fff", "#12345G", "#1234567", 123, "123456"):
            with self.subTest(color=invalid):
                with self.assertRaises(ValueError):
                    config.set_color(Q_INDEX, invalid)
                self.assertEqual(config.keys, before.keys)
        self.assertEqual(normalize_display_color(None), None)
        self.assertEqual(normalize_display_color("#abcdef"), "#ABCDEF")
        self.assertEqual(len(DISPLAY_COLORS), 10)
        self.assertEqual(len({hex_value for _name, hex_value in DISPLAY_COLORS}), 10)
        for bad_index in (-1, KEY_COUNT, True, False, "1", 1.0):
            with self.subTest(index=bad_index):
                with self.assertRaises(IndexError):
                    config.set_legend(bad_index, "NOPE", "Q")
                with self.assertRaises(IndexError):
                    config.set_color(bad_index, "#112233")
                with self.assertRaises(IndexError):
                    config.clear_key(bad_index)

    def test_copy_and_json_round_trip_are_independent(self):
        config = DisplayConfig()
        config.set_legend(Q_INDEX, "LAUNCH", "Q")
        config.set_color(E_INDEX, "#63e6be")
        copied = config.copy()
        copied.set_color(Q_INDEX, "#ff8a5b")
        copied.clear_key(E_INDEX)
        self.assertEqual(config.keys[Q_INDEX], KeyOverride("LAUNCH"))
        self.assertEqual(config.keys[E_INDEX], KeyOverride(color="#63E6BE"))

        payload = config.to_dict()
        self.assertEqual(
            payload,
            {
                "keys": {
                    str(Q_INDEX): {"legend": "LAUNCH"},
                    str(E_INDEX): {"color": "#63E6BE"},
                }
            },
        )
        self.assertEqual(DisplayConfig.from_dict(payload).to_dict(), payload)
        self.assertTrue(config.has_customization(Q_INDEX))
        config.clear()
        self.assertTrue(config.is_empty())

    def test_from_dict_is_forgiving_and_normalises_serialized_values(self):
        payload = {
            "keys": {
                str(Q_INDEX): {"legend": "  one two three four  ", "color": "#abcdef"},
                str(E_INDEX): {"legend": 123, "color": "not-a-color"},
                str(SPACE_INDEX): {"legend": "", "color": None},
                "bad": {"legend": "NO"},
                "1.5": {"legend": "NO"},
                str(KEY_COUNT): {"legend": "NO"},
                "-1": {"legend": "NO"},
                str(0): "not a dict",
                "01": {"color": "#123456"},
            }
        }
        parsed = DisplayConfig.from_dict(payload)
        self.assertEqual(
            parsed.keys[Q_INDEX],
            KeyOverride(legend="one two th", color="#ABCDEF"),
        )
        self.assertNotIn(E_INDEX, parsed.keys)
        # Space bar's serialized blank default does not create an override.
        self.assertNotIn(SPACE_INDEX, parsed.keys)
        self.assertIn(1, parsed.keys)
        self.assertEqual(parsed.keys[1], KeyOverride(color="#123456"))
        for invalid in (None, [], {"keys": None}, {"keys": []}, "bad"):
            self.assertTrue(DisplayConfig.from_dict(invalid).is_empty())


class SettingsTests(unittest.TestCase):
    def test_defaults_and_round_trip_are_strict_about_boolean_types(self):
        settings = AppSettings()
        self.assertTrue(settings.close_to_tray)
        self.assertFalse(settings.minimize_to_tray)
        self.assertFalse(settings.start_with_windows)
        self.assertTrue(settings.start_minimized)
        self.assertTrue(settings.show_volume)
        settings.close_to_tray = False
        settings.show_volume = False
        settings.display.set_color(Q_INDEX, "#5cc8ff")
        reloaded = AppSettings.from_dict(settings.to_dict())
        self.assertEqual(reloaded, settings)

        malformed = AppSettings.from_dict(
            {
                "close_to_tray": "false",
                "minimize_to_tray": 1,
                "start_with_windows": [],
                "start_minimized": None,
                "show_volume": 0,
                "display": {"keys": {str(0): {"color": "#112233"}}},
                "unknown": "ignored",
            }
        )
        defaults = AppSettings()
        self.assertEqual(malformed.close_to_tray, defaults.close_to_tray)
        self.assertEqual(malformed.minimize_to_tray, defaults.minimize_to_tray)
        self.assertEqual(malformed.start_with_windows, defaults.start_with_windows)
        self.assertEqual(malformed.start_minimized, defaults.start_minimized)
        self.assertEqual(malformed.show_volume, defaults.show_volume)
        self.assertEqual(malformed.display.color_for(0), "#112233")
        for invalid in (None, [], "settings", 42):
            self.assertEqual(AppSettings.from_dict(invalid), AppSettings())

    def test_file_store_creates_directories_saves_atomically_and_loads(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "studio" / "settings.json"
            store = SettingsStore(path)
            self.assertEqual(store.load(), AppSettings())
            settings = AppSettings(
                close_to_tray=False,
                minimize_to_tray=True,
                start_with_windows=True,
                start_minimized=False,
                show_volume=False,
            )
            settings.display.set_legend(Q_INDEX, "LAUNCH", "Q")
            settings.display.set_color(E_INDEX, "#63E6BE")
            store.save(settings)
            self.assertTrue(path.is_file())
            temporary = path.with_name(path.name + ".tmp")
            self.assertFalse(temporary.exists())
            raw = path.read_text(encoding="utf-8")
            self.assertIn('"version": 1', raw)
            self.assertEqual(store.load(), settings)

            original = raw
            broken = AppSettings(close_to_tray=True, show_volume=True)
            with mock.patch("yunzii_light.settings.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    store.save(broken)
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertFalse(temporary.exists())

            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(store.load(), AppSettings())
            path.write_text("[]", encoding="utf-8")
            self.assertEqual(store.load(), AppSettings())

    def test_memory_store_returns_isolated_copies(self):
        store = MemorySettingsStore()
        first = store.load()
        self.assertEqual(first, AppSettings())
        first.close_to_tray = False
        first.display.set_color(Q_INDEX, "#112233")
        self.assertTrue(store.load().close_to_tray)
        self.assertEqual(store.load().display.keys, {})
        store.save(first)
        second = store.load()
        self.assertEqual(second, first)
        second.close_to_tray = True
        second.display.clear()
        self.assertFalse(store.load().close_to_tray)
        self.assertEqual(store.load().display.color_for(Q_INDEX), "#112233")

    def test_default_path_is_per_user_and_respects_appdata(self):
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.dict(os.environ, {"APPDATA": directory}):
                self.assertEqual(
                    default_settings_path(),
                    Path(directory) / "YunziiLightStudio" / "settings.json",
                )
        with mock.patch.dict(os.environ, {}, clear=True):
            with mock.patch.object(Path, "home", return_value=Path("C:/Users/Example")):
                self.assertEqual(
                    default_settings_path(),
                    Path("C:/Users/Example/AppData/Roaming/YunziiLightStudio/settings.json"),
                )


class StartupTests(unittest.TestCase):
    def test_startup_command_quotes_paths_and_adds_minimized_only_when_requested(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exe = root / "Program Files" / "Yunzii Light Studio" / "Light Studio.exe"
            exe.parent.mkdir(parents=True)
            exe.touch()
            frozen = startup_command(frozen=True, executable=exe, minimized=True)
            self.assertEqual(
                frozen, subprocess.list2cmdline([str(exe.resolve()), "--minimized"])
            )
            self.assertIn('"', frozen)
            self.assertNotIn(
                "--minimized", startup_command(frozen=True, executable=exe, minimized=False)
            )

            pythonw = root / "Python With Space" / "pythonw.exe"
            pythonw.parent.mkdir(parents=True)
            pythonw.touch()
            entry = root / "entry file.py"
            entry.touch()
            source = startup_command(
                frozen=False, executable=pythonw, entry_point=entry, minimized=True
            )
            self.assertEqual(
                source,
                subprocess.list2cmdline([str(pythonw.resolve()), str(entry.resolve()), "--minimized"]),
            )
            python_console = root / "runtime" / "python.exe"
            python_console.parent.mkdir(parents=True)
            python_console.touch()
            fallback = startup_command(
                frozen=False, executable=python_console, entry_point=entry, minimized=False
            )
            self.assertEqual(
                fallback,
                subprocess.list2cmdline([str(python_console.resolve()), str(entry.resolve())]),
            )

    def test_memory_startup_tracks_command_and_removal_without_touching_windows(self):
        manager = MemoryStartup()
        self.assertFalse(manager.is_enabled())
        manager.set_enabled(True, minimized=True)
        self.assertTrue(manager.is_enabled())
        self.assertTrue(manager.minimized)
        self.assertIn("True", manager.command_text)
        manager.set_enabled(True, minimized=False)
        self.assertFalse(manager.minimized)
        self.assertIn("False", manager.command_text)
        manager.set_enabled(False, minimized=True)
        self.assertFalse(manager.is_enabled())
        # Disabling keeps the text for fake assertions but is no longer enabled.
        manager.set_enabled(True)

    @unittest.skipUnless(sys.platform == "win32", "Uses the Windows HKCU Run key")
    def test_registry_startup_real_round_trip_under_a_test_value_name(self):
        value_name = f"YunziiLightStudioTest-{os.getpid()}-{time.time_ns()}"
        manager = RegistryStartup(
            value_name=value_name,
            command_builder=lambda minimized: f'"C:\\Test App\\studio.exe" --minimized={minimized}',
        )
        self.addCleanup(manager.set_enabled, False)
        manager.set_enabled(False)
        self.assertFalse(manager.is_enabled())
        self.assertIsNone(manager.read_command())

        manager.set_enabled(True, minimized=True)
        self.assertTrue(manager.is_enabled())
        self.assertIn("--minimized=True", manager.read_command())
        manager.set_enabled(True, minimized=False)
        self.assertIn("--minimized=False", manager.read_command())
        manager.set_enabled(False)
        self.assertFalse(manager.is_enabled())
        manager.set_enabled(False)
        self.assertIsNone(manager.read_command())

    def test_non_windows_startup_manager_reports_a_human_readable_error(self):
        manager = RegistryStartup(value_name="unused")
        with mock.patch.object(startup.sys, "platform", "linux"):
            with self.assertRaises(StartupError) as caught:
                manager.is_enabled()
        self.assertIn("only available on Windows", str(caught.exception))


class VolumeTests(unittest.TestCase):
    class _Endpoint:
        def __init__(self, mute=0, *, fail_mute=False):
            self.mute = mute
            self.fail_mute = fail_mute
            self.mute_calls = 0
            self.set_calls = 0

        def GetMute(self):
            self.mute_calls += 1
            if self.fail_mute:
                raise OSError("mute unavailable")
            return self.mute

        def GetMasterVolumeLevelScalar(self):
            raise OSError("scalar unavailable")

        def SetMasterVolumeLevelScalar(self, *_args):
            self.set_calls += 1

        def SetMute(self, *_args):
            self.set_calls += 1

    class _Speaker:
        def __init__(self, percent=47.6, mute=0, *, fail_scalar=False, fail_mute=False):
            self._percent = percent
            self.fail_scalar = fail_scalar
            self.EndpointVolume = VolumeTests._Endpoint(mute, fail_mute=fail_mute)

        @property
        def volume_percent(self):
            if self._percent is None:
                raise AttributeError("simple property not available")
            return self._percent

    def _install_audio(self, get_speakers, *, init_error=None):
        com = types.ModuleType("comtypes")
        com.CoInitialize = mock.Mock(side_effect=init_error)
        com.CoUninitialize = mock.Mock()
        pycaw_package = types.ModuleType("pycaw")
        pycaw_package.__path__ = []
        pycaw_module = types.ModuleType("pycaw.pycaw")

        class AudioUtilities:
            @staticmethod
            def GetSpeakers():
                return get_speakers()

        pycaw_module.AudioUtilities = AudioUtilities
        pycaw_package.pycaw = pycaw_module
        return com, {"comtypes": com, "pycaw": pycaw_package, "pycaw.pycaw": pycaw_module}

    def test_reads_default_device_volume_and_mute_without_writing(self):
        speaker = self._Speaker(47.6, 0)
        com, modules = self._install_audio(lambda: speaker)
        with mock.patch.dict(sys.modules, modules):
            volume = WindowsMasterVolume()
            self.assertEqual(volume.read(), VolumeReading(48, False))
            self.assertEqual(speaker.EndpointVolume.mute_calls, 1)
            self.assertEqual(volume.read(), VolumeReading(48, False))
            self.assertEqual(com.CoInitialize.call_count, 1)
            self.assertEqual(speaker.EndpointVolume.set_calls, 0)
            volume.close()
            volume.close()
            self.assertEqual(com.CoUninitialize.call_count, 1)

    def test_falls_back_to_endpoint_scalar_clamps_and_reports_mute(self):
        speaker = self._Speaker(None, 1)
        speaker.EndpointVolume.GetMasterVolumeLevelScalar = lambda: 0.426
        com, modules = self._install_audio(lambda: speaker)
        with mock.patch.dict(sys.modules, modules):
            volume = WindowsMasterVolume()
            self.assertEqual(volume.read(), VolumeReading(43, True))
            self.assertEqual(com.CoInitialize.call_count, 1)
            self.assertEqual(speaker.EndpointVolume.set_calls, 0)
            volume.close()

        for scalar, expected in ((1.5, 100), (-0.2, 0)):
            speaker = self._Speaker(None, 0)
            speaker.EndpointVolume.GetMasterVolumeLevelScalar = lambda scalar=scalar: scalar
            _com, modules = self._install_audio(lambda: speaker)
            with self.subTest(scalar=scalar), mock.patch.dict(sys.modules, modules):
                self.assertEqual(WindowsMasterVolume().read(), VolumeReading(expected, False))

        speaker = self._Speaker(35, 0, fail_mute=True)
        _com, modules = self._install_audio(lambda: speaker)
        with mock.patch.dict(sys.modules, modules):
            self.assertEqual(WindowsMasterVolume().read(), VolumeReading(35, False))

    def test_missing_device_or_com_failure_is_non_fatal(self):
        for get_speakers, init_error in (
            (lambda: None, None),
            (mock.Mock(side_effect=RuntimeError("no audio endpoint")), None),
            (lambda: self._Speaker(50), RuntimeError("COM unavailable")),
        ):
            com, modules = self._install_audio(get_speakers, init_error=init_error)
            with self.subTest(init_error=init_error), mock.patch.dict(sys.modules, modules):
                volume = WindowsMasterVolume()
                self.assertIsNone(volume.read())
                volume.close()
                if init_error is not None:
                    self.assertEqual(com.CoInitialize.call_count, 1)
                    self.assertEqual(com.CoUninitialize.call_count, 0)
                else:
                    self.assertEqual(com.CoUninitialize.call_count, 1)

    @unittest.skipUnless(sys.platform == "win32", "Reads the Windows playback endpoint")
    def test_real_windows_master_volume_reader_is_bounded_and_closes(self):
        volume = WindowsMasterVolume()
        reading = volume.read()
        volume.close()
        if reading is not None:
            self.assertIsInstance(reading, VolumeReading)
            self.assertGreaterEqual(reading.percent, 0)
            self.assertLessEqual(reading.percent, 100)
            self.assertIsInstance(reading.muted, bool)


class KnobArtTests(unittest.TestCase):
    def test_knob_angle_rests_up_right_and_sweeps_clockwise_from_low_to_high(self):
        self.assertEqual(art.knob_angle_degrees(None), -62.0)
        self.assertEqual(art.knob_angle_degrees(0), 135.0)
        self.assertEqual(art.knob_angle_degrees(50), 270.0)
        self.assertEqual(art.knob_angle_degrees(100), 405.0)
        self.assertEqual(art.knob_angle_degrees(-30), 135.0)
        self.assertEqual(art.knob_angle_degrees(150), 405.0)
        angles = [art.knob_angle_degrees(value) for value in range(0, 101, 10)]
        self.assertEqual(angles, sorted(angles))


class TrayTests(unittest.TestCase):
    def _modules(self, *, image_error=False, icon_error=False):
        class MenuItem:
            def __init__(self, text, action, default=False):
                self.text = text
                self.action = action
                self.default = default

        class Menu:
            SEPARATOR = object()

            def __init__(self, *items):
                self.items = items

        class Icon:
            instances = []

            def __init__(self, name, image, title, menu):
                if icon_error:
                    raise RuntimeError("tray unavailable")
                self.name = name
                self.image = image
                self.title = title
                self.menu = menu
                self.detached_calls = 0
                self.stop_calls = 0
                self.notifications = []
                Icon.instances.append(self)

            def run_detached(self):
                self.detached_calls += 1

            def stop(self):
                self.stop_calls += 1

            def notify(self, message, title):
                self.notifications.append((message, title))

        class ImageModule:
            @staticmethod
            def open(path):
                if image_error:
                    raise OSError("icon missing")
                image = types.SimpleNamespace(path=path, loaded=0)

                def load():
                    image.loaded += 1
                    return image

                image.load = load
                return image

        pystray = types.SimpleNamespace(Icon=Icon, MenuItem=MenuItem, Menu=Menu)
        return pystray, ImageModule, Menu, Icon

    def test_start_menu_enqueues_commands_and_notifications_are_optional(self):
        pystray, image_module, Menu, Icon = self._modules()
        commands = queue.Queue()
        tray = TrayIcon(commands.put, "fake-icon.ico", pystray_module=pystray, pil_image_module=image_module)
        self.assertFalse(tray.running)
        self.assertFalse(tray.notify("Nothing to notify"))
        self.assertTrue(tray.start())
        self.assertTrue(tray.start(), "start is idempotent while running")
        self.assertTrue(tray.running)
        self.assertIsNone(tray.error)
        self.assertEqual(len(Icon.instances), 1)
        icon = Icon.instances[0]
        self.assertEqual(icon.name, "YunziiLightStudio")
        self.assertEqual(icon.title, "Yunzii Light Studio")
        self.assertEqual(icon.detached_calls, 1)
        self.assertEqual(str(icon.image.path), "fake-icon.ico")
        self.assertEqual(icon.image.loaded, 1)

        entries = [item for item in icon.menu.items if item is not Menu.SEPARATOR]
        self.assertEqual(
            [item.text for item in entries],
            ["Open Light Studio", "Edit keyboard display…", "Settings…", "Quit Light Studio"],
        )
        self.assertEqual([item.default for item in entries], [True, False, False, False])
        for item in entries:
            self.assertEqual(item.action(icon, item), None)
        self.assertEqual(
            [commands.get_nowait() for _ in range(4)],
            ["show", "editor", "settings", "quit"],
        )
        self.assertTrue(tray.notify("Still here", "Yunzii"))
        self.assertEqual(icon.notifications, [("Still here", "Yunzii")])
        tray.stop()
        tray.stop()
        self.assertEqual(icon.stop_calls, 1)
        self.assertFalse(tray.running)
        self.assertFalse(tray.notify("after stop"))

        # An adapter can be restarted after quitting its icon thread.
        self.assertTrue(tray.start())
        self.assertTrue(tray.running)
        self.assertEqual(len(Icon.instances), 2)
        tray.stop()
        self.assertEqual(Icon.instances[1].stop_calls, 1)

    def test_failed_icon_or_image_creation_is_reported_and_non_fatal(self):
        for kwargs, message in (
            ({"icon_error": True}, "tray unavailable"),
            ({"image_error": True}, "icon missing"),
        ):
            pystray, image_module, _Menu, _Icon = self._modules(**kwargs)
            with self.subTest(message=message):
                tray = TrayIcon(
                    lambda _name: None,
                    "missing.ico",
                    pystray_module=pystray,
                    pil_image_module=image_module,
                )
                self.assertFalse(tray.start())
                self.assertFalse(tray.running)
                self.assertIn(message, tray.error)
                self.assertFalse(tray.notify("no icon"))
                tray.stop()


if __name__ == "__main__":
    unittest.main()
