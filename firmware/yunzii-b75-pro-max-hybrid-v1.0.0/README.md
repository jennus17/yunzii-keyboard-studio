# Yunzii B75 Pro Max — hybrid per-key firmware

**Unofficial firmware for the YUNZII B75 PRO MAX.** It adds a true per-key
lighting effect that stock firmware does not expose. This build was flashed to
a physical B75 PRO MAX; the app identified the hybrid and per-key painting was
confirmed working on that board. Saving and restoring across a power cycle are
implemented and covered by tests, but still need confirmation on your board.
That is initial validation on one board, not a guarantee for every production
revision. Keep Yunzii's official firmware and recovery instructions handy
before you flash.

![Three-step guide: enter the STM32 DFU bootloader, load and flash the bundled .bin in QMK Toolbox, then check for the green HYBRID FIRMWARE badge in Keyboard Studio](../../docs/firmware-guide.png)

**Already running hybrid v1.0.0?** You do not need to reflash for Keyboard Studio
v1.8. The saved per-key mix now appears as entry 20 in the main Pattern Library.
The firmware image is unchanged from v1.0.0.

## What you need

- A **YUNZII B75 PRO MAX**, a USB-C **data** cable, and a USB port on the PC.
  A charge-only cable will not work.
- [QMK Toolbox](https://qmk.fm/toolbox/) on Windows for this walkthrough. The
  firmware directory also contains the same build as an Intel HEX file, but
  this guide uses the `.bin` for STM32 DFU.
- All files from this firmware direction, extracted from the same release. Do
  not mix an image from one release with a guide or checksum from another.
- Keyboard Studio **v1.8.0 or newer** for the Pattern Library entry and the
  improved per-key painting. To flash and verify, the app should be closed.

Back up or note any keymap, macro, and lighting settings you care about first.
This uses the four-layer Windows/macOS keymap from the community fork rather
than Yunzii's stock firmware. EEPROM compatibility with stock firmware is not
guaranteed, and this package does **not** include a stock recovery image. Obtain
the correct official B75 PRO MAX firmware from Yunzii support before flashing.

## Flash it, step by step

1. **Download and extract the firmware folder.** Keep
   `yunzii_b75_pro_max_hybrid.bin` inside it. If you want to check the download,
   open PowerShell in the extracted `yunzii-b75-pro-max-hybrid-v1.0.0` folder
   and compare this command's output with `SHA256SUMS.txt`:
   ```powershell
   Get-FileHash .\yunzii_b75_pro_max_hybrid.bin -Algorithm SHA256
   ```
   The image must hash to:
   `7C22329EE1042CFDF859599B6FE030A0E8BE01F42D40042F9D5FF0D645703BD3`.
2. **Close conflicting tools.** Close Keyboard Studio, VIA, Vial, and any other
   lighting software. Leave QMK Toolbox open.
3. **Enter the bootloader.** Unplug the keyboard's USB-C cable. Hold the
   **Esc** key, plug the USB-C data cable back in while holding it, and keep
   holding until QMK Toolbox reports the bootloader connection. Then release
   Esc. The keyboard will not type normally while it is in bootloader mode.
   This build's keyboard definition is configured for an **STM32 DFU**
   bootloader. If no device appears, release Esc, check that you used the USB-C
   data cable directly on the PC, try another USB port, and repeat. Do not hold
   Fn or another key while trying to enter the bootloader.
4. **Load the image.** In QMK Toolbox, click **Open** beside **Local file** and
   select `yunzii_b75_pro_max_hybrid.bin` from the extracted folder. Check that
   the displayed filename is the expected image. **Use the `.bin` in this
   guide**, not the `.hex` and not a file from another keyboard. The
   **MCU (AVR only)** selector applies to AVR boards and is not needed for this
   STM32 DFU board.
5. **Flash.** With an STM32 DFU device detected, click **Flash** and wait until
   QMK Toolbox confirms completion. Keep the cable connected and do not type on
   the keyboard during the write. Close QMK Toolbox only after it finishes.
   Interrupting a flash can leave the keyboard needing bootloader recovery.
6. **Reconnect in wired mode.** Unplug and reconnect the USB-C cable. Set the
   keyboard's physical switch or mode shortcut to **USB / wired mode**, not
   2.4G or Bluetooth. This v1.0.0 firmware chooses its mode from that switch,
   so with the switch still on 2.4G it does not answer VIA lighting requests
   on the cable; Keyboard Studio will show its **Wired mode needed** message.
   That is a limitation of this QMK firmware, not proof of how Yunzii's
   original software works: the original software uses a different control
   path and can behave differently in this state. If you want the cable to
   select wired USB automatically while the switch stays on 2.4G, use the
   [newer, hardware-confirmed v1.0.1 firmware](../yunzii-b75-pro-max-hybrid-v1.0.1/README.md).
7. **Verify in Keyboard Studio.** Open Keyboard Studio v1.8 or newer and wait
   for the wired connection. Open **Per-key colors**. The upper-right badge must
   read **HYBRID FIRMWARE · 85 LEDS** in green. A stock/read-only badge means
   the new firmware is not answering, so stop and see the troubleshooting note
   below.
8. **Test a save.** Select a key, choose a different color, and press **Save to
   keyboard**. Wait for the saved confirmation. To check persistence, power the
   keyboard off/unplug it, reconnect in wired mode, reopen Keyboard Studio, and
   look for **Saved per-key mix** in the main Pattern Library. Select it, or
   reopen Per-key colors, to confirm the colors came back. The mix is stored in
   the keyboard's EEPROM, not in a PC preferences file. Please report whether
   this works on your board so the hardware validation can be expanded.

## Troubleshooting the flash

- **QMK Toolbox never shows an STM32 DFU device.** Unplug, release Esc, wait a
  moment, then plug in again while holding Esc. Try a different USB-C data
  cable and a rear/direct PC USB port. A hub or charging-only cable is a common
  cause. Close VIA/Vial and other HID tools.
- **Flash button stays disabled.** Load the `.bin` using **Open**, and confirm
  QMK Toolbox has detected the DFU device. Do not choose ATmega32U4 manually;
  the **MCU (AVR only)** box is not for this board.
- **Keyboard Studio says the lighting interface did not answer.** Make sure
  the keyboard is switched to USB/wired mode, not 2.4G. Close VIA, Vial, and
  other keyboard tools, replug the cable, and press **Try again**. Use the
  latest Keyboard Studio release: very old builds predate the bundled Windows
  HID backend fix in v1.6.1.
- **Keyboard Studio still shows STOCK FIRMWARE · READ ONLY.** Recheck that the
  flash actually completed, that you selected the `.bin` from this folder, and
  that the keyboard is in wired mode. Do not assume the image is installed if
  the green hybrid badge is absent.
- **The saved colors do not reappear after a power cycle.** This hybrid uses a
  custom color-readback command and reserved EEPROM region. Save again while
  wired; if colors still disappear, report your board revision and reproduction
  steps in the project's GitHub issues. Do not rely on it for a time-critical
  setup without a test on your own board.

## Recovery / returning to stock

This repository does not distribute stock firmware; get the official B75 PRO
MAX image from Yunzii's support or product page for your hardware revision and
follow their instructions. Put the keyboard into STM32 DFU mode with the Esc +
reconnect procedure above, then flash the official image with the tool Yunzii
specifies. If the board is not detected after an interrupted flash, try the
same bootloader entry again on another USB port. Incorrect-board firmware or an
interrupted write can make the keyboard unusable until recovered; if that
happens, contact Yunzii support before trying a different model's image.

## Current v1.0.0 build

| File | Purpose |
| --- | --- |
| `yunzii_b75_pro_max_hybrid.bin` | 76,472-byte firmware image — use this with QMK Toolbox |
| `yunzii_b75_pro_max_hybrid.hex` | The same build in Intel HEX form |
| `hybrid-firmware.patch` | Full source change against the base commit below |
| `source/` | Changed source files plus the new `yunzii_hybrid` keymap |
| `LICENSE` | Upstream GPL version 2 licence text |
| `SHA256SUMS.txt` | SHA-256 checksums for images, patch, source files, and docs |

- Target: `smart_kb16/mk25047:yunzii_hybrid`
- Base: [lerch-florian/QMK_VIAL_YUNZII_B75_PRO_MAX](https://github.com/lerch-florian/QMK_VIAL_YUNZII_B75_PRO_MAX), commit `6ae72d3c42bd0128d529a68ad19d9c3f5fc1f9fb`
- Toolchain: xPack Arm Embedded GCC 15.2.1, w64devkit `make`, and QMK's Python 3.14 build environment
- Options: `LTO_ENABLE = yes`, `VIA_ENABLE = yes`, `VIAL_ENABLE = yes`, `VIALRGB_ENABLE = yes`, encoder map enabled
- Image SHA-256: `7C22329EE1042CFDF859599B6FE030A0E8BE01F42D40042F9D5FF0D645703BD3`
- Both the unmodified `vial` keymap and the new `yunzii_hybrid` target compile with the source changes applied. This establishes build compatibility; it is not a test of every feature on every board revision.

## What changed from stock

- Adds VialRGB's **direct** RGB Matrix effect, accepting an individual HSV
  color per physical LED. The 81 keys map to 81 of the 85 LEDs. Enter and left
  Shift have a second LED each, and the Caps/WIN/2.4G/BT indicators occupy the
  other two; Per-key colors edits the 81 key LEDs.
- Fixes this fork's VIA RGB Matrix channel (`3`) so the app's stock controls
  keep using normal VIA commands alongside VialRGB's separate command space.
  The fix removes an incorrect RGBLIGHT-ID switch and uses raw speed values.
- Adds a Keyboard Studio extension: command `0x08`, argument `0x45` reads back
  the 85 direct-mode HSV colors in chunks. Keyboard Studio uses it to verify a
  save and repaint the editor after reopening.
- Persists the 85 direct-mode colors, which stock VialRGB did not store. The
  hybrid reserves the top **320 logical EEPROM bytes** (3776–4095 of the
  4096-byte wear-leveled region): a versioned 5-byte header followed by 255
  color bytes. The keymap limits dynamic keymaps and macros to end at byte
  3775. Save invalidates the header, writes all colors, then commits the
  magic/version. Boot validates the header before restoring the RAM colors.
- Keeps the four-layer Windows/macOS keymap from this fork's `vial` keymap.

## Reading or rebuilding the implementation

`hybrid-firmware.patch` is the authoritative change list. The main parts are:

- `quantum/via.c`: enables the RGB Matrix handler alongside RGBlite, routes
  channel 3 to it with the correct payload pointer, and implements the standard
  VIA RGB Matrix value IDs with raw speed.
- `quantum/vialrgb.c`, `quantum/vialrgb.h`: direct-color load/save, `0x45`
  readback, and the upstream LED-index endianness fix.
- `keyboards/smart_kb16/mk25047/keymaps/yunzii_hybrid/`: keymap, config,
  rules, and Vial definition derived from the fork's `vial` keymap.
- `keyboards/smart_kb16/mk25047/mk25047.c`: calls `vialrgb_init()` after QMK
  has initialized EEPROM.

To rebuild from source in a normal QMK MSYS setup:

```sh
git clone https://github.com/lerch-florian/QMK_VIAL_YUNZII_B75_PRO_MAX.git
cd QMK_VIAL_YUNZII_B75_PRO_MAX
git checkout 6ae72d3c42bd0128d529a68ad19d9c3f5fc1f9fb
git apply --check /path/to/hybrid-firmware.patch
git apply /path/to/hybrid-firmware.patch
make smart_kb16/mk25047:yunzii_hybrid
```

QMK and VialRGB are distributed under GPL-2.0-or-later; individual copied
files carry their own SPDX headers. The upstream GPL text is included as
`LICENSE`. This is a community build from the public fork above, not an official
Yunzii release. See [third-party notices](../../THIRD_PARTY_NOTICES.md) for
attribution.
