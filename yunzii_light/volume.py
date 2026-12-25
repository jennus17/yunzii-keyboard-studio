"""Read the Windows default playback endpoint's master volume (read-only)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class VolumeReading:
    percent: int
    muted: bool = False


class WindowsMasterVolume:
    """Small pycaw adapter. It never changes the system volume or mute state."""

    def __init__(self) -> None:
        self._com_ready = False

    def _ensure_com(self) -> bool:
        if self._com_ready:
            return True
        try:
            import comtypes

            comtypes.CoInitialize()
            self._com_ready = True
            return True
        except Exception:
            return False

    def read(self) -> VolumeReading | None:
        if not self._ensure_com():
            return None
        try:
            from pycaw.pycaw import AudioUtilities

            device = AudioUtilities.GetSpeakers()
            if device is None:
                return None
            # Try the simple properties first; fall back to IAudioEndpointVolume
            # because the useful pycaw surface differs a little across releases.
            try:
                raw_percent = device.volume_percent
            except Exception:
                raw_percent = device.EndpointVolume.GetMasterVolumeLevelScalar() * 100.0
            try:
                mute = device.EndpointVolume.GetMute()
            except Exception:
                mute = False
            percent = max(0, min(100, int(round(float(raw_percent)))))
            return VolumeReading(percent=percent, muted=bool(mute))
        except Exception:
            # No active output, a driver reset, or a COM hiccup should never
            # interrupt lighting control; the knob simply stays at rest.
            return None

    def close(self) -> None:
        if not self._com_ready:
            return
        self._com_ready = False
        try:
            import comtypes

            comtypes.CoUninitialize()
        except Exception:
            pass
