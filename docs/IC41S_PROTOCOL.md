# Icom IC-41S protocol and image notes

Evidence source: Icom **CS-41S Cloning Software Rev. 1.3**. The package help
identifies the supported transceiver as the **Icom IC-41S UHF C.R.S.
TRANSCEIVER**. No IC-41W model string or other transceiver model was found in
the extracted CPS files.

## Artifact identity

- CPS ZIP SHA-256:
  `9d93ade74ca671a1a037bb39fc5f040cbe1e24ab1447d19747e0230aef23502f`
- Main executable `EX2928E.exe` SHA-256:
  `1b47aae5605044dfb45b937ee4326f0ec108306bf106575ac17ea7e29528d0d5`
- Initial image `EX2928EA.ics` SHA-256:
  `a876e5097d265326dba5ca6ca38023dd91e4ecbac9cf2158cd31cd65553a18f3`
- Supplied sample `IC-41S_80ch_18032011_2_M.icf` SHA-256:
  `eb3dd05b5e4add4bcfeeddb6de8e86f1e2c6cdb2785469b71750891d608ddb9a`

The proprietary CPS executable and sample image are evidence only and are not
committed to this repository.

## Clone transport

REA/Ghidra recovered the following legacy Icom clone frames from the CPS
executable:

```text
FEFE EE EF E0 %04X %04X FD
FEFE EE EF E2 %04X %04X FD
FEFE EE EF E3 %04X %04X FD
FEFE EE EF E4
FEFE EE EF E5 49 63 6F 6D 20 49 6E 63 2E
```

`E4` data uses `%04X%02X` address and length fields, hexadecimal byte text,
and an 8-bit checksum. This is the legacy `IcomCloneModeRadio._raw_frames =
False` path already implemented by CHIRP's `icf` module.

Request framing (Ghidra 12.1.4 on `EX2928E.exe`, 2026-12-01). Every clone
starts in `FUN_00433230`, which calls the speed setup `FUN_00432f38`. At
normal speed that opens the port at 9600 8N1 and sets the session's FE fill
count (`+0x14`, set by `FUN_00434ac0`) to 12; at 38400 it is 48. The E0,
E2 and E3 requests (`FUN_00434f34` states 5 onward) are built as that many
`FE` bytes (`FUN_00432190`) followed by the format string, which
`FUN_004c8f5c` fills with the session's two model words. Those are set by
`FUN_00434a9c` from the document's `+0x1C`, which `FUN_00418590` sets to
`0x2928`, and 0. The hex text is then converted by `FUN_00416f60`, which
skips non-hex characters. So CS-41S sends, at 9600 baud:

```text
FE x12  FE FE EE EF E0 29 28 00 00 FD     identify
FE x12  FE FE EE EF E2 29 28 00 00 FD     clone out (radio to PC)
FE x12  FE FE EE EF E3 29 28 00 00 FD     clone in (PC to radio)
```

E4 data frames use other fill counts (`+0x18`, `+0x1C`; the speed setup sets
`+0x18` to 0) and E5 has none. The `E8` speed-change frames in the same
function are built into a temporary string and discarded, so normal-speed
cloning never sends them. NewChirp sends the same E0/E2/E3 bytes (driver
`_FillPipe`, `_id_query_with_model`) and leaves E4/E5 unchanged. CHIRP's
default identify (two FE and four zero bytes) went unanswered on a radio
that CS-41S reads through the same interface (mailbox UIDs 1090, 1151,
1159).

The CPS serial settings are 9600 8N1 for normal cloning and 38400 8N1 for high
speed. NewChirp initially uses normal speed only. The initial image reports
model header `29280000`, map revision `1`, 16-byte ICF records, and a decoded
image size of `0x7D80` bytes.

## Image layout

- Serialized variable data starts at `0x0178`.
- When channel data is present, a 200-byte zone section precedes the channel
  table, so channels begin at `0x0240`.
- An empty CPS image omits the zone section and stores its placeholder channel
  at `0x0178`.
- The global settings block follows the channel records. Its stable marker is
  `50 0F 01 02 46 45 43 10`.
- Each channel record is 22 bytes:

| Offset | Size | Meaning |
| --- | --- | --- |
| `0x00` | 4 | RX frequency in big-endian Hz |
| `0x04` | 4 | TX frequency in big-endian Hz |
| `0x08` | 2 | RX CTCSS/DCS value, unknown encoding |
| `0x0A` | 2 | TX CTCSS/DCS value, unknown encoding |
| `0x0C` | 8 | Channel label, space padded |
| `0x14` | 2 | Packed channel flags |

The sample proves flag `0x40` marks an active channel and flag `0x20` requests
the stored TX frequency (split/duplex). Other flag bits, the tone encoding,
radio settings, scan-list membership, and zone-record fields remain
provisional and are preserved without modification.

The supplied sample contains 93 channel records. The CPS help specifies 450
to 520 MHz private-channel operation, 2.5 and 3.125 kHz steps, eight zones,
and eight-character private-channel names.

## Validation limits

No physical IC-41S image or transfer capture was available. The driver is
therefore experimental and read/write enabled with backup-first warnings.
Hardware validation must compare a full unedited download with CS-41S, then
change one simplex and one split channel and verify both with a readback.
