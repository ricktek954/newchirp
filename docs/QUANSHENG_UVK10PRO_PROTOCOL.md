# Quansheng UV-K10 Pro protocol

Status: recovered by decompiling the OEM CPS (static analysis). The read
path is checked against the owner's CPS backup and channel export (decode
only). Nothing has been tested on a radio, against a serial capture, or
in a replay. Do not build a write path from this document alone.

## Evidence

| Item | SHA-256 |
| --- | --- |
| `UV-K10_Pro_CPS.zip` (owner, mailbox UID 1202) | in `tools/rea` (local only) |
| `UV-K10 Pro 0.57.exe` (Setup Factory installer) | `acd62c9e5d7b0c68b37d8e87d7b8103434c9a33efb012c97c74d331356bf5252` |
| Installed `UV-K10 Pro.exe` (.NET, project "K7") | `aacae556ad92b97febe5e1ed61eb343912aa7c3086ab7c7bd4486bc94073f4ee` (payload 10 of the installer) |
| Owner backup `UV-K10 Pro.dat` (880,640 bytes, private) | `c66e35d7649692666a4e7becc7f8d280a870c0c5ec7c8b63dacc77123533a58c` |
| Owner channel export CSV (private) | `f254aca0974b524285f5b82e920c06ae658186177e1986385764547c388dc2ab` |

The installer is Setup Factory: an XOR-0x07 masked `irsetup.exe`, then
PKWARE DCL ("implode") streams. They were unpacked without running
anything (`tools/rea/installers/sf_extract.py`, local only) and the CPS
was decompiled with ILSpy. Relevant sources: `ComPort.cs`,
`protocol_struct.cs`, `wfm_progress.cs`, `main.cs` (Login,
ConvertCpsChannelParam, GetChnFreqRang), `cps_convert.cs`,
`CPS_CHANNEL_INFO.cs`, `param_string.cs`, `Util.cs` (IsValidFreq).

## Transport

- Serial 38400 8N1, RTS off, DTR left at the .NET default (off). Read
  timeout 1 s (connect) / 2 s (data).
- Frame: `AB CD <u16 LE len> <body> <u16 LE CRC> DC BA`. The CRC is
  CRC-16/X-25 (reflected 0x8408, init 0xFFFF, final complement) over the
  plain body. Body and CRC are XORed with the 16-byte UV-K5 key
  `16 6C 14 E6 2E 91 0D 40 21 35 D5 40 13 03 E9 80`, restarting at the
  body. The CPS does not check reply CRCs (`PareData`).
- Every body starts with `<u16 type> <u16 len>`.

| Type | Direction | Body after the header |
| --- | --- | --- |
| 700 connect | host | u32 magic, u32 UTC seconds, 4 bytes APRS position flags, 3 × u32 position (all zero from the CPS Link()) |
| 701 connect reply | radio | 16-byte version string, u8 password set, u8 start lock, u8 parameter version, u8 reserved, 4 × u32 challenge, 4 × u32 UUID |
| 707 read | host | u32 address, u16 length (≤ 128), 2 reserved, u32 magic |
| 708 read reply | radio | u32 address, u16 length, 2 reserved, data |
| 709 write | host | u32 address, u16 length, u8 advance flag, u8 reserved, u32 magic, 128 data bytes |
| 710 write reply | radio | u32 address |
| 725 / 726 auth | both | AES challenge response (CPS password; not implemented) |
| 1501 reboot | host | none; sent by the CPS after a write |

The magic code is a random u32 chosen per session, sent in the connect
and repeated in every read and write. The CPS connects (Link, 3 tries),
closes the port, reopens it and reads; it checks that the parameter
version is 0 and asks for the CPS password when the password byte is 1.

## Memory map (radio addresses, same as the `.dat` file offsets)

| Address | Contents |
| --- | --- |
| 0x00000 | 999 channel records, 64 bytes each |
| 0x10000 | VFO A/B, 7 bands each |
| 0x11000 | channel-in-use table, 999 bytes: band index 0-6, 0xFF empty |
| 0x12000 | FM / broadcast radio |
| 0x13000, 0x14000 | general settings 1 and 2 |
| 0x15000 | A/B channel indices |
| 0x16000 | 32 scan lists |
| 0x17000, 0x18000 | power-on password, CPS password |
| 0x19000 | hidden parameters |
| 0x1A000, 0x1A800 | DTMF and 5-tone contacts |
| 0x1B000 | ultra-high power flag |
| 0x1C000 | frequency lock table |
| 0x1E000, 0x2E000 | APRS configuration, predefined messages |
| 0x45000, 0x50000 | power-on picture, resources |

Band index (Util.IsValidFreq): 25-76, 108-136, 136-174, 174-350,
350-400, 400-470, 470-600 MHz.

Channel record:

| Offset | Field |
| --- | --- |
| 0x00 | u32 RX frequency, 10 Hz |
| 0x04 | u32 offset, 10 Hz |
| 0x08 | APRS PTT (off/start/end), APRS TX channel (current, 1-8) |
| 0x0A, 0x0B | RX and TX tone type: 0 none, 1 CTCSS, 2 DCS N, 3 DCS I |
| 0x0C | shift: 0 simplex, 1 +, 2 - |
| 0x0D | bandwidth: 0 25 kHz, 1 12.5 kHz |
| 0x0E-0x16 | step, scrambler (0-10), power (low/high/ultra high), busy lock, reverse, signalling decode, PTT ID, demodulation (FM/AM/CW), scan list (0-31, 32 all, 0xFF none) |
| 0x17 | squelch 0-9 |
| 0x18 | name, 16 bytes (system code page, GB2312 on Chinese Windows) |
| 0x28, 0x2C | u32 RX / TX tone: CTCSS Hz × 10, DCS as three octal digits |
| 0x30 | 12 reserved bytes |
| 0x3C | signalling type: DTMF / 5-tone |
| 0x3D | APRS RX switch |

## Read procedure (CPS and NewChirp)

Connect, read the in-use table (0x11000, 999 bytes, in 128-byte reads),
then read the 64-byte record of each channel whose table byte is below 7.
NewChirp stores 0x11400 bytes (records and table; everything else 0xFF)
and does not read settings yet.

## Offline check

The owner's `.dat` decodes to 16 channels, matching every one of the 16
rows of his CSV export (RX and TX frequency, name, CTCSS encode, mode,
power, scan list, squelch); the other 983 decode as empty.

## Unknown

- Whether the radio answers on a plain cable without any wake-up, and how
  long it takes to reply.
- Whether the radio uses the connect message's UTC time to set its clock
  (likely, given GPS/APRS).
- The power output of each level.
- The write path, including whether 1501 (reboot) is required after a
  write.
