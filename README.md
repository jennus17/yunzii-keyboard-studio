# Yunzii Keyboard Studio

A focused Windows desktop app for the **YUNZII B75 PRO MAX** keyboard. Control
the RGB lighting — 20 stock effects, color, brightness, speed, and a saved
per-key color mix — and customize the keyboard's built-in **160 × 96 LCD**: send
your own picture or GIF, switch its screen, sync its clock, and clear stored
media. It also edits the keyboard's **Windows and macOS Fn shortcuts**, adds live
indicator lights to the illustrated keyboard, and can close to the tray, start
with Windows, and rotate its virtual knob with Windows volume.

![Yunzii Keyboard Studio in demo mode, with Per-key colors in the header](docs/demo.png)

*Demo mode is an offline simulated keyboard. Nothing on real hardware changes.*

## Connection: wired USB and 2.4G

**Keyboard Studio controls lighting, the LCD, and Fn shortcuts over the wired
USB-C data connection.** The 2.4G dongle is detected for status and a
best-effort battery reading only; this app cannot change lighting through the
dongle or Bluetooth. Yunzii's original software uses a separate proprietary
wireless path, which Keyboard Studio does not implement.

- **Stock firmware:** connect a USB-C data cable to the PC and set the keyboard
  to **USB / wired mode**.
- **Optional hybrid firmware:** attach the USB-C data cable and leave the
  physical switch wherever it is — even on **2.4G**. Cable presence selects
  wired USB automatically, and the app connects without a manual mode change.
  This was confirmed on a physical B75 PRO MAX.
- **Trade-off of hybrid firmware:** while the cable is attached, the keyboard
  uses wired USB and stops 2.4G/Bluetooth output. Unplug the cable to return to
  the switch-selected wireless mode. To type wirelessly while charging, keep the
  keyboard on stock firmware.
- If Keyboard Studio says **Wired mode needed**, the keyboard's firmware is not
  selecting wired USB automatically. Switch to USB/wired mode using the
  keyboard's mode control and press **Try again** (or **F5**).
- If it asks for a USB-C connection while only the dongle is attached, connect a
  USB-C **data** cable. The receiver cannot change lighting or the LCD.

Keyboard Studio needs no drivers, firmware flash, or administrator rights for
its stock features. Close VIA, Vial, QMK configurator, or other keyboard tools
that may be holding the raw-HID interface.

## Download and run

Use the portable single-file executable, **`YunziiKeyboardStudio.exe`**, from
the [latest release](https://github.com/jennus17/yunzii-keyboard-studio/releases/latest).
It is not code-signed, so SmartScreen may warn on first launch.

```powershell
# Normal use — starts in the tray when available
.\dist\YunziiKeyboardStudio.exe

# Explore without a keyboard attached
.\dist\YunziiKeyboardStudio.exe --demo

# Start in the notification area
.\dist\YunziiKeyboardStudio.exe --minimized
```

Demo mode never opens HID devices, changes hardware, or writes Windows startup
entries. Its LCD, shortcut, and per-key controls run against a simulated
keyboard.

### Run from source

Requires Python 3.10+ on Windows (developed with Python 3.14.7).

```powershell
python -m pip install -r requirements.txt
python -m yunzii_light          # or: python -m yunzii_light --demo
```

`hidapi` supplies the native HID backend, Tkinter supplies the UI, `pystray`
and Pillow provide the tray icon and LCD image preparation, and
`pycaw`/`comtypes` read the Windows master volume.

## Lighting

Choose a pattern from the **Pattern Library**, then shape it:

- **Color:** use Hue and Saturation sliders, a palette swatch, or a hex value
  such as `#FF8A3D` (press **Enter** to apply or **Esc** to leave it unchanged).
- **Brightness and speed:** brightness sets the LED output level; speed is
  available for animated patterns.
- **Save to keyboard** (or **Ctrl+S**) writes the current look to the keyboard's
  lighting memory. **Discard** restores the last connected or saved look.
- Changes apply live and do not persist until saved. The app reconnects
  automatically after a disconnect; **F5** triggers an immediate rescan.
- With stock firmware, the Pattern Library contains the keyboard's 20 built-in
  effects. Some rainbow or reactive patterns use their own colors, so changing
  hue may have little or no visible effect.

### Per-key colors — optional hybrid firmware

The **Per-key colors** editor paints each of the 81 keys independently. The
illustration previews the color mix sent to the keyboard's **85 addressable
LEDs**; Enter and left Shift each use two LEDs.

![The Per-key colors editor showing the Aurora mix](docs/per-key-colors.png)

![Per-key Paint mode with three brush colors painted across the keyboard](docs/per-key-paint.png)

![Saved per-key mix selected in the Pattern Library](docs/pattern-library-saved-mix.png)

Stock firmware does not expose per-key color memory. On a stock keyboard the
editor is read-only and shows `STOCK FIRMWARE · READ ONLY`. Per-key colors
require the optional [hybrid firmware](#firmware-per-key-colors-and-automatic-usb).

With a hybrid keyboard connected:

1. In **Select** mode, click a key to edit it. Its name, color chip, and hex
   value appear on the right. Drag the **Hue** and **Saturation** sliders for
   fine color control, type a hex color and press **Enter**, choose one of the
   ten palette colors, apply a quick palette, or use **Clear this key**.
2. Switch **Tool** to **Paint** to color directly on the keyboard canvas. Click
   for one dab, or hold and drag for a stroke. The hit target follows the visible
   keycap, including its rounded corners; gaps and margins do not paint the
   wrong key. Fast drags fill in keys crossed between pointer samples. In Paint
   mode, the Hue and Saturation sliders, a palette color, or a hex value set the
   brush without changing the draft; **Fill all keys** applies the brush to all
   81 keys. Hue and Saturation update the color live, preserve its brightness,
   and work on an unlit key too.
3. **Quick palettes** replace the draft with a gradient: **Aurora, Sunset,
   Lagoon, Rainbow, Ember, Sakura, Ocean, Neon, Candy, Forest, Twilight, or
   Frost**. **Clear all** turns the draft black. These actions do not save.
4. **Save to keyboard** sends all 85 LED colors, activates the custom Direct
   effect, reads the colors back, and commits the mix to the keyboard's
   per-key EEPROM. The footer confirms when the editor is in sync. Treat the
   first save as a test: power-cycle the keyboard and confirm the mix returns
   before relying on it.
5. **Discard edits** restores the last loaded or saved mix. **Done** closes the
   editor and asks before discarding unsaved edits. The mix lives on the
   keyboard, not on this PC.

Once a mix is stored, the main **Pattern Library** includes
**20 · Saved per-key mix**, with a six-dot preview of its colors. Selecting it
switches the keyboard back to the saved Direct effect; selecting any ordinary
pattern leaves the mix stored. This entry appears only when connected to hybrid
firmware that can return its 85 stored colors.

While the saved mix is active, the main window shows **PER-KEY · SAVED MIX** and
disables the shared brightness, speed, palette, and hex controls: per-key color
and brightness are edited in the Per-key colors window. The preview is an
illustration; LED diffusion on the real board can make it look different.

## Customize the keyboard LCD

Connect over USB-C and click **Customize LCD** in the header, the tray menu, or
Settings. The preview is local; nothing is sent until you press **Send to LCD**.

![The LCD Home preview with live date and clock](docs/lcd-home.png)

![The LCD workbench adjusting a picture with a before-adjustments reference beside the live 160 × 96 preview](docs/lcd-customizer.png)

The built-in Home screen follows the PC's date and clock for its local preview;
its battery glyph is illustrative. **Picture** and **GIF** show the frame that
is currently being prepared. Only **Send to LCD** writes to the keyboard.

- **Choose picture…** accepts PNG, JPEG, BMP, WebP, or TIFF. **Choose GIF…**
  accepts animated GIFs. The editor always shows a **Source · Before
  adjustments** reference beside your edited preview, so you can compare
  brightness and framing changes. Built-in demo files are available in
  simulated mode. Your original PNG or GIF is never modified.
- **Fit** shows the whole image with black bars, **Fill** crops to cover the
  160 × 96 screen, and **Stretch** ignores aspect ratio. **Rotation** supports
  90°, 180°, and 270°.
- **Adjust image** adds **Brightness** (−100…+100%), **Gamma** (0.5…2.0×),
  **Zoom** (1.0…3.0×), and horizontal/vertical **Pan**. The zoom and pan
  controls switch to Fill mode when you begin framing; **Reset framing**
  returns to 1.0× centered. **Reset color** clears brightness and gamma. These
  edits apply to the LCD copy only.
- **GIF timing** includes inclusive **first/last-frame trim** buttons and
  sliders. **Uniform · steady FPS** samples the kept frames evenly and lets
  you choose 1–60 FPS. **Original timing · auto FPS** picks one display rate
  and repeats frames to approximate the GIF's own per-frame delays. For a
  trimmed GIF, previews and uploads include only its selected frames.
- **GIF upload size** offers **Fast · 48 frames** (default) and **Full · 160
  frames**. Changing the cap updates how many frames are sent. Upload speed
  depends on the keyboard's mandatory settling delays, so full-length GIFs
  take substantially longer. The preview caches resized frames and advances
  on a steady clock across loop boundaries, pauses, and step buttons. You can
  also use **Pause/Play**, **Prev/Next**, Space, and the Left/Right arrows to
  inspect frames. Changes made while dragging a slider are applied once the
  drag settles instead of decoding the source on every mouse move.
- **Recent files · reopen with your saved look** remembers your last six
  opened files and their framing, color, trim, and timing settings locally on
  this PC. Reopening a file restores that recipe; it is only a local editing
  convenience. A missing file is removed from the list when selected. No
  file contents are stored in settings.
- **Send to LCD** replaces the stored picture or GIF and switches to that page.
  A GIF upload can be cancelled; cancellation happens between packets, so the
  stored animation may be incomplete — send it again or clear it first.
  **Send to LCD** is a separate action from saving your edit recipe.
- The footer shows a **rough transfer estimate** for the prepared picture or
  GIF, including the keyboard's mandatory settling pauses. It is a guide at a
  nominal USB report rate, not a stopwatch: retries, hubs, firmware waits, and
  the cable can add time. The estimate does not change the transfer itself.
- **Home**, **Picture**, and **GIF** switch pages without uploading. **Sync clock
  to this PC** sends the current date and time. **Picture** offers **Clear
  stored picture**; **GIF** offers **Clear stored GIF**. Clear actions require
  a second click and remove only the stored media for that page.

![The GIF timing workspace with a trimmed frame range, Pause and step controls](docs/lcd-gif-timing.png)

Picture and GIF uploads write to LCD flash storage, so avoid unnecessary
repeats. LCD changes are independent of the saved lighting profile. Keep the
cable connected during transfers. Close other keyboard tools if a transfer
times out, then reconnect USB-C and retry.

### Can I customize the built-in Home screen?

**Not by replacing its layout with your own design using the documented LCD
commands today.** Home is drawn by the keyboard's firmware: it shows the clock,
date, and status indicators, and the app can switch to it, synchronize the
clock with the PC, and preview it. `Fn + End` switches between 12-hour and
24-hour time.

Our research found community tools that document page selection, clock sync,
and uploads to the **Picture** and **GIF** pages; we found no public command or
official customization guide for replacing the Home page's clock/status layout
with a custom background or widgets. The practical route for your own artwork
is therefore **Picture** (a still design) or **GIF** (a looping design). The
separate power-on animation slot mentioned by community tools is not the Home
screen and is not implemented here.

## Fn shortcuts

Click **Fn shortcuts** in the header or tray menu. The app reads two VIA
dynamic-keymap layers — **Windows** (layer 1) and **macOS** (layer 3) — with 33
and 30 assigned Fn positions respectively.

![The Fn shortcuts editor showing the Windows layer](docs/fn-shortcuts.png)

Choose a layer and a key on the left, then an action on the right. The picker
includes lighting, LCD pages, clock controls, Bluetooth/2.4G host selection, OS
switching, media keys, Windows-key lock, battery level, and system actions. The
keyboard's **Reset** action is deliberately omitted.

Every reassignment is written, read back, and persisted immediately in EEPROM;
there is no separate Save button. If verification fails, the app rolls back the
changed bindings. **Refresh** re-reads both layers. **Restore stock** (confirmed
with a second click) restores the captured factory actions. Only Fn positions in
layers 1 and 3 are changed; normal typing layers, lighting, and the LCD are left
alone. Shortcut editing requires a wired USB-C connection.

## Settings and the tray

![Keyboard Studio settings](docs/settings.png)

- **Close to the tray** (default on): the window close button keeps the app
  running in the notification area. Right-click the tray icon and choose
  **Quit Keyboard Studio** to exit. If tray support is unavailable, closing
  exits normally. Unsaved lighting changes prompt before exit, and an active LCD
  transfer blocks exit until finished.
- **Minimize to the tray** (default off): minimizing hides the taskbar button
  and uses the tray instead.
- **Start with Windows** (default off): adds or removes the current user's
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` entry named
  `YunziiLightStudio`. It needs no administrator rights. If you move the
  portable executable, toggle this setting off and on to refresh the path.
- **Start minimized** (default on for Windows startup): uses `--minimized` to
  start in the tray. You can pass the same flag manually.
- **Rotate the knob with Windows volume** (default on): the preview knob follows
  the current default playback device's master volume from 0–100%, turns grey
  when muted, and rests at upper-right when unavailable or disabled. The app
  only reads volume, polling about every 350 ms while visible. Animation and
  volume polling pause in the tray.

### Live status lights

The illustrated keyboard includes the hardware's indicator column between
Backspace and Delete, in order: **CAPS**, **WIN**, **2.4G**, **BT**. A glowing
dot is on, a dark dot is off, and a hollow ring means the app cannot determine
the state.

- **CAPS** follows Windows' persistent Caps Lock toggle and refreshes about
  every 180 ms.
- **2.4G** indicates that the B75 PRO MAX receiver is present in Windows'
  device list. This is presence telemetry, not proof of which radio is actively
  transmitting; the dongle may remain attached alongside USB-C.
- **BT** lights when Windows exposes another matching YUNZII B75 HID interface.
  It is absent on some systems, so an unlit BT light does not prove Bluetooth is
  off.
- **WIN** is intentionally hollow because the stock wired VIA interface cannot
  read the keyboard's internal Fn+Win lock state.

The tray menu offers **Open Keyboard Studio**, **Customize LCD…**, **Fn
shortcuts…**, **Settings…**, and **Quit Keyboard Studio**.

### Useful details

- The 20 stock pattern names are friendly labels for VIA RGB Matrix modes; the
  app sends the modes' numeric IDs and never flashes firmware by itself.
- Hex colors pass through 8-bit HSV, so the readback can be one rounding step
  away (for example `#00FF01` for `#00FF00`). The field displays the applied
  value. Stock firmware's internal brightness scaling can make a slider settle
  one step below its release position.
- The 2.4G battery reading is best-effort; some systems/dongles do not answer,
  in which case the app shows `BATTERY —` and continues normally.
- Closing does not undo unsaved live lighting changes. Reopen and connect to
  discard or save them.
- Preferences live in `%APPDATA%\YunziiLightStudio\settings.json`. Removing the
  file restores defaults.

## Firmware: per-key colors and automatic USB

The optional, **unofficial** hybrid firmware adds per-key lighting and automatic
wired-USB selection when the cable is attached. The ready-to-flash bundle,
licensed source, checksums, and full walkthrough are in
[`firmware/yunzii-b75-pro-max-hybrid-v1.0.1`](firmware/yunzii-b75-pro-max-hybrid-v1.0.1/README.md).

![Three-step hybrid firmware guide: enter STM32 DFU, flash the .bin in QMK Toolbox, plug in with the switch on 2.4G, and verify the app badge](docs/firmware-guide-v1.0.1.png)

### Flash it in three stages

1. **Back up first.** Note your keymaps and settings. This third-party firmware is
   derived from a community QMK/Vial fork rather than a vendor release. EEPROM
   compatibility with Yunzii stock firmware is not guaranteed, and the bundle
   does not contain a stock recovery image. Obtain the correct official B75 PRO
   MAX firmware from Yunzii support before flashing.
2. **Enter the STM32 bootloader.** Close Keyboard Studio, VIA, Vial, and other
   keyboard tools. Download and extract the
   [firmware bundle](firmware/yunzii-b75-pro-max-hybrid-v1.0.1/README.md).
   Verify `yunzii_b75_pro_max_hybrid.bin` against the SHA-256 below. Unplug the
   keyboard, hold **Esc**, plug the USB-C data cable back in while holding it,
   and release once the bootloader appears. In
   [QMK Toolbox](https://qmk.fm/toolbox/), open that `.bin` under **Local file**
   and wait for the STM32 DFU device to appear. The `MCU (AVR only)` selector
   does not apply. Click **Flash** and do not unplug or type during the write.
3. **Reconnect and verify.** Leave the physical switch on **2.4G**, attach the
   USB-C data cable, and open Keyboard Studio. The header should read
   **CONNECTED · WIRED USB · VIA 0x0009**, and **Per-key colors** should show
   **HYBRID FIRMWARE · 85 LEDS**. Paint a key, choose **Save to keyboard**, wait
   for confirmation, then close the editor. The **Saved per-key mix** entry
   appears in the Pattern Library. Unplugging the cable returns to the
   switch-selected wireless mode.

With this firmware, **any attached cable selects wired USB and pauses 2.4G/BT
output**, including while charging. For wireless typing, unplug the cable and
keep the keyboard on stock firmware if charging and typing wirelessly at the
same time matters to you.

The firmware was flashed and confirmed working on one physical B75 PRO MAX:
with the cable attached and the switch left on 2.4G, Keyboard Studio connected
automatically. Per-key painting was reported working on hardware. The saved mix
and readback after a power cycle are covered by automated tests but still need
independent confirmation on your board. This is not a guarantee for every
production revision.

Firmware BIN SHA-256:

```text
87117053C20399ABA9B8FF620C15C8C59CF8C3ACFE1611600D8A08E6300BE74B
```

## Compatibility and verification

Target: **YUNZII B75 PRO MAX**, USB VID/PID `28E9:31C8`, raw HID usage page
`0xFF60`, usage `0x61`, report ID 0. Stock lighting uses VIA protocol `0x000C`
and the standard RGB Matrix channel. The hybrid firmware reports VIA `0x0009`
and adds VialRGB Direct plus the per-key readback/persistence extension. LCD
commands use the same wired raw-HID endpoint with a 63-byte vendor frame.
Shortcut changes use VIA dynamic-keymap commands.

- Stock wired lighting read/change/save was exercised on physical hardware,
  including LCD Home-page selection, clock/date sync, and Fn-layer readback.
- Picture/GIF uploads and shortcut writes are covered by protocol, simulated-HID,
  and UI tests; the upstream LCD project documents still-picture upload as
  hardware-confirmed. The app never flashes firmware.
- Per-key mapping, hue and saturation brush/key edits, rendered LED-to-key
  placement for all 81 keys, VialRGB
  framing, readback, save/discard, exact pointer hit-testing, gap rejection,
  fast-stroke interpolation, the saved-mix library entry, and stock-firmware
  refusal are covered by automated tests.
- The hybrid image is compiled and statically checked; its cable-auto-USB
  behavior and per-key painting were tested by the project owner on the physical
  keyboard. The packaged app was also smoke-tested with real pointer input in
  demo mode: Paint → drag → palette → Fill all → Save → ordinary pattern →
  Saved per-key mix.
- Automated suite: **220 tests**. The single-file executable is built with
  PyInstaller; the build verifies the real `hidapi` backend imports before
  packaging.
- Other YUNZII models, other firmware variants, vendor cloud features, and
  2.4G/Bluetooth lighting, LCD, or shortcut writes are out of scope.
- Windows tray, registry startup, and master-volume features have non-Windows
  fallbacks. Master-volume feedback covers the Windows default playback device.

## Troubleshooting

| What you see | What to try |
| --- | --- |
| “Connect via USB-C to customize” with only the dongle attached | Plug in a USB-C **data** cable. The 2.4G receiver cannot change lighting or the LCD. |
| **“WIRED MODE NEEDED”** while a cable is attached | The keyboard's firmware is not selecting wired USB automatically. Choose USB/wired mode with the physical switch or its shortcut, keep the cable attached, and press **Try again**. |
| “Looking for a compatible wired keyboard…” with a cable attached | Try another USB port or cable, confirm USB/wired mode, close other keyboard tools, press **F5**. |
| “Found a lighting interface, but it did not answer” | Close other VIA/QMK or vendor apps, reconnect USB-C, press **F5**. If on 2.4G, switch to USB/wired mode as above or install the current hybrid firmware. |
| “HID support isn’t installed” | Run the packaged executable; if running from source, reinstall `requirements.txt` in a clean environment. Do not install the unrelated legacy `hid` package. |
| No live lighting changes | Press **Save to keyboard** and wait for confirmation. Live changes are not persistent until saved. |
| LCD send does nothing | Confirm the header says **Connected · wired USB**, keep the cable attached, close other keyboard tools, then retry. |
| LCD picture is cropped or stretched | Choose **Fit**, or adjust **Rotation**. **Fill** intentionally crops; **Stretch** changes proportions. |
| GIF is slow or missing frames | Use **Fast · 48 frames**, shorten the GIF, or increase **GIF playback FPS**. Long GIFs are sampled to the selected frame cap. |
| GIF timing preview does not match every source frame exactly | **Original timing** repeats frames at one display rate to approximate the trimmed GIF's delays; use **Uniform** at your chosen FPS for an exact even cadence. |
| A color or framing change is not sent yet | The preview and saved local recipe update automatically; press **Send to LCD** when you are ready to write the prepared image or GIF to the keyboard. |
| Cancelled GIF looks wrong | Cancellation stops between packets and may leave an incomplete animation. Send it again or use **Clear stored GIF**. |
| Clear action did not delete media | It needs a second click to confirm. Picture and GIF clears are separate. |
| Shortcut editor asks for USB-C | Shortcut reads/writes use the wired VIA interface. Attach USB-C, choose the right layer, and press **Refresh**. |
| Shortcut change did not stick | Close other keyboard tools, reconnect USB-C, retry. The app reads back and rolls back failed changes. **Restore stock** resets only the two Fn layers. |
| Per-key editor shows `STOCK FIRMWARE · READ ONLY` | Stock firmware has no per-key storage. Use the normal patterns or install the optional hybrid firmware. |
| Per-key controls stay read-only after flashing | Confirm the image flashed, reconnect USB-C, close other VIA/Vial tools, press **F5**; the green `HYBRID FIRMWARE · 85 LEDS` badge must appear. |
| Saved mix missing from the Pattern Library | It is shown only with hybrid firmware that returns 85 stored colors. Reopen **Per-key colors** to verify the readback, save if needed, then close the editor. |
| Per-key save failed or changed after power-off | The hybrid firmware is unofficial and tested on one board. Keep the USB cable attached during Save, wait for readback confirmation, reconnect, and verify persistence before relying on it. |
| Main sliders are disabled on the saved mix | That is the Direct effect. Edit its colors in **Per-key colors**, or choose an ordinary pattern to restore shared controls. |
| No tray icon after closing | Check the hidden-icons area. If the tray failed to start, the app exits normally. Re-enable tray behavior or launch with `--minimized` once available. |
| Knob rests or says volume unavailable | Windows supplied no default playback reading. Check the output device and audio service; keyboard control still works. |
| Start with Windows cannot find the app after moving it | Toggle **Start with Windows** off and on from the new executable location. |

## Development

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -t . -v    # 220 tests
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
```

The build script runs all tests, then creates the one-file executable at
`dist/YunziiKeyboardStudio.exe`.

| Path | Purpose |
| --- | --- |
| `yunzii_light/protocol.py` | HidApi transport, stock VIA RGB Matrix, VialRGB Direct framing/detection, raw reports, receiver battery query |
| `yunzii_light/perkey.py`, `perkey_ui.py` | 85-LED mapping, rounded-keycap hit testing, paint/fill, 12 gradients, and the Per-key colors editor |
| `yunzii_light/lcd_protocol.py`, `lcd_device.py`, `lcd_image.py`, `lcd_ui.py` | Validated LCD packets and transport; local picture/GIF workbench with framing, brightness/gamma, trimmed source timing, playback, and recent edit recipes |
| `yunzii_light/shortcuts.py`, `shortcuts_ui.py` | Fn-layer tables, action catalog, rollback-safe edits, and the shortcut window |
| `yunzii_light/service.py` | Connection loop, recovery, lighting batches, LCD/shortcut/per-key jobs, and demo device |
| `yunzii_light/constants.py`, `colorutil.py`, `art.py`, `layout.py` | Effects/palette/model, color conversions, keyboard drawing, physical layout |
| `yunzii_light/indicator_status.py` | Read-only Caps Lock and USB-presence indicators |
| `yunzii_light/app.py`, `settings.py`, `settings_ui.py`, `startup.py`, `tray.py`, `volume.py` | Tk interface, preferences, settings window, startup, tray, and volume |
| `tests/` | Protocol, per-key, LCD, image, color, service, settings, integration, and UI coverage |
| `scripts/build.ps1`, `YunziiKeyboardStudio.spec` | Reproducible PyInstaller build |
| `firmware/yunzii-b75-pro-max-hybrid-v1.0.1/` | Current optional hybrid firmware: BIN/HEX, patch, source, licence, checksums, flash and recovery guide |
| `THIRD_PARTY_NOTICES.md` | LCD and firmware attribution/licence notices |

### Protocol summary

Wired raw HID lighting uses 64-byte frames `[command, channel, value_id, data…]`
on RGB Matrix channel `3`. Value IDs are brightness `1`, effect `2`, speed `3`,
and HSV color `4`. The app sends `SET` (`0x07`) without writing EEPROM and sends
`SAVE` (`0x09`) only on **Save to keyboard**. With hidapi, writes use a 65-byte
buffer whose first byte is report ID `0`; `device()` enumerates and
`open_path(path)` opens the interface.

VialRGB uses the same report with command byte `0x07` for SET or `0x08` for GET;
there is no channel byte. Byte 1 is the subcommand. GET `0x40` returns VialRGB
info, `0x43` the LED count. SET `0x41` selects a mode via a little-endian 16-bit
mode ID plus speed, hue, saturation, and brightness; Direct is mode `1`. SET
`0x42` sends a Direct chunk as a little-endian LED index, count, then `(H, S, V)`
triples, up to nine LEDs per report (ten chunks for 85 LEDs). Keyboard Studio's
firmware extension GET `0x45` accepts a little-endian start index and returns a
count plus color triples for readback. Editing is enabled only after the probe
reports 85 VialRGB LEDs and the extension answers; the app validates every
chunk, reads the colors back, and then flushes persistence with VIA SAVE.
Frames and EEPROM layout are documented in the
[firmware guide](firmware/yunzii-b75-pro-max-hybrid-v1.0.1/README.md).

LCD commands use validated frames through the same unnumbered endpoint: inner
header `A5 5A`, command, 16-bit payload length, CRC16/MODBUS, then payload. Only
safe outer opcodes announce (`0x40`), data (`0x41`), and finish (`0x42`) are
emitted. Pictures are 160 × 96 RGB565 big-endian (30,720 bytes). Clock sync
sends local date and time. GIF upload is capped at 160 frames and 60 FPS. The
transport checks echoes, retries busy/timeouts a bounded number of times, and
marks an upload complete only after every step is acknowledged. The LCD command
work is adapted from the MIT-licensed
[`yunzii-b75-lcd`](https://github.com/syauqi/yunzii-b75-lcd) and
[`yunzii-b75-tui`](https://github.com/hamen/yunzii-b75-tui); see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). GIF clearing uses the
upstream hardware-verified two-command sequence. Cancellation is checked before
each packet and during every required settling wait. Upload-size presets
resample frames; they never shorten the keyboard's mandatory delays.

Shortcut edits use VIA dynamic-keymap commands on the wired endpoint: layer
count `0x11`, get keycode `0x04`, set keycode `0x05`. A set carries layer, row,
column, and a big-endian 16-bit keycode. The app verifies acknowledgement, reads
it back, and restores earlier values if verification fails. QMK's setter
commits to EEPROM, so shortcut edits persist without a separate save command.
Only the 33 Windows Fn and 30 macOS Fn positions captured from this keyboard
are read or written.
