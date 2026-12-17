# Quansheng UV-K5 F4HWN v4.x Protocol

Last updated: 2026-12-17

## Scope

This note covers the Quansheng UV-K5 (V1/V2, 8 KB EEPROM) running the
open-source F4HWN firmware v4.0-v4.3, and the v4.3.0-v4.3.2 port of the same
code for the UV-K1 / UV-K5 V3. F4HWN v5.0 and later (UV-K1 / UV-K5 V3 only)
use a different 1,024-channel map; see `QUANSHENG_UVK1_F4HWN_PROTOCOL.md`.

Driver: `drivers/newchirp_uvk5_f4hwn4.py`, class `QuanshengUVK5F4HWN4`,
CHIRP ID `Quansheng_UV-K5_F4HWN_4.x`, model "UV-K5 (F4HWN 4.x)".

## Evidence

| Item | Evidence |
| --- | --- |
| Firmware source (UV-K5) | `armel/uv-k5-firmware-custom` tag `v4.3`, codeload tarball SHA-256 `a88a7b98ac41b0551cd21e5c37ab8e283207d98bea7e93273f00f1888b331bec` |
| Firmware source (UV-K1 / K5 V3 port) | `armel/uv-k1-k5v3-firmware-custom` tag `v4.3.2`, codeload tarball SHA-256 `484560841439e7e11e950a8fbf6a92df05e0de76dd0293f8bf86f4006daf36e7` |
| F4HWN CHIRP module 4.3 (UV-K5) | release asset `uvk5_egzumer_f4hwn_ver_4_3_0.py`, SHA-256 `fb123e10f99efe89fecbc16ce732a4355b3a9528b511bbb9c4566137b90b534d` |
| F4HWN CHIRP module 4.2 | `uvk5_egzumer_f4hwn_ver_4_2_0.py`, SHA-256 `e2606f0c5018e01b761492358005cae95fdcc62d250502fba8908c73ce22ae7b` |
| F4HWN CHIRP module 4.1 | `uvk5_egzumer_f4hwn_ver_4_1_0.py`, SHA-256 `499769a15d00d3d5f0fb7fb5bbee2edbe417b177003680e41c3a17b8e8c974fb` |
| F4HWN CHIRP module 4.0 | `f4hwn.chirp.driver.v4.0.py`, SHA-256 `16e603ab78ca74b443b84ac620d04aa00035501ef95da29e1f63150523d6a609` |
| F4HWN CHIRP module 4.3 (K1 port) | `f4hwn.chirp.v4.3.py` (release v4.3.2), SHA-256 `024ff9d263d7aeb8be03414754c99dd696ee20cf322e6e20c6a72f0287cf42a1` |
| Owner hellos | `F4HWN v4.3` in mailbox UIDs 1145, 1333 and 1420 |
| Owner images (read-only stock profile, not committed) | UID 1145 SHA-256 `31e979b7a4a4fe275b4d34a7bb2675e59e19c0dd96d579f02b4b2bbe1560ba60`; UID 1420 SHA-256 `b0077ac82f14f48f58b14d88fcf9fa978501929bad6705aed0d66849ac51d919` |
| Evidence level | E1 static source tracing (firmware and module), E2 synthetic serial replay tests, offline decode of two owner reads. No physical write yet. |

All four 4.x modules share one `MEM_FORMAT`; 4.1 renamed build-option bit
`ENABLE_BLMIN_TMP_OFF` to `ENABLE_FEAT_F4HWN_GAME` and 4.3 added two UV-K1
battery types. The K1 port's module differs from the UV-K5 one only in a
battery label. The v3.9 module's `MEM_FORMAT` is also identical, but v3.x is
not accepted until an owner asks for it.

## Identity

`Makefile` sets `AUTHOR_STRING_2 = F4HWN`, `VERSION_STRING_2 = v4.3`;
`version.c` builds `Version[] = "F4HWN v4.3"`, which `app/uart.c`
`SendVersion` copies into the 0x0515 reply to the 0x0514 hello. The K1 port
sets `VERSION_STRING_2` per release (`v4.3.2`). The profile accepts a
firmware string starting `F4HWN v4.` (case-insensitive). CHIRP's egzumer
profile accepts only `EGZUMER `, which is why it refused these radios.

## Transport

Stock UV-K5 framing (`AB CD len 00`, XOR-obfuscated body, CRC-16/XMODEM on
commands, `DC BA` footer), 38400 8N1.

| Operation | Request | Reply |
| --- | --- | --- |
| Hello | `14 05 04 00 6a 39 57 64` | `15 05 ...`, version string from byte 4 |
| Read | `1b 05 08 00 addr16 len 00 6a 39 57 64` | `1c 05 ...`, `addr16 len 00` then `len` bytes |
| Write | `1d 05 len+8 00 addr16 len 01 6a 39 57 64` + data | `1e 05 .. .. addr16` |
| Reset | `dd 05 00 00` | none |

The firmware writes in 8-byte units (`EEPROM_WriteBuffer`), skips the
password at `0x0E98-0x0E9F` while the lock screen is shown, and reloads
EEPROM settings after a write to `0x0F30-0x0F3F`. The K1 port maps the
same 16-bit address space onto SPI flash sectors (`eeprom_compat.c`);
holes read as `0xFF` and ignore writes.

NewChirp reads `0x0000-0x1FFF` in 0x80-byte blocks, checks the reply ID,
length and echoed address of every block, and uses a 6 s per-reply timeout
(flash writes on the K1 port are slow). It never retries a write.

## Memory map

| Range | Content |
| --- | --- |
| `0x0000-0x0C7F` | 200 channel records, 16 bytes |
| `0x0C80-0x0D5F` | 14 VFO records (band 0-6, A then B) |
| `0x0D60-0x0E2E` | 207 attribute bytes (200 channels + 7 VFO bands) |
| `0x0E40-0x0E67` | FM broadcast channels |
| `0x0E70-0x0F4F` | settings, keys, logo, DTMF, scan-list priority, F4HWN flags |
| `0x0F50-0x1BCF` | 200 names, 16 bytes (10 used) |
| `0x1C00-0x1CFF` | DTMF contacts |
| `0x1E00-0x1F8F` | calibration |
| `0x1FF0-0x1FF1` | build options (read-only for CHIRP) |
| `0x1FF2-0x1FFF` | F4HWN settings (off timer, GUI, contrast, TOT/EOT, power, PTT) |

Channel record (`radio.c RADIO_ConfigureChannel`, little-endian):

| Byte | Field |
| --- | --- |
| 0-3 | RX frequency, 10 Hz units (`0xFFFFFFFF` or 0 = empty) |
| 4-7 | offset, 10 Hz units |
| 8 / 9 | RX / TX code index (CTCSS 50 tones, DCS 104 codes) |
| 10 | low nibble RX code type, high nibble TX code type (0 off, 1 CTCSS, 2 DCS, 3 DCS inverted) |
| 11 | low nibble offset direction (0 none, 1 +, 2 -), high nibble modulation (0 FM, 1 AM, 2 USB, 3 BYP, 4 RAW) |
| 12 | bit0 reverse, bit1 narrow, bits2-4 power (0 user, 1-5 low 1-5, 6 mid, 7 high), bit5 busy lockout, bit6 TX lock |
| 13 | bit0 DTMF decode, bits1-3 PTT ID |
| 14 | step index (24 steps, F4HWN order) |
| 15 | scrambler; F4HWN ignores it and stores 0 |

Attribute byte (`misc.h ChannelAttributes_t`): bits 0-2 band, bits 3-4
compander, bit 5 scan list 1, bit 6 list 2, bit 7 list 3. `0xFF` or a band
above 6 marks an unused channel. The firmware fixes a stored band from the
frequency (`FREQUENCY_GetBand`: the highest band whose lower edge is at or
below the frequency); NewChirp writes that same band.

Band table (`frequencies.c`, chosen by build option `ENABLE_WIDE_RX` at
`0x1FF1` bit 1): 50/18, 108, 137, 174, 350, 400, 470 MHz lower edges; top
600 MHz (standard) or 1300 MHz (wide).

## Write policy

F4HWN's module uploads `0x0000-0x1CFF` and then `0x1FF2-0x1FFF`. NewChirp
uploads only `0x0000-0x1CFF` (settings are not editable, so `0x1FF2` never
needs sending), in 0x80-byte blocks, then sends the reset. Calibration and
build options are never written. Upload first re-checks the radio's hello
and refuses an image NewChirp read from a different firmware family.

## Channel encoding choices

- Empty channel: record and name `0xFF`, attribute `0xFF` (erased state).
- New channel: record and attribute start from zero (firmware defaults).
- Name: ASCII, space-padded to 10 bytes and six NULs, as F4HWN's module.
- USB: modulation 2 with the narrow bit set, as F4HWN's module.
- TX off: minus offset equal to the frequency (module convention).
- BYP/RAW channels show as FM; their demodulator is kept unless another
  mode is chosen.
- Airband frequencies show as the nearest 25/8.33 kHz channel, like the
  pinned CHIRP UV-K5 driver.
- VFO records keep their band; an erased VFO band attribute is set to that
  band when the VFO is edited, and a VFO frequency must stay in its band.

## Not implemented

Radio settings (hidden), DTMF contacts, FM channels, scan-list priority
channels. Their bytes are written back unchanged from the image.
