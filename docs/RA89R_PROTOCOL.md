# Retevis RA89R programming protocol

Recovered from the official Retevis "RA89R Programming Software"
(`RA89R-Programming-Software_20260302090810_0853.zip`, SHA-256
`daec6f92031a58ad876a1babe57ab477bd97ef58097eedfa7d5669713db7f540`;
inner installer `RA89R+V1.0_20251224.exe`, SHA-256
`2b42e8a22b6b4d95d7c396e9f3426201979e0c81a1dd985231aa9f8c541cffd3`).
The installer is a Setup2Go package; the main .NET program, SHA-256
`8f9f5d302de49fe202a0ee5aecac08ae239c67da38effcf46a3af83cf76d9921`, is
byte-identical to the one in the Retevis RA89G package. The CPS chooses
"RA89R" or "RA89G" from `setting.ini` and the band table; the protocol is
the same for both.

Evidence class: static decompilation of the CPS (`TongXun`, `Class1`,
`Class2`, `ChInformtion`, `ChinfDetail`), plus the vendor default image
`DefaulFile.icf` (SHA-256
`60c38160b7eaed11566f9c5f76b8017b97da2f67789cce98e9548318d7a26d6f`).
There is no OEM serial capture and no physical-radio test yet.

The RA89R is **not** wire-compatible with the RA89 (`docs/RA89_PROTOCOL.md`):
it uses the identity `RA89` instead of `UV99`, encodes every frame body, uses
512-byte blocks over a 0x2F80-byte image, and has a different channel flag
layout and memory map.

## Serial port

- 57,600 baud, 8N1, DTR and RTS asserted (`TongXun` lines 552-553), no flow
  control.
- The CPS sleeps 1 s after opening the port before the first frame.
- No baud-change command is sent in the normal read/write path.
- Each reply restarts a 3-5 s timer; a timeout aborts the session.
- With the "one wire" option (`GbOnlyOneLine`), the CPS expects its own frame
  echoed before every reply. NewChirp skips host-direction frames, so both
  cable types work.

## Frame encoding

Host frames start `FE FE EE EF <cmd>`; radio frames start `FE FE EF EE <cmd>`.
Every frame ends with `FD`.

The body after the 5-byte header is encoded by `DataEncodPro`:

1. Append an LRC byte: the sum of the body bytes, modulo 256.
2. Map each byte `b` to `v = (b + 0x80) & 0xFF`.
3. If `v > 0xF9`, send `FF, v & 0x0F`; otherwise send `v`.
4. Append `FD`.

`DataDecodPro` reverses it: `FF x` decodes to `(0xF0 + x + 0x80) & 0xFF`,
any other byte to `(b + 0x80) & 0xFF`. The last decoded byte must equal the
LRC of the others, or the CPS fails the session. An encoded body can never
contain `FD`, so a frame ends at the first `FD` after its header.

The ACK is `FE FE EF EE E6` with body `00`, which is `FE FE EF EE E6 80 80 FD`
on the wire.

## Session

| Step | Host body (decoded) | Radio reply |
| --- | --- | --- |
| Identify | `E0` `52 41 38 39` ("RA89") | `E1` "RA89" + 25 bytes (36 raw bytes) |
| Programming code (only if requested) | `E7` `FF FF FF FF` | ACK |
| Enter read | `E2` `00000000 00002F80` | ACK |
| Enter write | `E3` `00000000 00002F80` | ACK |
| Read block | `EB` addr(4, BE) len(2, BE) | `E4` addr len data |
| Write block | `E4` addr(4, BE) len(2, BE) data | ACK |
| End | `E5` "RA89" | ACK |

The CPS reads two 2-byte fields from the decoded identify reply, at bytes
`[-6:-4]` and `[-4:-2]` of the body. If the first is `34 35`, or the second
is `35 33` or `34 42`, the CPS opens a password dialog and sends `E7` with the
entered code; `FF FF FF FF` is the no-password code. NewChirp sends
`FF FF FF FF` and, if the radio refuses it, stops with a message asking the
owner to remove the password in the Retevis software.

Reads and writes cover `0x0000-0x2F7F` in 512-byte blocks (the last block is
384 bytes). The CPS's skip of `0x16C0-0x19A0` never triggers because 0x16C0
is not a multiple of 512, so the CPS reads and writes the whole range.
The `EC` band-table command and the factory/test/calibration commands
(`F0`-`FA`, `A0`) are not used by the normal path, and NewChirp never sends
them.

## Memory map

| Address | Contents |
| --- | --- |
| `0x0000` | 200 channels x 21 bytes |
| `0x1140` | 200 extended names x 10 bytes |
| `0x1F00` | Active-channel bitmap (bit set = channel in use) |
| `0x1F20` | Scan bitmap (bit set = scanned, clear = skipped) |
| `0x1F40` | Band limits (RX and TX lower/upper, little-endian x10 Hz) |
| `0x1F70` | Power-on text |
| `0x1F90` | Programming codes |
| `0x1FA0` | Radio name (`RA89_Plus` in the vendor image) |
| `0x2010` / `0x2020` | Scan and general settings |
| `0x2040` / `0x2120` | DTMF channels and settings |
| `0x2160` / `0x2220` | 2-Tone |
| `0x2260` / `0x2460` / `0x2480` | 5-Tone |
| `0x2500` / `0x2580` / `0x2584` | FM radio channels, enable, VFO |
| `0x2900` / `0x2D00` | Phone book names and entries |

## Channel record (21 bytes)

| Bytes | Field |
| --- | --- |
| 0-3 | RX frequency, little-endian, units of 10 Hz |
| 4-7 | TX frequency, same; `FFFFFFFF` = TX off |
| 8-9 | RX tone word, little-endian |
| 10-11 | TX tone word, little-endian |
| 12 | bits 0-1 unknown (kept), 2-3 busy lock (OFF/Sub/Carrier), 4-5 bandwidth (Wide/Mid/Narrow), 6-7 power (High/Mid/Low) |
| 13 | bit 2 "name present", bits 3-4 optional signaling (OFF/DTMF/2TONE/5TONE), others kept |
| 14 | bits 0-3 step (hidden in the CPS), bits 4-7 kept |
| 15-20 | first 6 bytes of the name |

Tone words: the low 12 bits are the value. Above 2600 means no tone; above
511 is CTCSS in 0.1 Hz; otherwise DCS, with the code in octal in bits 0-8.
RX word bits 12-15 hold the scramble setting (0 = off, 1-8). TX word bit 14
inverts the RX DCS code and bit 15 inverts the TX DCS code; bits 12-13 are
kept.

The name is 16 GBK bytes (6 in the record plus 10 at `0x1140`), padded with
spaces; the CPS limits it to 8 characters. A new channel in the CPS starts
from `FF0F FF0F 00 00 01` with space-filled names.
