# Yunzii Light Studio

A focused Windows desktop app for the **YUNZII B75 PRO MAX** keyboard. Control
the stock RGB lighting — 20 effects, color, brightness, and speed — and make
the on-screen keyboard illustration your own. Version 1.1 adds the preview
keycap editor, notification-area controls, optional Windows startup, and a
preview rotary knob that follows your Windows master volume.

**The keyboard's built-in status LCD is separate.** The small screen between
F12 and the volume knob — which shows battery, time/date, Caps Lock, connection
and Windows/Mac mode information — is managed by the keyboard firmware. Light
Studio does not edit or configure it. The preview keycap editor changes only
the keyboard illustration on your PC.

![Yunzii Light Studio in demo mode](docs/demo.png)

*Demo mode: an offline simulated keyboard with sandboxed preferences.*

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

The preview’s keycap customizations and the Windows volume knob are desktop
features only: they work even when no lighting-capable USB connection exists.

## Quick start

Run **`dist/YunziiLightStudio.exe`** — a self-contained, single-file Windows
build. The executable is not code-signed, so SmartScreen may show a warning
the first time; only run it if you trust this local build.

Want to look around without a keyboard attached? Run:

```powershell
.\dist\YunziiLightStudio.exe --demo
```

Demo mode never opens USB/HID devices, never writes real settings or the
Windows startup registry entry, and never changes hardware. Starting with
`--minimized` opens straight to the notification area when the tray is
available; for example: `.\dist\YunziiLightStudio.exe --demo --minimized`.

### Run from source

Requires Python 3.10+ on Windows (built and tested here with Python 3.14.7).

```powershell
python -m pip install -r requirements.txt
python -m yunzii_light
# or, with a simulated keyboard:
python -m yunzii_light --demo
```

`hidapi` supplies the native HID backend, Tkinter supplies the UI, `pystray`
and Pillow provide the notification-area icon, and `pycaw`/`comtypes` read the
Windows master volume. Tkinter is included with the standard Python Windows
installer.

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

### Customize the preview keycaps

Click **Customize keycaps** at the top of the main window (the same action is
available inside **Settings** as **Open keycap editor**). Click any key in the
illustration, type a new legend of up to 10 characters on one line, and
optionally choose a keycap color from the palette. Leave the legend empty to
hide it on that key. The illustration updates as you type.

- **Clear this key** restores the selected key; **Reset all** restores the
  whole illustration.
- Keycap customizations are saved automatically and persist between launches.
  They are stored per Windows user in
  `%APPDATA%\YunziiLightStudio\settings.json`.
- **This is illustration-only.** Custom legends and keycap colors never
  change the keyboard's built-in status LCD, the real LEDs, the lighting
  baseline, or anything saved on the keyboard. Only **Save to keyboard**
  writes to the keyboard’s memory.
- Demo mode keeps its keycap edits and settings in memory for that session,
  so experimenting cannot change your real saved preferences.

![The preview keycap editor with a custom Q key](docs/keycap-editor.png)

### Settings, the tray, startup, and volume

Open **Settings** from the main header or from the tray menu.

![Light Studio settings](docs/settings.png)

- **Close to the tray** (on by default): clicking the window’s close button
  keeps Light Studio running in the notification area. Right-click its tray
  icon and choose **Quit Light Studio** to exit. If the tray is unavailable,
  closing exits normally. If there are unsaved lighting changes when you quit,
  the app asks first.
- **Minimize to the tray** (off by default): minimizing the window hides its
  taskbar button and moves it to the tray instead.
- **Start with Windows** (off by default): adds or removes a per-user entry
  named `YunziiLightStudio` under
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. It needs no
  administrator rights and stores the command for this app’s current
  executable, or for `pythonw` plus the entry script when running from source.
  If you move the portable executable after enabling it, switch this setting
  off and on again so the stored path is refreshed.
- **Start minimized** (on by default): when starting with Windows, launch
  with `--minimized` and go straight to the tray. You can also use
  `--minimized` manually.
- **Rotate the knob with Windows volume** (on by default): the preview knob
  follows the current Windows default audio output’s master volume from 0 to
  100%, turning from the lower left to the lower right. The pointer is muted
  grey while Windows volume is muted, and rests at its upper-right position
  when the master volume is unavailable or the option is off. The caption
  below the sliders shows the reading. Light Studio only reads the volume —
  it never changes or mutes Windows audio. Updates are polled about every
  350 ms; while the window is in the tray, polling and preview animation are
  paused.

The tray menu contains **Open Light Studio** (also the icon’s default action),
**Customize keycaps…**, **Settings…**, and **Quit Light Studio**. The app needs
a working notification area to stay resident; if tray startup fails it
continues as a normal window and closing still exits cleanly.

### A few useful details

- The 20 pattern names are friendly names for the stock firmware’s 20 VIA RGB
  Matrix modes. The app sends those modes’ numeric IDs directly; it does not
  upload animation frames or custom firmware.
- Color controls are most obvious in *Solid color* and other color-aware
  patterns. Some rainbow or reactive effects use their own colors and may
  react to hue only subtly, or not at all.
- Hex input goes through the keyboard’s 8-bit HSV color model, so a hex value
  may come back a rounding step away (for example `#00FF01` instead of
  `#00FF00`). The field refreshes to the actual applied value.
- The stock firmware scales mid-range brightness values internally. For
  example, sending `96` on the VIA `0–255` scale reads back as `95`. The app
  shows the value actually reported by the keyboard, so the slider may settle
  one step below the position you released. This is expected.
- The keyboard preview is an illustration, not a camera feed. It shows the
  selected effect and color approximately; individual LED diffusion, keycap
  legends (except your preview keycap overrides), and exact animation timing will
  differ on real hardware.
- The 2.4G battery reading is best-effort. Some systems/dongles do not answer
  the battery query; the app then shows `BATTERY —` and still works normally.
- Closing the app does not undo unsaved live changes. If you made changes and
  want the old stored look back, reopen the app, connect, and choose Discard.
  The app warns before exiting with unsaved non-demo changes. Discarding
  lighting changes does not reset keycap or app preferences.
- Your settings file can be removed to restore defaults. The keycap editor’s
  **Reset all** or **Clear this key** only resets the illustration, not the
  tray, startup, or volume preferences.

## Compatibility and what was tested

Target device: **YUNZII B75 PRO MAX with stock QMK/VIA firmware**, wired
USB VID/PID `28E9:31C8`, raw HID usage page `0xFF60`, usage `0x61`, report ID 0.
The app speaks VIA protocol `0x000C` and the standard VIA RGB Matrix custom
channel directly over HID. It does not need the VIA website or app at runtime.

On the development machine:

- The keyboard was present through its **2.4G receiver** (`056D:C077`), with
  no wired VIA lighting collection exposed. Light Studio enumerated it,
  identified the wireless-only situation, and displayed the USB-C guidance.
- A **wired YUNZII B75 PRO MAX** (`28E9:31C8`, stock VIA `0x000C`) was tested
  over USB-C. The app opened its raw HID interface, read all five lighting
  values, applied and read back brightness, effect, speed and HSV color
  changes, restored the starting look, and received a save acknowledgement.
  The service auto-connection used by the packaged app was also exercised
  against that keyboard.
- The **v1.1 preview keycap editor, settings persistence, tray/menu lifecycle,
  Windows startup registration, and Windows volume adapter** are covered by
  the test suite; the Windows startup test round-trips a real entry under a
  separate test value name, and the source UI was rendered and inspected.
  The packaged v1.1 executable was also smoke-tested against the connected
  wired keyboard: it read the lighting state over USB, displayed the live
  20% Windows master-volume reading on the preview knob, and closing its
  window hid it to the tray while the process stayed resident.
- **v1.1.1** renames the preview-only feature to **Customize keycaps** and
  labels it clearly as separate from the keyboard's built-in status LCD.
  The packaged build is checked for the updated label and version.

Only the B75 PRO MAX’s stock lighting was targeted. Reflashed firmware, other
YUNZII models, vendor RGB desktop software protocols, Bluetooth lighting, and
2.4G lighting are out of scope. The app never flashes firmware. Master-volume
feedback covers the Windows default audio output. On systems without one
(headless sessions, no active output, or restricted COM access), the knob
rests and the preview reports the volume as unavailable.

## Troubleshooting

| What you see | What to try |
| --- | --- |
| “Connect via USB-C to light it up” while the dongle is attached | This is expected: wireless dongles cannot change lighting. Plug a USB-C **data** cable into the PC and keyboard. |
| “Looking for a compatible wired keyboard…” with a cable attached | Try another USB port/cable, make sure the keyboard is in wired mode, close other VIA/QMK apps, and press **F5**. |
| “Found a lighting interface, but it did not answer” | Another program may hold the raw HID channel; close it, disconnect/reconnect, press **F5**. Alternatively the keyboard's firmware may not match stock VIA. |
| “HID support is unavailable” | Reinstall the packaged app, or from source run `python -m pip install -r requirements.txt`. |
| Pattern changed but colors look the same | Select a color-aware mode such as **Solid color** or **Breathing**, raise **Brightness**, and try a saturated color. Some effects ignore hue. |
| Saved look did not survive a power cycle | Press **Save to keyboard** while connected and wait for the saved confirmation. Plain live changes are not persistent. |
| Custom key legend or color does not appear on the physical keyboard | That is expected: the preview keycap editor customizes only the on-screen illustration. Lighting is controlled separately. |
| I want to change the time, date, battery or mode shown on the keyboard's built-in LCD | Light Studio does not edit or configure that status LCD; it is managed by the keyboard firmware. Refer to Yunzii's keyboard manual for its built-in display controls. |
| No tray icon after closing the window | Check the hidden-icons overflow in the notification area. If the tray could not start, the app closes normally instead of living hidden. Use **Open Light Studio** from the tray menu, or launch with `--minimized` only once the tray is working. |
| The knob rests or says “WINDOWS VOLUME · unavailable” | Windows did not provide a default audio output reading. Check the output device/audio service. The app still controls the keyboard lighting normally. |
| Start with Windows does not find the app after moving the executable | Re-enable **Start with Windows** from the executable’s new location so the Run entry points at it. |

## Development

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -t . -v    # 87 tests
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
```

The build script runs all tests, then builds the one-file Windows executable
to `dist/YunziiLightStudio.exe`. The new desktop integrations are Windows
features (system tray, registry startup, Windows master volume); their
non-Windows fallbacks are non-fatal.

### Layout

| Path | Purpose |
| --- | --- |
| `yunzii_light/protocol.py` | HID transport, VIA RGB Matrix commands, optional receiver battery query |
| `yunzii_light/service.py` | Background connection loop, hot-plug recovery, command batching, demo device |
| `yunzii_light/constants.py` | Pattern catalog, palette, VIA IDs and the `LightState` model |
| `yunzii_light/colorutil.py` | Hex parsing and the HSV/RGB conversions shared by UI and protocol |
| `yunzii_light/art.py` | Canvas drawing for the keyboard, volume knob, and illustrative animated previews |
| `yunzii_light/layout.py` | Physical B75 PRO MAX key layout |
| `yunzii_light/app.py` | Tkinter interface and interaction logic, tray and volume lifecycle |
| `yunzii_light/display.py` | Preview-only key legend/keycap color overrides and normalization |
| `yunzii_light/display_editor.py` | Preview keycap editor window (named "Customize keycaps" in the UI) |
| `yunzii_light/settings.py` | Per-user preferences and atomic JSON store |
| `yunzii_light/settings_ui.py` | Settings window |
| `yunzii_light/startup.py` | HKCU Run registration and startup command builder |
| `yunzii_light/tray.py` | `pystray` wrapper; menu callbacks enqueue work for Tk |
| `yunzii_light/volume.py` | Read-only Windows default playback master volume adapter |
| `tests/` | Protocol, color, preview, service, settings, desktop integration and UI tests |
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
