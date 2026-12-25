# Auto-USB hybrid firmware — **test candidate** (v1.0.1-test)

**Unofficial, experimental firmware for the YUNZII B75 PRO MAX. This exact
image has been compiled and statically inspected, but has not been flashed or
tested on a keyboard yet.**

It starts from the hybrid firmware in
`firmware/yunzii-b75-pro-max-hybrid-v1.0.0/` and makes one behaviour change:
if a USB-C cable is attached, the keyboard prefers wired USB mode even when the
physical switch is still on 2.4G or Bluetooth. That should let Keyboard Studio
control the keyboard without manually moving the switch.

## Trade-off

While the cable is attached, this candidate treats the keyboard as wired:

- 2.4G and Bluetooth output stop while the cable is attached.
- Unplug the cable to return to the mode selected by the physical switch.
- Charging without stopping wireless output is therefore not possible with
  this candidate. If you rely on that, do not flash this test image.

The wording "Wired mode needed" in the v1.8.0 app guide describes what the
**QMK/VIA hybrid firmware** exposes. The original Yunzii software uses a
different transport, so its behaviour in 2.4G mode does not establish that QMK
can use the same connection. This candidate solves that by selecting QMK's USB
interface whenever the cable is present; it does not make VIA wireless.

## Files

| File | Purpose |
|---|---|
| `yunzii_b75_pro_max_hybrid_auto_usb_test.bin` | Flash this image with QMK Toolbox. |
| `yunzii_b75_pro_max_hybrid_auto_usb_test.hex` | Same build in Intel HEX form. |
| `hybrid-firmware.patch` | Combined patch against the QMK_VIAL YUNZII fork. |
| `source/` | Copies of the patched firmware files for review. |
| `LICENSE` | Upstream GPL-2.0 text. |
| `SHA256SUMS.txt` | Checksums for this candidate's files. |

Expected SHA-256 for the `.bin`:

```
87117053C20399ABA9B8FF620C15C8C59CF8C3ACFE1611600D8A08E6300BE74B
```

Expected SHA-256 for the `.hex`:

```
C08D22E6C41B9AC530F39879B726BE662FBD51325019412E9371D4BD002AFFFC
```

In PowerShell, from this folder:

```powershell
Get-FileHash .\yunzii_b75_pro_max_hybrid_auto_usb_test.bin -Algorithm SHA256
```

## What changed from v1.0.0

Only `keyboards/smart_kb16/mk25047/mk25047.c` changed after the v1.0.0 build.
`get_kb_mode()` now checks `get_plug_mode()` first:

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

`get_plug_mode()` reads the board's existing `PLUG_IN` signal (high when USB is
plugged). The regular matrix scan calls `communicate_mode_toggle()`, which sees
the changed mode and runs `WIRELESS_STOP()` for wired USB. Unplugging lets the
same scan select BLE/2.4G from the physical switch again.

The compiled ELF has the extra `get_plug_mode()` call path compared with the
v1.0.0 image. This verifies the build includes the change; it is not a hardware
test. The keymap, per-key VialRGB protocol, EEPROM layout and the tested v1.0.0
image in the neighbouring folder are unchanged.

## Try it

Keep the tested v1.0.0 firmware folder and its `.bin` so you can roll back.

1. Close Keyboard Studio, VIA/Vial and other keyboard software. Open QMK
   Toolbox.
2. Unplug the USB-C cable. Hold **Esc**, plug the cable into the PC while
   holding Esc, and keep holding until QMK Toolbox detects the STM32 DFU
   bootloader. Release Esc. The keyboard will not type normally in this mode.
3. Open `yunzii_b75_pro_max_hybrid_auto_usb_test.bin` in QMK Toolbox. Check the
   filename and confirm the SHA-256 above. Click **Flash** and wait for it to
   finish without using the keyboard.
4. Leave the keyboard's physical switch on **2.4G**. Plug the cable in if it is
   not already in. Do not move the switch. Open Keyboard Studio v1.8.
5. The top-right badge should become **CONNECTED · WIRED USB · VIA 0x0009**.
   Open **Per-key colors**, confirm the green **HYBRID FIRMWARE · 85 LEDS**
   badge, paint a key and use **Save to keyboard**.
6. Unplug the cable. After a few seconds the keyboard should be back on its
   2.4G receiver and typing normally. If not, switch it off and on or reinsert
   its battery. Report the result before relying on this image.

If anything behaves unexpectedly, redo the bootloader steps from off and flash
the tested v1.0.0 `yunzii_b75_pro_max_hybrid.bin` from the parent folder, or
Yunzii's official firmware if you have it.

## Status

- Compiled: **yes**, `smart_kb16/mk25047:yunzii_hybrid`, 76,476 bytes.
- Static check: **yes**, extra `get_plug_mode()` call path in the linked ELF.
- Flashed: **no**.
- Tested in cable + 2.4G switch position: **not yet**.
- Released: **no** — local test candidate only.

If this works on hardware it can be packaged as the next tested firmware
release. Until then the safe, tested firmware is v1.0.0.
