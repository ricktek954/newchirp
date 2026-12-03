# Moonraker Metis protocol

Status: static analysis of the OEM CPS only. Nothing here has been tested on
a radio, against a capture, or in a replay. NewChirp's Metis support is
read-only.

## OEM software

Downloaded 2026-12-03 from the Google Drive links on Moonraker's Metis
product page (moonrakeronline.com), never run.

| File | SHA-256 |
| --- | --- |
| `MOONRAKER_Metis_PC_Software.rar` | `aea856b47dc4ed8470480b77743813b3c4f2fce1dbe21e3d00b542060a33c159` |
| `KT5500_CPS.exe` (from `KT5500_CPS.CAB`, "V22.08.12") | `77e2fa3e6521ae438c71c730a6fcbe05208cce32ead6f19d8e25bcc0d052ae8b` |
| `Metis - User Manual.pdf` (scanned images, no text layer) | `5b465fcf3df2f2571c85c906f46fdb2c1e961ad0fe0085178272526c7a9ad505` |

The RAR holds a Visual Basic 6 setup (`setup.exe`, `SETUP.LST`,
`KT5500_CPS.CAB`; one of its two copies is empty). The CPS is QYT's
KT5500 program, built by Wouxun ("2006-2016 WOUXUN. Corp"), the same
family as the KT-780 Plus CPS (docs/QYT_KT780PLUS_PROTOCOL.md). It was
decompiled with Ghidra (local `tools/rea/moonraker_metis`).

## Transport

- MSComm serial, the btech mobile protocol (9600 8N1).
- Handshake, built at startup in `FUN_00464810` (0x464941-0x4649b7):
  `55 20 21 01 23 FF DC 02`. This is exactly CHIRP's `MSTRING_KT5000`
  (QYT KT-5000).
- Identification: accepted when byte 0 = 0x01 and byte 0x30 = 0x55, or
  byte 0 = 0x06 (ACK) and byte 0x31 = 0x55 (decompile line ~3617), the same
  rule as the KT-780 Plus CPS. The CPS does not look for CHIRP's KT-5000
  fingerprint `WP9114`; that string is not in the program.
- Reads: `53 AH AL 40` frames (`DAT_0057866c[0] = 0x53`), the btech
  64-byte block read.

## NewChirp profile

`Moonraker_Metis` (`drivers/newchirp_qyt_kt780plus.py`) uses CHIRP's QYT
KT-5000 class for the memory layout (color-mobile layout, 200 channels,
High 25 W / Low 5 W) and NewChirp's QYT CPS transport: CPS handshake,
identification rule above (any fingerprint), 0x0000-0x3FFF in 64-byte
reads, the identification saved as `metis_ident`. Writes are disabled.

## Unknown

- The Metis's identification fingerprint (whether it is `WP9114`).
- Whether the KT-5000 channel layout and band-limit table match the Metis
  (UK 144-146 / 430-440 MHz, 25 W VHF / 20 W UHF per retailers).
- Power level names and watts on the Metis.
