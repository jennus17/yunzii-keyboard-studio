# Yunzii B75 Pro Max — hybrid per-key firmware

This is an **unofficial, experimental firmware build** for the YUNZII B75 Pro
Max, made for Keyboard Studio 1.6's **Per-key colors** window. It was compiled
successfully, but **it has not been flashed to, or tested on, a physical
keyboard**. Treat it as a candidate, not a confirmed working release.

The stock Yunzii firmware has one shared color for its lighting effects: the
per-key paint page in Keyboard Studio 1.6 therefore shows a read-only notice
until this firmware is installed. Flashing is optional and completely separate
from using the rest of Keyboard Studio.

## What the hybrid changes

- Adds VialRGB's **direct** RGB Matrix effect, which accepts an individual HSV
  color for each of the 85 physical LEDs. The 81 keys map to their LEDs using
  the layout in `yunzii_light/layout.py`; Enter and left Shift each own a
  second LED, and the Caps/WIN/2.4G/BT indicators are the two remaining LEDs.
- Fixes this fork's VIA RGB Matrix channel (`3`) so the app's existing stock
  controls still speak the normal VIA command format alongside VialRGB's
  separate command namespace. The fix also removes an incorrect RGBLIGHT-ID
  switch and sends raw speed values.
- Adds a small Keyboard Studio extension to VialRGB: command `0x08`, argument
  `0x45` reads back the 85 saved direct-mode HSV colors in chunks. The page
  uses that readback to verify a save and to repaint the editor after reopening.
- Persists the 85 direct-mode colors. Stock VialRGB only saved its normal RGB
  settings, so direct colors vanished at power-off. The hybrid reserves the
  top **320 logical EEPROM bytes** (3776–4095 of the 4096-byte wear-leveled
  region): a versioned 5-byte header followed by 255 color bytes. The keymap
  limits dynamic keymaps and macros to end at byte 3775. A save first
  invalidates the header, writes all colors, then commits the magic/version.
  At boot the header is validated before restoring the RAM color array.
- Keeps the four-layer Windows/macOS keymap from this fork's `vial` keymap.
  This is **not** the vendor's stock firmware; existing settings should be
  backed up before flashing, and EEPROM compatibility with vendor firmware is
  not guaranteed.

## Files

| File | Purpose |
| --- | --- |
| `yunzii_b75_pro_max_hybrid.bin` | 76,472-byte firmware image for QMK Toolbox |
| `yunzii_b75_pro_max_hybrid.hex` | The same build in Intel HEX form |
| `hybrid-firmware.patch` | Full source change against upstream commit below |
| `source/` | Complete changed files plus the new `yunzii_hybrid` keymap |
| `LICENSE` | Upstream GPL version 2 licence text |
| `SHA256SUMS.txt` | SHA-256 checksums for the images, patch, source files, and this README |

Build identity:

- Target: `smart_kb16/mk25047:yunzii_hybrid`
- Base: [lerch-florian/QMK_VIAL_YUNZII_B75_PRO_MAX][base], commit
  `6ae72d3c42bd0128d529a68ad19d9c3f5fc1f9fb`
- Toolchain: xPack Arm Embedded GCC 15.2.1; w64devkit `make`; QMK's bundled
  Python 3.14 environment
- `LTO_ENABLE = yes`, `VIA_ENABLE = yes`, `VIAL_ENABLE = yes`,
  `VIALRGB_ENABLE = yes`, encoder map enabled
- Output `.bin`: 76,472 bytes,
  SHA-256 `7C22329EE1042CFDF859599B6FE030A0E8BE01F42D40042F9D5FF0D645703BD3`
- The fork's unmodified `vial` keymap and the `yunzii_hybrid` target both
  compile with the applied changes. That establishes build compatibility, not
  on-device behavior.

## Install (do this only if you accept the risk)

1. Back up anything you need from your current keyboard configuration, and
   look up Yunzii's official B75 Pro Max firmware/recovery image first. This
   package does not include a stock firmware backup.
2. Close Keyboard Studio, VIA and Vial. Keep the USB-C **data** cable handy.
3. The keyboard's bootloader instruction in its definition is: unplug it, hold
   **Esc**, then plug USB in while still holding Esc. QMK Toolbox should detect
   an STM32 DFU device. Do not type or send keyboard commands while flashing.
4. In QMK Toolbox, select `yunzii_b75_pro_max_hybrid.bin` and flash it. Verify
   the displayed file and target before confirming. Disconnect/reconnect when
   it finishes.
5. Open Keyboard Studio with the keyboard wired over USB-C. Open
   **Per-key colors**. A green `HYBRID FIRMWARE · 85 LEDS` badge means the
   readback probe succeeded. Paint a key, press **Save to keyboard**, and the
   footer should confirm the saved mix. If you only see
   `STOCK FIRMWARE · READ ONLY`, stop and do not assume the firmware applied.
6. Test a power cycle before relying on persistence. The readback command and
   EEPROM layout are custom to this firmware and have only been exercised
   against the in-memory model and compile-time checks.

The usual flashing/firmware risks apply: a wrong board revision, interrupted
transfer, or incompatible DFU/bootloader settings can leave the keyboard
unusable until it is recovered in DFU mode. If you are not comfortable with
that, keep stock firmware: the app still provides its full stock lighting,
LCD, shortcut, tray, and volume features without this flash.

## Reading the implementation

`hybrid-firmware.patch` is the authoritative change list. The main parts are:

- `quantum/via.c`: enables the RGB Matrix handler alongside RGBlite, routes
  only channel 3 to it with the correct payload pointer, and implements the
  standard VIA RGB Matrix value IDs with raw speed.
- `quantum/vialrgb.c`, `quantum/vialrgb.h`: direct-color load/save, `0x45`
  readback, and the upstream LED-index endianness fix.
- `keyboards/smart_kb16/mk25047/keymaps/yunzii_hybrid/`: new keymap, config,
  rules, and Vial definition derived from this fork's `vial` keymap.
- `keyboards/smart_kb16/mk25047/mk25047.c`: calls `vialrgb_init()` after QMK
  has initialized EEPROM.

To rebuild from source using a normal QMK MSYS setup:

```sh
git clone https://github.com/lerch-florian/QMK_VIAL_YUNZII_B75_PRO_MAX.git
cd QMK_VIAL_YUNZII_B75_PRO_MAX
git checkout 6ae72d3c42bd0128d529a68ad19d9c3f5fc1f9fb
git apply --check /path/to/hybrid-firmware.patch
git apply /path/to/hybrid-firmware.patch
make smart_kb16/mk25047:yunzii_hybrid
```

The fork is QMK-derived; QMK and VialRGB are distributed under
`GPL-2.0-or-later` (individual copied files carry their own SPDX headers).
The upstream GPL text is included as `LICENSE`. The firmware is built from the
public third-party fork above; it is not an official Yunzii release.

[base]: https://github.com/lerch-florian/QMK_VIAL_YUNZII_B75_PRO_MAX
