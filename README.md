# Yunzii Light Studio

A small, focused Windows desktop app that controls the stock RGB lighting on a
**YUNZII B75 PRO MAX** keyboard: pick one of its 20 lighting effects, set the
color, tune brightness and speed, and optionally save the look to the keyboard.

![Yunzii Light Studio in demo mode](docs/demo.png)

*The screenshot above is demo mode, which runs entirely offline with a
simulated keyboard.*

## First, the important connection bit

**Changing the lighting requires a USB-C cable to the PC.** The stock firmware
does not expose its RGB controls through the 2.4 GHz dongle or Bluetooth.
When the dongle is connected, Light Studio detects the receiver, shows its
battery reading when available, and explains that you need USB-C for lighting.
It never sends vendor commands to make a wireless lighting mode work.

![Light Studio detecting the 2.4G receiver and asking for a USB-C connection](docs/usb-required.png)

Plug the keyboard in over USB-C, close any other VIA/QMK configurator that may
be using the keyboard's raw HID interface, then start (or press **F5** in)
Light Studio. No drivers, firmware flash, or administrator rights are needed.

## Quick start

Run **`dist/YunziiLightStudio.exe`** — it is a self-contained, single-file
Windows build. The executable is not code-signed, so SmartScreen may show a
warning the first time; only run it if you trust this local build.

Want to look around without a keyboard attached? Run the same executable from
PowerShell with:

```powershell
.\dist\YunziiLightStudio.exe --demo
```

Demo mode never opens USB/HID devices and never changes hardware.

### Run from source

Requires Python 3.10+ (built and tested here with Python 3.14.7) on Windows.

```powershell
python -m pip install -r requirements.txt
python -m yunzii_light
# or, with a simulated keyboard:
python -m yunzii_light --demo
```

`hidapi` supplies the native HID backend. The UI uses Tkinter, which is part
of the standard Python Windows installer.

## Using Light Studio

1. **Connect over USB-C.** The status pill at the top right should show the
   connected keyboard and its VIA protocol version.
2. **Pick a pattern** from the Pattern Library. With the keyboard on stock
   firmware, every effect is one of the modes already built into your keyboard.
3. **Shape the color** with the Hue and Saturation sliders, a palette swatch,
   or a hex value such as `#FF8A3D`. Press **Enter** to apply a hex value or
   **Esc** to leave the field unchanged. The brightness slider controls the
   LED output level; setting it to zero turns the backlight dark.
4. **Tune movement** with Speed. It is available for animated patterns.
5. **Save to keyboard** (or **Ctrl+S**) writes the current look to the
   keyboard's persistent lighting memory. **Discard** restores the last look
   read at connection or saved successfully, including the color and brightness.

Changes apply live without being saved. If you unplug the keyboard or the
connection is interrupted, the app keeps checking for it and reconnects
automatically. **F5** asks it to look again immediately.

### A few useful details

- The 20 pattern names are friendly names for the stock firmware's 20 VIA RGB
  Matrix modes. The app sends those modes' numeric IDs directly; it does not
  upload animation frames or custom firmware.
- Color controls are most obvious in *Solid color* and other color-aware
  patterns. Some rainbow or reactive effects use their own colors and may
  react to hue only subtly, or not at all.
- Hex input goes through the keyboard's 8-bit HSV color model, so a hex value
  may come back a rounding step away (for example `#00FF01` instead of
  `#00FF00`). The field refreshes to the actual applied value.
- The stock firmware scales mid-range brightness values internally. For
  example, sending `96` on the VIA `0–255` scale reads back as `95`. The app
  shows the value actually reported by the keyboard, so the slider may settle
  one step below the position you released. This is expected.
- The keyboard preview is an illustration, not a camera feed. It shows the
  selected effect and color approximately; individual LED diffusion, keycap
  legends, and the exact animation timing will differ on real hardware.
- The 2.4G battery reading is best-effort. Some systems/dongles do not answer
  the battery query; the app then shows `BATTERY —` and still works normally.
- Closing the app does not undo unsaved live changes. If you made changes and
  want the old stored look back, reopen the app, connect, and choose Discard.
  The app warns before closing with unsaved non-demo changes.

## Compatibility and what was tested

Target device: **YUNZII B75 PRO MAX with stock QMK/VIA firmware**, wired
USB VID/PID `28E9:31C8`, raw HID usage page `0xFF60`, usage `0x61`, report ID 0.
The app speaks VIA protocol `0x000C` and the standard VIA RGB Matrix custom
channel directly over HID. It does not need the VIA website or app at runtime.

On the development machine:

- The keyboard was present through its **2.4G receiver** (`056D:C077`), with
  no wired VIA lighting collection exposed. Light Studio enumerated it,
  identified the wireless-only situation, and displayed the USB-C guidance.
- A **wired YUNZII B75 PRO MAX** (`28E9:31C8`, stock VIA `0x000C`) was then
  tested over USB-C. The app opened its raw HID interface, read all five
  lighting values, applied and read back brightness, effect, speed and HSV
  color changes, restored the starting look, and received a save
  acknowledgement. The service auto-connection used by the packaged app was
  also exercised against that keyboard.
- The automated suite covers HID transport framing and open-error handling,
  VIA commands, hot-plug recovery, command batching, demo mode and the UI.

Only the B75 PRO MAX's stock lighting was targeted. Reflashed firmware, other
YUNZII models, vendor RGB desktop software protocols, Bluetooth lighting, and
2.4G lighting are out of scope. The app never flashes firmware.

## Troubleshooting

| What you see | What to try |
| --- | --- |
| “Connect via USB-C to light it up” while the dongle is attached | This is expected: wireless dongles cannot change lighting. Plug a USB-C **data** cable into the PC and keyboard. |
| “Looking for a compatible wired keyboard…” with a cable attached | Try another USB port/cable, make sure the keyboard is in wired mode, close other VIA/QMK apps, and press **F5**. |
| “Found a lighting interface, but it did not answer” | Another program may hold the raw HID channel; close it, disconnect/reconnect, press **F5**. Alternatively the keyboard's firmware may not match stock VIA. |
| “HID support is unavailable” | Reinstall the packaged app, or from source run `python -m pip install -r requirements.txt`. |
| Pattern changed but colors look the same | Select a color-aware mode such as **Solid color** or **Breathing**, raise **Brightness**, and try a saturated color. Some effects ignore hue. |
| Saved look did not survive a power cycle | Press **Save to keyboard** while connected and wait for the saved confirmation. Plain live changes are not persistent. |

## Development

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -t . -v    # 57 tests
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
```

The build script runs the tests, then builds the one-file Windows executable
to `dist/YunziiLightStudio.exe`.

### Layout

| Path | Purpose |
| --- | --- |
| `yunzii_light/protocol.py` | HID transport, VIA RGB Matrix commands, optional receiver battery query |
| `yunzii_light/service.py` | Background connection loop, hot-plug recovery, command batching, demo device |
| `yunzii_light/constants.py` | Pattern catalog, palette, VIA IDs and the `LightState` model |
| `yunzii_light/colorutil.py` | Hex parsing and the HSV/RGB conversions shared by UI and protocol |
| `yunzii_light/art.py` | Canvas drawing for the keyboard and illustrative animated previews |
| `yunzii_light/layout.py` | Physical B75 PRO MAX key layout |
| `yunzii_light/app.py` | Tkinter interface and interaction logic |
| `tests/` | Protocol, color, preview, service lifecycle and UI tests |
| `scripts/build.ps1`, `YunziiLightStudio.spec` | Reproducible PyInstaller build |

### Protocol summary

The wired lighting endpoint is found by VIA raw HID usage page `0xFF60`/usage
`0x61`. Commands are 64-byte reports: `[command, channel, value_id, data…]`.
The channel is RGB Matrix `3`; value IDs are brightness `1`, effect `2`,
speed `3`, and HSV color `4`. The app reads the current state, sends
`SET` (`0x07`) commands with the VIA no-EEPROM behavior, and uses the
lighting-channel `SAVE` (`0x09`) only when you click **Save to keyboard**.
With hidapi, the 64-byte report is written in a 65-byte buffer whose first
byte is report ID `0`; reads return the 64 report bytes directly. The app
creates a `hidapi` handle with `device()` and opens the enumerated interface
with `open_path(path)`; reads use positive timeouts.
