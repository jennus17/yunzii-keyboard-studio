# Hybrid per-key firmware for YUNZII B75 PRO MAX

**Unofficial firmware · version 1.0.1.** Adds a true per-key lighting effect and
lets Keyboard Studio control the keyboard when the USB-C cable is attached while
the physical switch is on **2.4G**. No manual switch change is needed.

Confirmed on hardware: with the switch on 2.4G and the cable attached, the
keyboard exposed its wired interface and Keyboard Studio connected. This is a
report from one board, not a guarantee for every production revision. Saving
and restoring a per-key mix across a power cycle still needs confirmation on
your board.

![Three-step guide: enter the STM32 DFU bootloader, load and flash the bundled .bin in QMK Toolbox, then check for the green HYBRID FIRMWARE badge in Keyboard Studio](../../docs/firmware-guide-v1.0.1.png)

## How it works

The board's existing `PLUG_IN` signal detects an attached USB-C cable.
`get_kb_mode()` checks that signal before the 2.4G/Bluetooth switch pins:

```c
if (get_plug_mode()) {
    new_mode = KB_MODE_USB;
} else if (!gpio_read_pin(BT_MODE)) {
    new_mode = KB_MODE_BLE;
} else if (!gpio_read_pin(PRF_MODE)) {
    new_mode = KB_MODE_24G;
} else {
    new_mode = KB_MODE_USB;
}
```

The regular matrix scan notices the mode change and stops wireless output.
When the cable is removed, it selects the mode on the physical switch again.

The firmware also implements an 85-LED per-key color layer over VialRGB Direct,
with a wired raw-HID readback and EEPROM persistence extension used by Keyboard
Studio's **Per-key colors** editor and **Saved per-key mix** Pattern Library
entry. The compiled image contains the extra `get_plug_mode()` call path.

### Important trade-off

**Attaching a cable always selects wired USB.** 2.4G and Bluetooth output stop
while the cable is connected, even if the physical switch says 2.4G/BT. Unplug
the cable to return to the switch-selected wireless mode. Charging on a cable
without interrupting wireless operation is not supported by this firmware.

This is how our QMK/VIA firmware makes cable-only control work. Yunzii's
original software uses a different control path; we have not reverse-engineered
or copied that protocol.

## What you need

- A **YUNZII B75 PRO MAX**, a USB-C **data** cable, and a USB port on the PC.
- [QMK Toolbox](https://qmk.fm/toolbox/) for this Windows walkthrough. The
  bundled Intel HEX is the same build for tools that require HEX.
- All files from this firmware folder, extracted from the same release. Do not
  mix an image with another bundle's checksum.
- Keyboard Studio **v1.8.0**. Close it before flashing.

Back up or note keymaps, macros, and lighting settings you care about first.
This uses the four-layer Windows/macOS keymap from the community fork rather
than Yunzii's stock firmware. EEPROM compatibility with stock firmware is not
guaranteed, and this package does **not** include a stock recovery image. Obtain
the correct official B75 PRO MAX firmware from Yunzii support before flashing.

## Files and checksums

| File | Purpose |
|---|---|
| `yunzii_b75_pro_max_hybrid.bin` | Flash this image with QMK Toolbox. |
| `yunzii_b75_pro_max_hybrid.hex` | Same build in Intel HEX form. |
| `hybrid-firmware.patch` | Combined patch against the QMK_VIAL YUNZII fork. |
| `source/` | Copies of the patched firmware files for review. |
| `LICENSE` | Upstream GPL-2.0 text. |
| `SHA256SUMS.txt` | Checksums for all files in this folder. |

In PowerShell, from this folder:

```powershell
Get-FileHash .\yunzii_b75_pro_max_hybrid.bin -Algorithm SHA256
```

The `.bin` must hash to:

```text
87117053C20399ABA9B8FF620C15C8C59CF8C3ACFE1611600D8A08E6300BE74B
```

The `.hex` must hash to:

```text
C08D22E6C41B9AC530F39879B726BE662FBD51325019412E9371D4BD002AFFFC
```

## Flash it, step by step

1. **Download or copy this whole folder.** Keep `yunzii_b75_pro_max_hybrid.bin`
   in it. Verify the SHA-256 above.
2. **Close conflicting tools.** Close Keyboard Studio, VIA, Vial, and other
   keyboard software. Open QMK Toolbox.
3. **Enter the bootloader.** Unplug the keyboard's USB-C cable. Hold **Esc**,
   plug the USB-C data cable back into the PC while holding it, and keep holding
   until QMK Toolbox reports the bootloader connection. Release Esc. The
   keyboard will not type normally in bootloader mode.
4. **Load the image.** In QMK Toolbox, click **Open** beside **Local file** and
   select `yunzii_b75_pro_max_hybrid.bin` from this folder. Check the filename.
   **Use the `.bin` for this walkthrough**, not the `.hex`. The **MCU (AVR
   only)** selector does not apply to this STM32 DFU board.
5. **Flash.** With an STM32 DFU device detected, click **Flash** and wait for
   QMK Toolbox to confirm completion. Do not unplug or type during the write.
6. **Plug in the cable and leave the switch alone.** Set the keyboard's
   physical switch to **2.4G** and attach the USB-C data cable to the PC.
   Do not move the switch to USB/wired; the firmware selects USB automatically
   while the cable is attached.
7. **Verify in Keyboard Studio.** Open Keyboard Studio v1.8.0. The top-right
   badge should read **CONNECTED · WIRED USB · VIA 0x0009**. Open **Per-key
   colors**; its green badge should read **HYBRID FIRMWARE · 85 LEDS**.
8. **Paint and save.** Select a key, choose a color, press **Save to keyboard**,
   and wait for confirmation. After closing the editor, **Saved per-key mix**
   (20) is in the main Pattern Library; it reads the mix stored on the board.
   To test persistence, unplug the keyboard, reconnect it, and open the app.

To return to wireless typing, unplug the USB-C cable. With no cable attached,
the firmware follows the physical switch for 2.4G or Bluetooth operation. If
something behaves unexpectedly, turn the keyboard off and on or reinsert its
battery, then repeat the bootloader steps to reflash if necessary.

## Recovery

- Keep a copy of Yunzii's official B75 PRO MAX firmware, or another known-good
  image you trust, before flashing. Save your keymaps and settings too.
- This package is unofficial and unsigned. We cannot guarantee recovery from
  every interrupted flash. Read this entire guide before starting.
- If QMK Toolbox does not detect the STM32 DFU bootloader, release Esc, check
  that you used a USB-C data cable connected directly to the PC, try another
  port, and repeat. Do not hold Fn or another key while entering the bootloader.
- To restore a saved image, enter the same bootloader with **Esc** held while
  plugging in the cable, load that `.bin` in QMK Toolbox, and flash it the same
  way. Use only an image intended for this keyboard and verify its checksum.
- If the keyboard is unresponsive, disconnect the cable and battery, reconnect
  the battery, and retry the bootloader steps before flashing again.

## Validation status

- Compiled: **yes** — `smart_kb16/mk25047:yunzii_hybrid`, 76,476-byte BIN.
- Static check: **yes** — extra `get_plug_mode()` call path in the linked ELF.
- Flashed and observed working on hardware: **yes** — user report after flashing
  this build; cable attached, physical switch left on 2.4G, Keyboard Studio
  connected.
- Firmware is unsigned and unofficial. Use it at your own risk.
