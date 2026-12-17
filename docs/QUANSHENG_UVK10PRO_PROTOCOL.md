# Quansheng UV-K10 Pro protocol

Status: recovered by decompiling the OEM CPS (static analysis). The read
path is confirmed on two radios (mailbox UIDs 1212 and 1401). The channel
write path below is traced from the CPS's own write code and checked
offline against the owner's CPS backup; it has not been tried on a radio
or compared with a serial capture of the CPS writing.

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
| 709 write | host | u32 address, u16 length (≤ 128), u8 advance flag (0), u8 reserved, u32 magic, always 128 data bytes (zero padded); header length field 12 |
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

The owner's `.dat` also re-encodes exactly: decoding each of its 16
channels and encoding it again gives the CPS's bytes, and the table
NewChirp would write equals the CPS's.

## Write procedure (CPS)

Write button (`main.toolStripButton2_Click`): new random magic code, open
the port, `Login()` (connect 700/701 up to 3 times, parameter version
must be 0, password dialog if set), close the port; `GetCpsData()`
rebuilds the whole 880,640-byte image from the UI (everything FF first);
then `wfm_progress` opens the port again, without a new connect, and
writes in this order, stopping at nothing (each step's result is only
collected):

1. `WriteChannel()`: for each of the 999 channels whose table byte is
   below 7, the 64-byte record at `index * 64` (one 709 each), then the
   in-use table: 1024 bytes at 0x11000 in eight 128-byte writes. The
   table is the 999 channel bytes, the seven VFO band bytes 0-6
   (`GetChannelFlagParam`), and 18 × FF. Records of empty channels are
   not written; the radio keeps whatever was there.
2. VFO, FM, general 1 and 2, A/B channel index, scan lists, power-on
   password, hidden parameters, DTMF and 5-tone contacts, APRS,
   APRS messages, picture (only when one was loaded).
3. Sleep 1 s, reboot (1501, no reply read), sleep 0.5 s, close.

`WriteBlock()` splits a region into writes of at most 128 bytes.
`protocol_struct.Write()` sends each block once and waits 1 s for a reply
whose message type is 710; it does not check the echoed address and
does not retry. The firmware-update (705/706), resource (0x50000) and
frequency-lock (0x1C000) paths are separate menu items and are not part
of the write.

NewChirp writes only step 1 and the reboot (step 3), with the same block
order, sizes, single attempt, timeouts and delays; it stops at the first
block without a 710 reply and does not reboot then. The CPS's own
resource and frequency-lock tools also write a single region followed by
a reboot, so the radio accepts a write that leaves the other regions
untouched.

Channel record encoding (`cps_convert.convert_data(CHANNEL_INFO)`):
frequencies are MHz × 100000 rounded; the offset field is |TX - RX| with
direction 1 (+) or 2 (-), and 0/0 when simplex. CTCSS is Hz × 10; DCS is
the three octal digits as an octal number (023 → 0x13). Tone type 0
none, 1 CTCSS, 2 DCS normal, 3 DCS inverted. Name: 16 bytes in the
Windows code page, zero padded. The step byte and the reserved bytes are
never set (0). The table byte is the first of the seven bands holding
the RX frequency (`GetChnFreqRang`, inclusive edges). A new channel in
the CPS (`InitChannelInfo`) is FM, 25 kHz, high power, squelch 4, no
scan list, DTMF, APRS off. The CPS offers 51 CTCSS tones (CHIRP's 50 plus
63.0 Hz) and 107 DCS codes; there is no TX-off setting, and RX and TX
must both be in a band (`Util.IsValidFreq`).

A channel stored by the radio itself (UID 1401 image) keeps an offset
with direction 0 and a step byte of 12; NewChirp keeps such bytes when
it rewrites an existing channel.

## CPS backup (.dat)

`.dat` is `main.CpsData` written as-is (save) and read as-is (open):
880,640 bytes at radio addresses, no header, checksum or encryption.
Regions the CPS does not fill are FF. NewChirp recognises it by size
and an in-use table whose bytes are 0-6 or FF followed by 00-06 and FF,
and opens it as an image. NewChirp does not write `.dat`: a NewChirp read
holds only channels, and a `.dat` with FF settings written back by the
CPS would overwrite the radio's settings.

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
- Whether the radio needs the reboot (1501) after a channel-only write
  (NewChirp sends it, as the CPS does).
- Whether the radio's VFO band bytes at 0x113E7 are always 0-6 (the CPS
  always writes 0-6 and never reads them).
- How the radio treats a channel with an empty name (the CPS always
  writes "CH-nnn" for unnamed channels; NewChirp writes zeros).
