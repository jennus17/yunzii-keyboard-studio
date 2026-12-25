/* SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#define VIAL_KEYBOARD_UID {0xAD, 0x88, 0x8D, 0xCB, 0x3D, 0x10, 0x42, 0xE1}
#define VIAL_UNLOCK_COMBO_ROWS {0, 5}
#define VIAL_UNLOCK_COMBO_COLS {0, 14}

/*
 * Reserve the top 320 bytes of the 4096-byte logical EEPROM for VialRGB's
 * 85 direct-mode HSV pixels (5-byte header + 85 * 3). Keep dynamic keymaps and
 * macros below it. VIALRGB_DIRECT_EEPROM_ADDR is consumed by quantum/vialrgb.c.
 */
#define VIALRGB_DIRECT_EEPROM_RESERVE 320
#define DYNAMIC_KEYMAP_EEPROM_MAX_ADDR (WEAR_LEVELING_LOGICAL_SIZE - VIALRGB_DIRECT_EEPROM_RESERVE - 1)
#define VIALRGB_DIRECT_EEPROM_ADDR (DYNAMIC_KEYMAP_EEPROM_MAX_ADDR + 1)
