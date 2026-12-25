# Yunzii Keyboard Studio

A focused Windows desktop app for the **YUNZII B75 PRO MAX** keyboard. Control
the stock RGB lighting — 20 effects, color, brightness, and speed — and
customize the keyboard's built-in **160 × 96 LCD**: send your own picture or
GIF, switch its screen, sync its clock, and clear a stored picture or GIF. It
can also read and customize the keyboard's real **Windows and macOS Fn
shortcuts**.

**New in 1.8:**

- Your **saved per-key mix** now has its own **Saved per-key mix** entry (20)
  in the Pattern Library on hybrid firmware. Click it to switch the keyboard
  straight back to the colors stored on the board.
- Painting follows the **actual visible keycap** under the pointer, including
  its rounded corners. Gaps and the outer margin no longer select a neighbour,
  and fast drags fill in every key crossed between mouse events.
- **Hybrid firmware v1.0.1 is available:** plugging in the USB-C cable now
  selects wired USB automatically even when the physical switch stays on 2.4G.
  It was flashed and confirmed working on a B75 PRO MAX with the switch left
  on 2.4G. See the [v1.0.1 step-by-step firmware guide](firmware/yunzii-b75-pro-max-hybrid-v1.0.1/README.md),
  including its trade-off: wired USB is used, and wireless output pauses,
  whenever the cable is attached.
- On hybrid v1.0.0, a cable alone is not enough while the keyboard remains set
  to its 2.4G connection. Keyboard Studio detects that state and says
  **Wired mode needed**. This is a requirement of that QMK/VIA firmware, not a
  claim about Yunzii's original software, which uses a different control path.
  It reconnects automatically when you switch the keyboard to USB/wired mode.

Version 1.7 introduced the **Paint** brush for clicking or dragging across
keys, **Fill all keys**, and **12 quick palettes** — Aurora, Sunset, Lagoon,
Rainbow, Ember, Sakura, Ocean, Neon, Candy, Forest, Twilight, and Frost.

The **Per-key colors** editor was introduced in 1.6. It paints each key
separately on a live keyboard canvas with hex, palette colors, gradient
presets, and save/read-back. Per-key lighting is not available in the stock
firmware, so the window is read-only on an unmodified keyboard. The optional,
unofficial **hybrid firmware** adds this capability. It has been flashed and
per-key painting was confirmed working on a physical B75 PRO MAX. Saving and
restoring across a power cycle still need confirmation on your own board.
See [Per-key colors](#per-key-colors-optional-hybrid-firmware)
and the [firmware notes](firmware/yunzii-b75-pro-max-hybrid-v1.0.0/README.md)
before flashing. All the stock lighting, LCD, shortcut, tray, startup, and
volume features keep working without flashing anything.

Version 1.5 added the live Caps Lock/WIN/2.4G/BT indicators to the illustrated
keyboard preview and renamed the app and executable to **Yunzii Keyboard
Studio**. Earlier releases added cancellable LCD transfers, screen-specific
actions, Fn shortcuts, the tray, startup, and master-volume feedback.

The old preview-only keycap editor has been **removed**. Customizing the
preview's fake keycaps is not the same as customizing the keyboard's LCD. The
**Customize LCD** window works with the real screen on the keyboard.

![Yunzii Keyboard Studio in demo mode, with Per-key colors in the header](docs/demo.png)

*Demo mode: an offline simulated keyboard with sandboxed preferences and a
simulated LCD and per-key lighting. Nothing on real hardware changes.*

## First, the important connection bit

**For Keyboard Studio on stock firmware or hybrid v1.0.0, changing the lighting
or LCD requires a USB-C data cable to the PC *and* the keyboard set to
USB/wired mode.** In 2.4G or Bluetooth mode, that hybrid firmware keeps using
its wireless interface and does not answer VIA lighting requests on the cable.
Keyboard Studio does not emulate Yunzii's original software and does not
implement its 2.4G control path.

Yunzii's original software reportedly can change the lighting over the
connected cable without moving the keyboard out of 2.4G mode. That is a useful
distinction: **the "Wired mode needed" message explains this app's QMK/VIA
firmware, not the capability of the original Yunzii software.** We have not
reverse-engineered Yunzii's protocol.

**With [hybrid firmware v1.0.1](firmware/yunzii-b75-pro-max-hybrid-v1.0.1/README.md),
our QMK/VIA app now works with the switch left on 2.4G.** Attaching the USB-C
cable selects wired USB automatically; this was flashed and confirmed working
on hardware. Code-wise, the board's existing `PLUG_IN` signal takes priority
over the wireless switch pins. Remove the cable to return to the
switch-selected wireless mode. While the cable is attached the keyboard uses
wired USB and stops 2.4G/Bluetooth output, so charging on a cable while typing
wirelessly still requires v1.0.0.

If a cable is attached while hybrid v1.0.0 is still in 2.4G mode, Keyboard
Studio shows **Wired mode needed** instead of blaming a broken lighting
interface. Switch the keyboard to USB/wired mode using its mode switch or
shortcut, then press **Try again** if needed. Once the keyboard is in wired
mode, Keyboard Studio connects automatically.

![Keyboard Studio explaining that the cable is connected but the keyboard is still in 2.4G mode](docs/wired-mode-needed.png)

With only the dongle connected, Keyboard Studio detects the receiver, shows its
battery reading when available, and explains that the keyboard needs both the
cable and wired mode. It never sends vendor commands to make a wireless
lighting or LCD mode work.

![Keyboard Studio detecting the 2.4G receiver and asking for a USB-C connection](docs/usb-required.png)

Plug the keyboard in over USB-C and set it to USB/wired mode, close any other
VIA/QMK configurator or Yunzii web tool that may be using the keyboard's raw
HID interface, then start (or press **F5** in) Keyboard Studio. No drivers,
firmware flash, or administrator rights are needed for the stock lighting, LCD,
and shortcut features. Flashing the optional hybrid firmware is only required
for per-key colors.

## Quick start

Run **`dist/YunziiKeyboardStudio.exe`** — a self-contained, single-file Windows
build. The executable is not code-signed, so SmartScreen may show a warning
the first time; only run it if you trust this local build.

Want to look around without a keyboard attached? Run:

```powershell
.\dist\YunziiKeyboardStudio.exe --demo
```

Demo mode never opens USB/HID devices, never writes real settings or the
Windows startup registry entry, and never changes hardware. Its LCD upload,
clock sync, page change, and delete controls run against a simulated service.
Starting with `--minimized` opens straight to the notification area when the
tray is available; for example: `.\dist\YunziiKeyboardStudio.exe --demo --minimized`.

### Run from source

Requires Python 3.10+ on Windows (built and tested here with Python 3.14.7).

```powershell
python -m pip install -r requirements.txt
python -m yunzii_light
# or, with a simulated keyboard:
python -m yunzii_light --demo
```

`hidapi` supplies the native HID backend, Tkinter supplies the UI, `pystray`
and Pillow provide the notification-area icon and LCD image preparation, and
`pycaw`/`comtypes` read the Windows master volume. Tkinter is included with
the standard Python Windows installer.

## Using Keyboard Studio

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

### Per-key colors (optional hybrid firmware)

Click **Per-key colors** in the main header to paint the 81 keys on the B75 PRO
MAX independently. This is a real keyboard feature, not the old preview-keycap
personalization: the illustration shows the color mix that would be sent to the
keyboard's 85 addressable LEDs (Enter and left Shift each use two LEDs).

![The Per-key colors editor showing the Aurora mix](docs/per-key-colors.png)

![Per-key Paint mode with three brush colors painted across the keyboard canvas](docs/per-key-paint.png)

![Saved per-key mix selected in the main Pattern Library](docs/pattern-library-saved-mix.png)

**Stock firmware does not expose per-key color memory.** On a stock keyboard
the window opens with a `STOCK FIRMWARE · READ ONLY` notice and cannot save
anything. It never pretends to paint keys that the firmware cannot address.
The latest optional hybrid firmware is
[`firmware/yunzii-b75-pro-max-hybrid-v1.0.1`](firmware/yunzii-b75-pro-max-hybrid-v1.0.1/README.md),
which adds automatic wired USB selection with the cable attached. The earlier
[v1.0.0 bundle](firmware/yunzii-b75-pro-max-hybrid-v1.0.0/README.md) remains
available if you need wireless output while charging. Both compile cleanly and
have unit/protocol coverage. Bring-up on one physical B75 PRO MAX confirmed the
USB connection, VIA `0x0009`, the hybrid capability probe, readback of the
85-LED buffer, and real per-key output. The v1.0.1 auto-USB behaviour was then
flashed and confirmed working with the switch left on 2.4G. Saving and
restoring across a power cycle have unit coverage but still need confirmation
on your board. Flashing is optional, third-party, and at your own risk; read
the [step-by-step v1.0.1 flashing guide and recovery notes](firmware/yunzii-b75-pro-max-hybrid-v1.0.1/README.md#flash-it-step-by-step)
first. If you install it, the window identifies it with a green
`HYBRID FIRMWARE · 85 LEDS` badge.

![Illustrated three-step v1.0.1 firmware guide: enter STM32 DFU, flash the .bin in QMK Toolbox, then plug in with the switch on 2.4G and verify the green hybrid badge](docs/firmware-guide-v1.0.1.png)

With a detected hybrid keyboard:

1. Click a key on the canvas to select it (Esc is selected initially). Use
   **Clear this key** to set just that key to off in your draft.
2. Pick one of the ten palette colors, or enter a hex color such as `#FF8A3D`
   and press **Enter**. The selected key's swatch and the canvas update in the
   preview immediately. A hex color includes its brightness; `#000000` is off.
3. Switch **Tool** to **Paint** to color directly on the keyboard canvas.
   Click a key for a single dab, or hold and drag across keys for a stroke.
   The hit area follows the visible keycap, not its invisible layout cell:
   the margin, gaps, and rounded-off corners do not paint another key. Quick
   drags are interpolated, so a stroke does not skip keys between two mouse
   samples.
   In Paint mode, a palette color or hex entry sets the **brush** without
   changing the draft. **Fill all keys** applies the current brush to all 81
   keys at once. Use Clear this key to turn the brush off and erase, or use
   **Select** mode to edit one selected key at a time.
4. Or apply one of the twelve **Quick palettes** — Aurora, Sunset, Lagoon,
   Rainbow, Ember, Sakura, Ocean, Neon, Candy, Forest, Twilight, or Frost — to
   replace the draft with a gradient across all keys. **Clear all** blacks out
   the draft. These actions do not save by themselves.
5. **Save to keyboard** sends the 85 LED colors in ten chunks, switches the
   keyboard to the custom Direct effect, reads the mix back, and commits it to
   the keyboard's per-key EEPROM. The footer confirms when it is in sync. Treat
   the first saved mix as a test: power-cycle once and confirm it comes back
   before relying on it.
   **Discard edits** returns to the last loaded or saved mix. **Done** just
   closes the window; edits you did not save are discarded.
6. The mix is stored on the keyboard, not on this PC. Use **Save** before
   unplugging if you want to keep a new draft. Opening the window again reads
   the saved colors back. Once a mix is stored on a hybrid keyboard, the main
   window's **Pattern Library** also shows a **20 · Saved per-key mix** entry
   with a six-dot color preview. Click it to switch the board back to the mix
   from its stored colors; it is a shortcut to the same saved direct effect,
   not a second copy. Selecting an ordinary pattern leaves the mix stored.
   The entry is hidden on stock firmware and while the saved colors cannot be
   read.

While the custom effect is active, the main window labels it
**PER-KEY · SAVED MIX** and its shared brightness, speed, palette, and hex
controls are inactive: each key's color and brightness live in the per-key
editor instead. Pick any of the 20 ordinary patterns to leave the custom look;
the saved mix stays available in the library so you can come back to it.
Editing is a draft until you save; **Done** asks before closing with unsaved
edits, and **Discard edits** returns to the last loaded or saved mix without
changing the keyboard. With hybrid v1.0.1, saving uses wired USB automatically
whenever the cable is attached, even with the switch left on 2.4G. With hybrid
v1.0.0, saving instead needs USB-C **and wired mode**; a cable attached while
the 2.4G receiver is active is not enough for that firmware. The dongle stays
read-only. See the [v1.0.1 firmware guide](firmware/yunzii-b75-pro-max-hybrid-v1.0.1/README.md).
The preview is an illustration: LED diffusion on the real board can make it
look different.

### Customize the keyboard LCD

Connect over USB-C and click **Customize LCD** in the main header (it is also
available in **Settings** and the tray menu). The preview at the top is a local
illustration; it does not send anything until you click **Send to LCD**.

The Home view is modeled on the B75 PRO MAX's built-in screen: a near-black
display beside the ivory rotary knob, with the date at top left, the clock in
the middle, a green battery glyph and cyan charging bolt at top right, and the
lock, **A**, **2.4G**, and **WIN** indicators along the bottom. Its date and
clock follow this PC's local date and time and refresh while the window is
open; the battery and status glyphs are a static illustration, not a live
readout of the keyboard. The picture and GIF views use the same hardware-style
frame while previewing the content you are about to send.

![The photo-inspired LCD Home preview with live date and clock](docs/lcd-home.png)

![The LCD customizer with a prepared picture](docs/lcd-customizer.png)

- **Choose picture…** opens a still image (PNG, JPEG, BMP, WebP, or TIFF).
  **Choose GIF…** opens an animated GIF. You can also try the built-in demo
  picture and demo animation; demo controls only affect the simulation.
- **Fit** keeps the whole image with black bars where needed. **Fill** covers
  the 160 × 96 screen and crops the edges. **Stretch** fills the screen without
  preserving the original aspect ratio. **Rotation** turns the picture by
  90°, 180°, or 270°. The preview updates as you choose these options.
- **GIF playback FPS** adjusts the speed from 1 to 60 frames per second.
  **GIF upload size** offers **Fast · 48 frames** (the default) and **Full ·
  160 frames**. Fewer frames mean a shorter upload because the keyboard needs
  settling time for every frame. Long GIFs are sampled evenly across the
  source; when the upload size changes, the app suggests a new FPS that keeps
  the animation's overall duration. You can still fine-tune the rate.
- **Send to LCD** is the real action. For a picture, the app first removes the
  picture currently shown by the LCD, uploads the new 160 × 96 RGB565 image,
  and selects the picture page. For a GIF, it uploads the animation and selects
  the GIF page. A large GIF can take a long time: the keyboard firmware needs
  its settling delays between packets and banks. **Cancel GIF transfer**
  (available while any LCD transfer is running) stops cooperatively after the
  current packet instead of leaving the transfer thread stuck. A cancelled GIF
  may be incomplete on the keyboard; send it again or use **Clear stored GIF**
  before choosing another one. Keep the USB-C cable connected during a
  transfer.
- **Home**, **Picture**, and **GIF** switch the LCD page without uploading
  anything. **Sync clock to this PC** sends the current local time and date from
  this computer to the LCD.
- Quick actions follow the selected screen. **Home** shows only **Sync clock to
  this PC**. **Picture** adds **Clear stored picture**, and **GIF** instead
  offers **Clear stored GIF** for the animation currently on the LCD. Either
  clear action asks for a second click and removes only its own kind of stored
  media.

The Fast GIF preset is the practical speed control. The app also removes a
blocking host-side drain wait from LCD packet handling without shortening any
of the keyboard's own required settling delays, since sending too quickly can
corrupt what appears on the LCD.

Picture and GIF uploads write to the keyboard's LCD storage (flash), so avoid
repeating them unnecessarily. The LCD controls are separate from the lighting
profile: they do not change your RGB effect, color, brightness, or the saved
lighting profile, and changing the lighting does not overwrite your LCD picture.
If you unplug or the LCD stops responding, reconnect USB-C and try again. Only
one LCD operation runs at a time.

### Customize the Fn shortcuts

Connect over USB-C and click **Fn shortcuts** in the main header (or choose it
from the tray menu). Keyboard Studio reads the two Fn layers from the keyboard's
VIA dynamic keymap: **Windows** (layer 1) and **macOS** (layer 3).

![The Fn shortcuts editor showing the Windows layer](docs/fn-shortcuts.png)

- Pick a layer, then select one of its assigned Fn keys on the left. The
  current action is highlighted; the printed shortcut chart from the manual is
  built into this list.
- Choose an action on the right to reassign that key. Lighting, LCD page and
  clock controls, Bluetooth host selection, 2.4 GHz, OS switching, media keys,
  Windows-key lock, and battery level are available in the picker. A deliberate
  omission is the keyboard's **Reset** action, so it cannot be assigned by a
  stray click.
- Each new assignment is written to the Fn layer, read back to verify it, and
  persists immediately in the keyboard's EEPROM. There is no separate save
  button. If a write or verification fails, Keyboard Studio rolls back the
  bindings it changed in that click and reports the problem.
- **Refresh** reads both layers again. **Restore stock** needs a second click
  to confirm, then puts both Fn layers back to the captured factory actions.
  This is the built-in table for the B75 PRO MAX, not a firmware download.

Only the existing Fn positions in layers 1 and 3 are written. Your normal
typing layers, the Fn key itself, lighting, and LCD contents are left alone.
Fn shortcuts also need a wired USB-C connection; the 2.4G receiver cannot
change them.

### Settings, the tray, startup, and volume

Open **Settings** from the main header or from the tray menu.

![Keyboard Studio settings](docs/settings.png)

- **Close to the tray** (on by default): clicking the window's close button
  keeps Keyboard Studio running in the notification area. Right-click its tray
  icon and choose **Quit Keyboard Studio** to exit. If the tray is unavailable,
  closing exits normally. If there are unsaved lighting changes when you quit,
  the app asks first. An LCD transfer in progress also prevents quitting.
- **Minimize to the tray** (off by default): minimizing the window hides its
  taskbar button and moves it to the tray instead.
- **Start with Windows** (off by default): adds or removes a per-user entry
  named `YunziiLightStudio` under
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. It needs no
  administrator rights and stores the command for this app's current
  executable, or for `pythonw` plus the entry script when running from source.
  If you move the portable executable after enabling it, switch this setting
  off and on again so the stored path is refreshed.
- **Start minimized** (on by default): when starting with Windows, launch
  with `--minimized` and go straight to the tray. You can also use
  `--minimized` manually.
- **Rotate the knob with Windows volume** (on by default): the preview knob
  follows the current Windows default audio output's master volume from 0 to
  100%, turning from the lower left to the lower right. The pointer is muted
  grey while Windows volume is muted, and rests at its upper-right position
  when the master volume is unavailable or the option is off. The caption
  below the sliders shows the reading. Keyboard Studio only reads the volume —
  it never changes or mutes Windows audio. Updates are polled about every
  350 ms; while the window is in the tray, polling and preview animation are
  paused.

#### Live status lights on the keyboard preview

The keyboard illustration now includes the real board's narrow indicator column
between Backspace and Delete, to the right of the main key area. The lights use
the same top-to-bottom order as the printed labels on the hardware: **CAPS**,
**WIN**, **2.4G**, and **BT**. A lit dot has a soft glow, an unlit dot is dark,
and a hollow ring means the state cannot be read by this app.

- **CAPS** follows the real Windows Caps Lock toggle and refreshes about every
  180 ms. Toggling Caps Lock on any keyboard updates the preview.
- **2.4G** lights while the B75 PRO MAX 2.4 GHz receiver is present in Windows'
  USB device list. This is device-presence telemetry, not proof of which radio
  is currently transmitting; the dongle can stay plugged in while USB-C is also
  connected. If HID enumeration is unavailable, the light stays hollow.
- **BT** lights if Windows exposes another YUNZII B75 HID interface that is not
  the wired endpoint or the 2.4G receiver. No such interface appears on every
  setup, so an unlit BT light does not prove that Bluetooth is off.
- **WIN** stays hollow on purpose. Fn+Win changes a keyboard-internal firmware
  flag; the stock wired VIA interface does not expose a read command for it, so
  the preview does not pretend that a Windows key state is the keyboard's Win
  Lock.

Reading these lights only queries Windows and USB device metadata; it never
writes keyboard settings. The indicator preview is informational and can differ
from the physical lights when a radio mode is not visible to Windows.

The tray menu contains **Open Keyboard Studio** (also the icon's default action),
**Customize LCD…**, **Fn shortcuts…**, **Settings…**, and **Quit Keyboard
Studio**. The app needs a working notification area to stay resident; if tray
startup fails it continues as a normal window and closing still exits cleanly.

### A few useful details

- The 20 pattern names are friendly names for the stock firmware's 20 VIA RGB
  Matrix modes. The app sends those modes' numeric IDs directly; it does not
  flash custom keyboard firmware.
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
- The keyboard illustration is an illustration, not a camera feed. It shows the
  selected effect and color approximately; individual LED diffusion and exact
  animation timing will differ on real hardware. It is no longer editable.
- The 2.4G battery reading is best-effort. Some systems/dongles do not answer
  the battery query; the app then shows `BATTERY —` and still works normally.
- Closing the app does not undo unsaved live lighting changes. If you made
  changes and want the old stored look back, reopen the app, connect, and choose
  Discard. The app warns before exiting with unsaved non-demo changes.
- Preferences live at `%APPDATA%\YunziiLightStudio\settings.json`. Removing
  that file restores defaults. Old preview-keycap preferences are ignored.

## Compatibility and what was tested

Target device: **YUNZII B75 PRO MAX**, wired USB
VID/PID `28E9:31C8`, raw HID usage page `0xFF60`, usage `0x61`, report ID 0.
On stock firmware the lighting uses VIA protocol `0x000C` and the standard VIA RGB Matrix
custom channel. The LCD uses the same wired raw-HID collection with its
separate 63-byte vendor command format. Fn shortcuts use VIA's dynamic-keymap
commands. None of these stock features needs the VIA or Yunzii web tools at
runtime. Per-key colors additionally use VialRGB's Direct effect and a small
readback/persistence extension in the optional hybrid image described above.

On the development machine:

- A **wired YUNZII B75 PRO MAX** was exercised over USB-C. Keyboard Studio read
  and changed all five lighting values, restored the starting look, and
  verified a save acknowledgement. V1.2's LCD **Home page selection** and
  **clock sync** (time and date) were sent to that connected keyboard and
  acknowledged by it. Picture and GIF uploads were not written to the physical
  keyboard during this verification, to avoid replacing its stored screen;
  they are covered by protocol tests, simulated-HID transport tests, and the
  demo UI workflow. The upstream `yunzii-b75-lcd` project documents still
  picture upload as confirmed on the B75 hardware. The keyboard's Windows and
  macOS Fn layers were read from real hardware and matched the factory tables
  in the app; shortcut writes were verified with simulated VIA devices rather
  than changing this keyboard's bindings.
- When only the **2.4G receiver** (`056D:C077`) is attached, Keyboard Studio
  enumerates it, shows its read-only battery status, and clearly directs you to
  USB-C and wired mode. Wireless lighting/LCD commands are not implemented in
  Keyboard Studio; Yunzii's original software uses a different control path
  and should not be judged by this app's limitation. The v1.8 **Wired mode
  needed** branch for a cable attached while hybrid v1.0.0 is in 2.4G mode is
  covered by simulated HID, service, and Tk UI tests; it has not been re-tested
  physically across every keyboard mode-switch method. Hybrid **v1.0.1** was
  then flashed to the physical keyboard: with the cable attached and the switch
  left on 2.4G, it was confirmed working without a manual mode change. v1.0.1
  gives cable presence priority over the wireless mode pins; wireless output is
  intentionally stopped while the cable is attached. That is a hardware
  confirmation from one board, not a guarantee for every unit.
- The **LCD customizer, settings persistence, tray/menu lifecycle, Windows
  startup registration, volume adapter, and packaged image preparation** are
  covered by the automated test suite. Windows startup is tested with a real
  per-user registry entry under a separate test value name; the settings,
  startup, and volume interactions have also been rendered in the GUI.
- Version 1.6's per-key color model, 85-LED mapping, draft/save/discard UI,
  VialRGB raw-HID framing, simulated-device transfers, readback verification,
  stock-firmware refusal path, and the main-window integration are covered by
  automated unit, protocol, service, and Tk UI tests. The optional hybrid
  firmware **compiles** and was checked statically, then flashed to a physical
  B75 PRO MAX. The app detected VIA `0x0009` and the hybrid's 85-LED readback
  through the packaged build. After the missing packaged HID backend was
  fixed in 1.6.1, per-key painting was reported working on that physical
  keyboard. Saving and restoring a mix after a power cycle have automated
  coverage but still need confirmation on hardware. Version 1.7 added paint/drag
  strokes, fill-all, and eight more presets with unit and Tk UI coverage; the
  new gestures were also smoke-tested in the packaged executable's demo mode.
  The stock firmware verification from earlier releases above remains the
  original hardware-tested path.
- Version 1.8 adds the saved per-key mix to the main Pattern Library only when
  a connected hybrid keyboard exposes its stored colors. Regression tests cover
  selecting and saving that entry, hiding it on stock firmware, exact rounded
  keycap hit-testing, gap rejection, fast-drag interpolation, and the wired-mode
  diagnostic. The packaged executable's demo mode was also exercised with real
  mouse press, drag, palette, fill, and save events. The hybrid image itself
  did not change in 1.8: **do not reflash a keyboard already running hybrid
  v1.0.0**. Hardware bring-up and persistence checks were performed there.
- The single-file v1.8.0 executable (`YunziiKeyboardStudio.exe`) is built with
  PyInstaller and smoke-tested. Version 1.6.1 fixed the v1.6.0 executable's
  missing Windows HID backend. The build now verifies that the real `hidapi`
  module imports before packaging. Version 1.5 renamed the window title and UI
  copy to **Yunzii Keyboard Studio** and added live status lights to the
  keyboard preview. Version 1.5.1 fixed the CAPS indicator staying lit by
  polling Windows' persistent Caps Lock toggle state. Existing settings and
  startup entries still use the `YunziiLightStudio` internal name so they carry
  over. Version 1.4.1 renamed the project repository and executable. Version
  1.4 added GIF cancellation, the real Clear stored GIF command, screen-specific
  quick actions, and the Fast/Full GIF upload sizes. Version 1.3 added the real
  Fn shortcut editor and preview page behavior from 1.2.1, along with the LCD
  customization from 1.2 and the tray, startup, and volume features added in
  1.1.

The supported design is the B75 PRO MAX on stock firmware, plus the supplied
optional unofficial hybrid per-key firmware. Other firmware variants, other
YUNZII models, vendor cloud features, and Bluetooth/2.4G lighting or LCD
transfers are out of scope. **The app itself never flashes keyboard firmware**;
the optional image must be applied separately with QMK Toolbox (see the
[firmware README](firmware/yunzii-b75-pro-max-hybrid-v1.0.0/README.md)).
If you use the hybrid image, back up your settings first: it is derived from
the community Vial fork, not a vendor release, and it reserves part of EEPROM
for the per-key colors. Master-volume feedback
covers the Windows default audio output; on systems without one (headless
sessions, no active output, or restricted COM access), the knob rests and the
preview reports volume as unavailable.

## Troubleshooting

| What you see | What to try |
| --- | --- |
| “Connect via USB-C to customize” while the dongle is attached | This is expected: the wireless receiver cannot change lighting or the LCD. Plug in a USB-C **data** cable and switch the keyboard to **USB/wired mode**, not 2.4G or Bluetooth. |
| **“WIRED MODE NEEDED”** while a cable is attached | The keyboard is still using its 2.4G connection with hybrid v1.0.0; the cable alone has not switched *that firmware* to USB. The original Yunzii software uses a different control path. Use the physical mode switch or documented Fn/mode shortcut to select USB/wired mode for our app. Keep the cable attached and press **Try again** if it does not connect automatically. |
| “Looking for a compatible wired keyboard…” with a cable attached | Try another USB port/cable, make sure the keyboard is in USB/wired mode, close other VIA/QMK or Yunzii web tools, and press **F5**. |
| “Found a lighting interface, but it did not answer” | Another program may hold the raw HID channel; close it, disconnect/reconnect, press **F5**. If the 2.4G receiver is also online, first switch the keyboard from 2.4G to wired mode as above. Alternatively the keyboard's firmware may not match this app's supported variants. |
| “HID support isn’t installed” | Use the latest packaged app (v1.6.1 or newer; v1.8.0 recommended). If running from source, use a clean virtual environment and run `python -m pip install -r requirements.txt`; don’t install the unrelated legacy `hid` package alongside `hidapi`. |
| Pattern changed but colors look the same | Select a color-aware mode such as **Solid color** or **Breathing**, raise **Brightness**, and try a saturated color. Some effects ignore hue. |
| Saved look did not survive a power cycle | Press **Save to keyboard** while connected and wait for the saved confirmation. Plain live changes are not persistent. |
| Send to LCD does nothing or reports a connection problem | Confirm the status pill says **Connected · wired USB**, keep the cable connected, close other keyboard tools, and try again. LCD transfers are unavailable on the 2.4G receiver. |
| My LCD picture lands on the Home screen instead of the Picture screen | Press **Home** to return, then **Send to LCD**; a successful send selects the Picture page. Use **Picture** later to show it again without re-uploading. |
| My LCD picture is cropped or stretched | Choose **Fit** to see the whole image with black bars, or change **Rotation**. **Fill** intentionally crops edges and **Stretch** intentionally changes proportions. |
| My GIF plays at the wrong speed or is missing frames | Adjust **GIF playback FPS**. GIFs are capped at 160 frames and long ones are sampled evenly; use a shorter GIF for every frame. |
| A GIF upload is taking a long time | Pick **Fast · 48 frames**, use a shorter GIF, or press **Cancel GIF transfer**. The keyboard's settling delays are required for a reliable upload, so a full 160-frame GIF is intentionally much slower. |
| I cancelled a GIF and it looks wrong | Cancellation stops between packets, so the animation stored on the keyboard may be incomplete. Send it again, or choose **Clear stored GIF** and upload another. |
| The LCD is stuck on “busy” or the app will not close | Wait for the transfer to finish. Do not unplug the keyboard mid-transfer. If it times out, reconnect USB-C and retry. |
| I clicked Clear stored picture or Clear stored GIF once and nothing was deleted | That is the confirmation step. Click it again to remove only the stored picture or stored GIF for the selected screen. |
| Fn shortcuts says it needs USB-C while the dongle is attached | Shortcut reads and writes use the keyboard's wired VIA interface. Plug in the USB-C data cable and choose Refresh. |
| A shortcut change was rejected or did not stick | Close other VIA/QMK tools, reconnect the USB-C cable, and refresh. Keyboard Studio reads the value back and restores what it changed if verification fails. Restore stock only resets the two Fn layers, not the rest of your keyboard. |
| Per-key colors shows `STOCK FIRMWARE · READ ONLY` | Stock firmware cannot store a color per LED. Use the stock patterns without flashing, or read the [hybrid firmware instructions](firmware/yunzii-b75-pro-max-hybrid-v1.0.0/README.md) first. The app never flashes it for you. |
| Per-key colors is read-only after flashing the hybrid image | Confirm the image actually flashed, reconnect USB-C, close other VIA/Vial tools, and press **F5**. The readback probe must return 85 colors and the green `HYBRID FIRMWARE · 85 LEDS` badge must appear. A community-modified firmware is unsupported hardware for this app; see its README for recovery. |
| A per-key save failed or the mix changed after a power cycle | The hybrid is unofficial and tested on one board, so back up anything critical. Keep USB-C attached in wired mode during Save, wait for the read-back and saved confirmation, reconnect, and reopen the window to read the stored colors. Do not rely on a mix for an important event without first confirming it survives a power cycle on your keyboard. |
| The saved mix is missing from the Pattern Library | It appears only while Keyboard Studio is connected over wired USB to the hybrid firmware and can read the 85 stored colors. A stock keyboard keeps the original 20-entry library. Reopen **Per-key colors** on the hybrid board to check that it loads and the green badge is visible. |
| I edited per-key colors and the main sliders are disabled | That is the active custom effect. Use the per-key window to edit its colors, or choose an ordinary pattern to restore the shared color/brightness/speed controls. |
| No tray icon after closing the window | Check the hidden-icons overflow in the notification area. If the tray could not start, the app closes normally instead of living hidden. Use **Open Keyboard Studio** from the tray menu, or launch with `--minimized` only once the tray is working. |
| The knob rests or says “WINDOWS VOLUME · unavailable” | Windows did not provide a default audio output reading. Check the output device/audio service. The app still controls the keyboard normally. |
| Start with Windows does not find the app after moving the executable | Re-enable **Start with Windows** from the executable’s new location so the Run entry points at it. |

## Development

```powershell
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -t . -v    # 187 tests
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
```

The build script runs all tests, then builds the one-file Windows executable
to `dist/YunziiKeyboardStudio.exe`. The desktop integrations are Windows features
(system tray, registry startup, Windows master volume); their non-Windows
fallbacks are non-fatal.

### Layout

| Path | Purpose |
| --- | --- |
| `yunzii_light/protocol.py` | HID transport, stock VIA RGB Matrix commands, VialRGB Direct framing/detection, raw report access, optional receiver battery query |
| `yunzii_light/perkey.py` | 85-LED physical mapping, validation, exact rounded-keycap hit testing, paint/fill helpers, and the 12 gradient presets |
| `yunzii_light/perkey_ui.py` | **Per-key colors** editor: Select/Paint tools, point-accurate drag painting, fill-all, hex/brush, 12 presets, read-back/save/discard states |
| `yunzii_light/lcd_protocol.py` | Validated 160 × 96 LCD packet builders for clock, page, picture, GIF, and delete |
| `yunzii_light/lcd_device.py` | Echo-checked LCD transport with bounded retries and settling delays |
| `yunzii_light/lcd_image.py` | Still/GIF loading, fit modes, rotation, sampling, and RGB565 conversion |
| `yunzii_light/lcd_ui.py` | **Customize LCD** window, local preview, file controls, and job status |
| `yunzii_light/shortcuts.py` | Captured Fn-layer tables, action catalog, validation, and rollback-safe keymap edits |
| `yunzii_light/shortcuts_ui.py` | **Fn shortcuts** window for Windows and macOS layers |
| `yunzii_light/service.py` | Background connection loop, hot-plug recovery, lighting batching, LCD/shortcut/per-key jobs, demo device |
| `yunzii_light/constants.py` | Pattern catalog, palette, VIA IDs and the `LightState` model |
| `yunzii_light/colorutil.py` | Hex parsing and the HSV/RGB conversions shared by UI and protocol |
| `yunzii_light/art.py` | Canvas drawing for the keyboard, volume knob, and illustrative animated previews |
| `yunzii_light/indicator_status.py` | Read-only Windows Caps Lock and USB-presence indicators for the preview |
| `yunzii_light/layout.py` | Physical B75 PRO MAX key layout |
| `yunzii_light/app.py` | Tkinter interface and interaction logic, tray/volume lifecycle, LCD and shortcut job dispatch |
| `yunzii_light/settings.py` | Per-user preferences, migration from v1, and atomic JSON store |
| `yunzii_light/settings_ui.py` | Settings window |
| `yunzii_light/startup.py` | HKCU Run registration and startup command builder |
| `yunzii_light/tray.py` | `pystray` wrapper; menu callbacks enqueue work for Tk |
| `yunzii_light/volume.py` | Read-only Windows default playback master volume adapter |
| `tests/` | Protocol, per-key/LCD, image, color, service, settings, desktop integration, and UI tests |
| `scripts/build.ps1`, `YunziiKeyboardStudio.spec` | Reproducible PyInstaller build |
| `firmware/yunzii-b75-pro-max-hybrid-v1.0.0/` | Optional, unofficial hybrid per-key firmware, tested on one physical board: image, HEX, patch, source snapshot, GPL licence, step-by-step flash/recovery guide, checksums |
| `THIRD_PARTY_NOTICES.md` | LCD protocol and firmware attribution/licence notices |

### Protocol summary

The wired endpoint is found by vendor raw HID usage page `0xFF60` / usage
`0x61`. Lighting commands are 64-byte reports shaped as
`[command, channel, value_id, data…]`. The channel is RGB Matrix `3`; value
IDs are brightness `1`, effect `2`, speed `3`, and HSV color `4`. The app reads
the state, sends `SET` (`0x07`) commands with no-EEPROM behavior, and uses
`SAVE` (`0x09`) only when you click **Save to keyboard**. With hidapi, the
64-byte report is written in a 65-byte buffer whose first byte is report ID
`0`; reads return the report bytes directly. The app creates a `hidapi` handle
with `device()` and opens the enumerated interface with `open_path(path)`.

The optional hybrid additionally uses VialRGB's separate raw-HID subcommands.
There is no channel byte: byte 1 is the subcommand. `GET` (`0x08`) with
subcommand `0x40` reads VialRGB info (version and maximum brightness); `0x43`
returns the LED count. `SET` (`0x07`) with `0x41` selects a mode using a
little-endian 16-bit mode ID followed by speed, hue, saturation and brightness;
Direct is mode `1`. `0x42` sends a Direct chunk as little-endian LED index,
count, then `(H, S, V)` triples, at most nine LEDs per report (ten chunks for
85 LEDs). Keyboard Studio's hybrid extension `GET 0x45` takes a little-endian
start index and returns count plus triples for read-back. The probe requires 85
VialRGB LEDs and the extension to answer before editing is enabled. The app
validates every chunk, reads the 85 colors back, and only then sends the
normal VIA `SAVE` flush. These frames and the optional firmware's EEPROM
layout are documented in [`firmware/yunzii-b75-pro-max-hybrid-v1.0.0/README.md`](firmware/yunzii-b75-pro-max-hybrid-v1.0.0/README.md).

The LCD channel uses validated frames sent through the same unnumbered raw-HID
endpoint. Its inner header is `A5 5A`, a command, a 16-bit payload length, and
a CRC16/MODBUS, followed by the payload. Only the three safe outer opcodes
announce (`0x40`), data (`0x41`), and finish (`0x42`) can be emitted. Picture
frames are 160 × 96 RGB565 (big-endian, 30,720 bytes). A clock sync sends the
local time and date. GIF upload is capped at 160 frames and 60 FPS. The app
checks echoes and retries busy/timeout responses a bounded number of times,
but never marks an upload complete until every step has been acknowledged.
The LCD command work is adapted from the MIT-licensed
[`yunzii-b75-lcd`](https://github.com/syauqi/yunzii-b75-lcd) and
[`yunzii-b75-tui`](https://github.com/hamen/yunzii-b75-tui) projects; see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). Clearing a stored GIF uses
that project's hardware-verified two-command sequence rather than the
picture-delete command. Cancellation is checked before each packet and during
every settling wait. The upload-size presets resample frames before transfer;
the app does not reduce the delays the keyboard requires between writes.

The shortcut editor uses VIA's dynamic-keymap protocol: layer count (`0x11`),
get keycode (`0x04`), and set keycode (`0x05`) on the wired endpoint. A set
request carries layer, row, column, and a big-endian 16-bit keycode; the app
checks its acknowledgement, reads it back, and restores earlier values if a
later verification fails. QMK's dynamic-keymap setter commits to EEPROM, so
shortcut edits persist without a separate save command. The app only reads and
writes the 33 Windows Fn positions and the 30 macOS Fn positions captured from
this keyboard.
