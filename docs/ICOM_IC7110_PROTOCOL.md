# Icom IC-7110 CI-V memory protocol

Driver: `drivers/newchirp_icom_ic7110.py` (experimental, read and write).

No physical IC-7110 has been tested. Everything below comes from Icom's
published documents and static inspection of CS-7110.

## Evidence

| Item | SHA-256 |
| --- | --- |
| IC-7110 CI-V Reference Guide (`IC-7110_ENG_CI-V_0.pdf`, icomjapan.com manual 4823) | `d43bb2ef510017ae9e0958785f115cba5eb55e81ba763683fc2afe0a011d3e9d` |
| IC-7110 Advanced Manual (manual 4811) | `f1a9c5610b686040c62c3c280e1bc9944d3cc2bdfd4b1296dc4178c5ce793dac` |
| CS-7110 1.01 `Cs7110_ver101.zip` (firmware_driver 4791, 2026-12-10) | `7e5f46c32748a977fcd98414577a51a80402b0ce1d41bb851abf2a8d866db0d2` |
| `CS7110.exe` (32-bit, InstallShield `data1.cab`) | `e2005410639e086d784aaccf7202d8993ab30e84441b5544ef42f0e0f5ea0444` |

None of these files are committed.

## Why CI-V and not the CS-7110 clone

CS-7110 replaces the complete radio image. The CI-V guide documents the same
channel data one memory at a time, with an OK or NG reply for each write. A
fault can then affect one channel instead of every setting, so NewChirp uses
CI-V. The clone transport was not traced.

## Contract

| Operation | Host sends | Radio replies |
| --- | --- | --- |
| Read | `FE FE BA E0 1A 00 <group:2> <channel:2> FD` | `FE FE E0 BA 1A 00 <record:115> FD` |
| Read, blank slot | same | address followed by `FF` (assumed, see below) |
| Write | `... 1A 00 <record:115> FD` | `FE FE E0 BA FB FD` OK, `FA` NG |
| Clear | `... 1A 00 <group:2> <channel:2> FF FD` | OK or NG; not allowed for group 0100 |

- Frames end at `FD`. No checksum. Group and channel are big-endian BCD.
- Default address `BA` (Basic manual, CI-V Address).
- USB "Serial Port A (CI-V)" on the RF unit or the controller. The controller
  port needs USB (Controller) set to COM. `[REMOTE]` is 4800-19200 or Auto.
- Echo Back defaults to OFF and CI-V Transceive to ON, so the driver skips
  echoes and broadcast frames.

## Record (guide p. 22, zero-based offsets)

| Offset | Size | Field |
| --- | --- | --- |
| 0 | 2 | Group 0000-0099; 0100 = Call channels |
| 2 | 2 | Channel 0000-0099; Call 0000-0003 = 144 C1, C2, 430 C1, C2 |
| 4 | 1 | High nibble split, low nibble Select 0-3 |
| 5 | 47 | Receive block |
| 52 | 47 | Transmit block; used with split, otherwise a copy of receive |
| 99 | 16 | Name, ASCII |

Block: frequency 5 (little-endian BCD, 1 Hz), mode 1 (00 LSB, 01 USB, 02 AM,
03 CW, 04 RTTY, 05 FM, 06 WFM, 07 CW-R, 08 RTTY-R, 17 DV), filter 1 (01-03),
data mode 1, duplex/tone 1, digital squelch 1 (high nibble), repeater tone 3,
tone squelch 3, DTCS polarity 1 (high nibble transmit), DTCS code 2, CSQL
code 1, offset 3 (little-endian BCD, 100 Hz), UR/R1/R2 call signs 8 each.

Tone nibble: 0 off, 1 TONE, 2 TSQL, 3 DTCS, 4 DTCS(T), 5 TONE(T)/DTCS(R),
6 DTCS(T)/TSQL(R), 7 TONE(T)/TSQL(R).

## What CS-7110 confirms

- Its mode, filter, tone, DTCS polarity, digital squelch and Select option
  lists hold the same choices as the guide.
- Three embedded factory images (0x3D980 bytes, `IcomCloneFormat3`) have four
  Call channels at 0xA21D, 83 bytes each. The 41,500 bytes before them are
  exactly 500 such records from 0x0001, matching the manual's 500-channel
  limit. Each record has two 33-byte blocks, then the name: the same
  receive/transmit split as the CI-V record.

## Write policy

1. Read the slot. If the channel is unchanged, send nothing.
2. Send the record and require `FB`.
3. Read the slot back and stop at the first difference.

Channels with an undocumented mode, tone or duplex value are never rewritten.

The IC-705 shares this driver; see `docs/ICOM_IC705_PROTOCOL.md`.

## Not confirmed

- Everything on a physical radio.
- The blank-slot reply. The guide documents `FF` only for clearing; other
  Icom CI-V radios also use it for blank reads. Any other reply stops the
  read with an error.
- The NG reply when 500 channels are already stored.
- Radio settings (`1A 05`), group names, scan edges and D-STAR lists are not
  supported.
