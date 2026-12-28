# Icom IC-V3500 protocol

Evidence behind `drivers/newchirp_icom_icv3500.py` and the Web Programmer's
`lib/icom-icv3500-web.ts`.

## Evidence

- Icom CS-V3500 1.10, downloaded from Icom by the maintainer:
  `Csv3500_ver110.zip`, SHA-256
  `1e6f5efb3fb64ffe0294180f46d361406007f5434a0788874cb1f73e36e16c77`
- `CSV3500.exe` 1.10 (Borland C++Builder), SHA-256
  `32d91297fc9dc36cea6a62616f3ab282795252ce28bb591bc414b0ed4fab0250`
- Static analysis (disassembly, forms, help file) and the factory default
  images inside the program for the USA and European versions.
- No serial capture, no image from a radio and no radio test.

## Same model number as the IC-2300H

The radio reports `32 51 00 01`, as the IC-2300H does, and both use 6304
bytes. The settings block at `0x1660` differs:

| Setting | IC-2300H (CHIRP) | IC-V3500 |
| --- | --- | --- |
| 0x00-0x0B | same | same |
| BANK/OPT key, emergency channel, alert volume, temporary volume | none | 0x0C-0x0F |
| Dimmer | 0x0D | 0x11 |
| Display colour | 0x0E | none |
| Auto dimmer and everything after it | 0x0F on | 0x12 on (3 bytes later) |
| Microphone UP / DN key | 0x24 / 0x25 | 0x27 / 0x28 |

The microphone key codes are never zero (UP 1-9; DN 1-8 or 10), so NewChirp
uses their position to tell the radios apart. It refuses to read or write the
other model, and its guard on CHIRP's IC-2300H driver keeps IC-V3500 radios
and files out of it. CHIRP's IC-2300H test image and the CS-V3500 defaults are
both recognised correctly; no real IC-V3500 image has been checked yet.

## Serial session

9600 baud, 8N1, on the SP jack: radio off, connect the cable, radio on.
Frames are `FE FE`, address pair, command, payload, `FD`.

| Step | Command | Payload |
| --- | --- | --- |
| Identify | `E0` | `00 00 00 00` |
| Identity | `E1` | model:4, byte, map revision, comment... |
| Clone out / in | `E2` / `E3` | `32 51 00 01` |
| Data | `E4` | ASCII hex: address:2 length:1 data checksum:1 |
| End | `E5` | from the PC: `Icom Inc.` + block count in hex |
| Result | `E6` | `00` = accepted |

- The PC sends 197 blocks of 32 bytes, so its end text is `Icom Inc.C5`.
- The checksum makes the sum of the record's bytes zero.
- CS-V3500 refuses a map revision above 1; so does NewChirp before a write.
- CS-V3500 also has a 38,400 baud mode (`E8`). Its help says to use normal
  speed if errors occur. NewChirp uses normal speed only.

## Memory map

| Address | Contents |
| --- | --- |
| `0x0000` | 200 channels, 16 bytes each |
| `0x0C80` | Scan edges 1A, 1B, 2A, 2B, 3A, 3B; call channel at `0x0CE0` |
| `0x0D00` | Marine channels, preserved |
| `0x1340` | One flag byte per channel (none for the call channel) |
| `0x1480` | 10 bank names, 6 characters, 8 bytes apart |
| `0x14D0` | Comment, 16 characters |
| `0x14E0` | Bitmap: show the name instead of the frequency |
| `0x1500` | VFO, preserved; weather channel at `0x1538` |
| `0x1560` | 16 DTMF memories: 24 digits, two per byte; length at +15 |
| `0x1660` | Settings; copies for F-1 and F-2 at `0x1740` and `0x17C0` |
| `0x1880` | Map revision; `32510001` at `0x1888` |

### Channel record

| Byte | Contents |
| --- | --- |
| 0-1, 2-3 | Frequency and offset, little-endian |
| 4-9 | Name |
| 10, 11, 12 | Repeater tone, CTCSS and DTCS index |
| 13 | High: tuning step. Low: 0 off, 1 tone, 2 TSQL, 3 DTCS transmit only, 4 DTCS, 5 TSQL-R, 6 DTCS-R |
| 14 | Bit 7, 6: frequency, offset in 6.25 kHz instead of 5 kHz units; 5-4: FM, FM-N; 3-2: High, Low, Mid-L, Mid-H |
| 15 | Bits 7-6: DTCS polarity (TX, RX); 5-4: simplex, -, +; 3: DTMF; 2: reverse; 1: transmit inhibit |

Units: 5 kHz when both values allow it, else 6.25 kHz when both allow that,
else each on its own. The tuning step plays no part: the European default
stores `0x5AA0` with a 25 kHz step, which is 145.000 MHz at 6.25 kHz.

Flag byte: bit 5 empty, bit 4 skip, bit 6 marine use, low nibble bank (0-9 for
A-J, 10 for none). CS-V3500 marks an empty channel `0x3A` with a record of
`FF`. The other bits are preserved.

## Limits taken from CS-V3500

- Receive 136-174 MHz, offset up to 20 MHz, names in capitals.
- It sets no transmit limits; the radio applies those of its version.

## Open questions

- CHIRP's IC-2300H driver multiplies the stored frequency by the tuning step
  and shows tone mode 3 as DTCS. If the IC-2300H stores these as the IC-V3500
  does, both are wrong there. CS-2300H has not been checked.
