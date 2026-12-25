"""Start Keyboard Studio with Windows using the current user's Run key."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Callable

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "YunziiLightStudio"


class StartupError(RuntimeError):
    """A human-readable failure while reading or updating Windows startup."""


def startup_command(
    *,
    minimized: bool = True,
    frozen: bool | None = None,
    executable: str | Path | None = None,
    entry_point: str | Path | None = None,
) -> str:
    """Build the command stored in the Run value for frozen and source launches."""
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if frozen:
        target = Path(executable) if executable is not None else Path(sys.executable)
        args = [str(target.resolve())]
    else:
        target = Path(executable) if executable is not None else Path(sys.executable)
        entry = Path(entry_point) if entry_point is not None else Path(__file__).resolve().parent.parent / "run_yunzii_light.py"
        if executable is None:
            pythonw = target.with_name("pythonw.exe")
            if pythonw.exists():
                target = pythonw
        args = [str(target.resolve()), str(entry.resolve())]
    if minimized:
        args.append("--minimized")
    return subprocess.list2cmdline(args)


class RegistryStartup:
    """Manage one HKCU Run value. Nothing is written until set_enabled is called."""

    def __init__(
        self,
        *,
        key_path: str = RUN_KEY_PATH,
        value_name: str = VALUE_NAME,
        command_builder: Callable[[bool], str] | None = None,
    ):
        self.key_path = key_path
        self.value_name = value_name
        self._command_builder = command_builder

    def command(self, minimized: bool = True) -> str:
        if self._command_builder is not None:
            return self._command_builder(minimized)
        return startup_command(minimized=minimized)

    @staticmethod
    def _winreg():
        if sys.platform != "win32":
            raise StartupError("Start with Windows is only available on Windows.")
        import winreg

        return winreg

    def read_command(self) -> str | None:
        winreg = self._winreg()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.key_path, 0, winreg.KEY_QUERY_VALUE) as key:
                value, kind = winreg.QueryValueEx(key, self.value_name)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise StartupError(f"Windows startup couldn't be read: {exc}") from exc
        if kind != winreg.REG_SZ or not isinstance(value, str):
            return None
        return value if value.strip() else None

    def is_enabled(self) -> bool:
        return self.read_command() is not None

    def set_enabled(self, enabled: bool, minimized: bool = True) -> None:
        winreg = self._winreg()
        try:
            if enabled:
                with winreg.CreateKeyEx(
                    winreg.HKEY_CURRENT_USER,
                    self.key_path,
                    0,
                    winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE,
                ) as key:
                    winreg.SetValueEx(key, self.value_name, 0, winreg.REG_SZ, self.command(minimized))
            else:
                try:
                    with winreg.OpenKey(
                        winreg.HKEY_CURRENT_USER, self.key_path, 0, winreg.KEY_SET_VALUE
                    ) as key:
                        winreg.DeleteValue(key, self.value_name)
                except FileNotFoundError:
                    pass
        except OSError as exc:
            action = "enable" if enabled else "disable"
            raise StartupError(f"Windows startup couldn't be {action}d: {exc}") from exc


class MemoryStartup:
    """In-memory startup manager for tests and callers without a registry."""

    def __init__(self, enabled: bool = False):
        self.enabled = enabled
        self.minimized = True
        self.command_text = ""

    def is_enabled(self) -> bool:
        return self.enabled

    def set_enabled(self, enabled: bool, minimized: bool = True) -> None:
        self.enabled = bool(enabled)
        if enabled:
            self.minimized = bool(minimized)
            self.command_text = f"memory --minimized={self.minimized}"
