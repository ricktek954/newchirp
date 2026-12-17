# Moonraker Metis protocol

Status: static analysis of the OEM CPS plus one owner read. The read was
confirmed on a real radio through the Web Programmer (mailbox UIDs 1253,
1279). The write below comes from the CPS only: it has been tested offline
against a fake radio, never on a radio or against a capture.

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
decompiled with Ghidra 12.2 (local `tools/rea/moonraker_metis`); the
write path was read from the disassembly, because the decompiler hides the
x87 address arithmetic.

## Transport

- MSComm serial, the btech mobile protocol, "9600,N,8,1"
  (`FUN_0053c480`).
- Handshake, built at startup in `FUN_00464810` (0x464941-0x4649b7):
  `55 20 21 01 23 FF DC 02`. This is exactly CHIRP's `MSTRING_KT5000`
  (QYT KT-5000).
- Identification: accepted when byte 0 = 0x01 and byte 0x30 = 0x55, or
  byte 0 = 0x06 (ACK) and byte 0x31 = 0x55, the same rule as the KT-780
  Plus CPS. The read dialog and the write dialog (`FUN_0054da00`, near
  0x54f40a) use the same rule; the write dialog also parses BCD band
  limits out of the identification. The CPS does not look for CHIRP's
  KT-5000 fingerprint `WP9114`; that string is not in the program.
  The owner's read (UID 1253) does carry `WP9114` in memory at 0x3F70.

## Read

- The CPS sends `53 AH AL 40` (four bytes, no leading ACK) and expects
  more than 0x44 bytes: `06 58 AH AL 40` + 64 data bytes.
- NewChirp sends `06 53 AH AL 40`, as CHIRP's btech driver and the
  Web Programmer do. The owner's Web Programmer read with that framing
  matched the radio (UID 1279).
- 0x0000-0x3FFF in 64-byte blocks, then a final `06`.

## Write (CPS "Write Data to Radio" dialog)

Start: `FUN_0054c6b0` sends the 8-byte handshake (length 8, from
`DAT_00578160`), sets write mode (`+0xa4 = -1`), block counter
`+0xba = 0`, end `+0xb4 = 0x310`, and base `DAT_00578408/9 = 0`
(`__vbaUI1I2(0)`, 0x54c8f3-0x54c8fe).

OnComm handler `FUN_0054da00`:

| Step | Host bytes | Radio reply | Next state | Evidence |
| --- | --- | --- | --- | --- |
| Handshake | `55 20 21 01 23 FF DC 02` | 50 bytes, identification rule above | First write block | 0x54c8d1 (length 8) |
| First block | `58 00 00 10` + 16 bytes of image 0x0000 (20 bytes, no leading ACK) | `06` | counter = 1 | 0x5512eb-0x551496 (length 0x14) |
| Block n (1..0x30F) | `06 58 AH AL 10` + 16 bytes of image n*0x10 (21 bytes) | `06` | counter n+1 | 0x54e447-0x54e6fe (length 0x15) |
| End | nothing sent | | closes the port and reports success | 0x54dd19: stop when counter >= 0x310 |

- Address = counter * 0x10: high byte `Int(n / 16)`, low byte
  `n*16 - Int(n/16)*256` (constants 16.0 at 0x401358 and 256.0 at
  0x401350), plus the zero base.
- Data comes from the CPS image buffer (`DAT_005780ac`, 16 bytes x 0x401
  blocks), block `base*16 + n`: the image is written at the same
  addresses it was read from.
- Only a first reply byte of `06` advances (0x54dcb7); anything else is
  ignored and the dialog waits. There is no retry.
- Written range: 0x0000-0x30FF. Nothing at 0x3100-0x3FFF (band limits at
  0x3C90, fingerprint at 0x3F70, calibration) is written. This matches
  CHIRP's KT-5000 `UPLOAD_MEM_SIZE = 0x3100`.
- Other forms in the CPS have their own small writers (for example
  `FUN_004683e0` writes 13 blocks at 0x0000-0x007F, 0x3F00-0x3F3F and
  0x00C0 for one dialog); NewChirp does not use them.

## Channel fields

- KT-5000 color-mobile layout (CHIRP `COLOR9900_MEM_FORMAT`): 200 16-byte
  channel records at 0x0000, 7-character names in 16-byte records at
  0x1000.
- Power, record byte 14: the CPS channel grid offers HIGH and LOW only
  and decodes `byte & 7`, LOW when 1, HIGH otherwise (0x476b2b-0x476c83).
  The radio's own menu (manual, menu 3 TXP) has HIGH, MID and LOW, and
  the owner's read holds a 2 on one channel, so NewChirp shows 0 High,
  1 Low, 2 Mid (Mid unconfirmed) and 3 as High, like the CPS.
- Re-encoding all 200 channels of the owner's read changes no byte.

## NewChirp profile

`Moonraker_Metis` (`drivers/newchirp_qyt_kt780plus.py`) uses CHIRP's QYT
KT-5000 class for the memory layout and NewChirp's QYT CPS transport.
Read: CPS handshake, identification rule above (any fingerprint),
0x0000-0x3FFF, the identification saved as `metis_ident`.

Write (experimental): channels only; radio settings stay hidden, and the
rest of 0x0000-0x30FF is written back as read. Before sending anything
NewChirp checks that the image is complete and holds `WP9114` at 0x3F70.
After the handshake it refuses to write if the identification differs
from the `metis_ident` saved with the image. Then it sends the CPS
sequence above and stops, with the failing address, at the first block
not answered with `06` within 2 seconds. It never retries a block.

## Unknown

- Whether raw power value 2 is the radio's MID level, and the watts for
  each level (25 W VHF / 20 W UHF is the only published figure).
- The write has not been tried on a radio.
- Radio settings (0x0E00 onward) have not been checked against the
  Metis menus; they stay hidden.
