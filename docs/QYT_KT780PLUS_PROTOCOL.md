# QYT KT-780 Plus protocol (work in progress)

Status: static analysis of the OEM CPS only. Nothing here has been tested on
a radio, against a capture, or in a replay. Do not build a write path from it.

## OEM software

Downloaded 2026-12-02 from QYT's download page
(`https://www.qytradio.com/category/downloads/2`).

| File | SHA-256 |
| --- | --- |
| `780PLUS_VHF_E_CPS(256CH_VIP).rar` (VHF, 256 channels) | `cc84cebd36e2cf5a867e57f043c8e851b1b79796f55fd7d749176a5012d25a5e` |
| `KT-780PLUS UHF 200CH programming software driver.rar` (UHF, 200 channels) | `51b0ff7deda747212cde2ca0d2b8ab78cc0349756f04e0cab05941b4608b2177` |
| `KT-780Plus_TFT_CPS(256ch Version).exe` (VHF CPS, "V18.6.18") | `485c7d7ba444814028f38b7f1554e81f152392853de26144e2941d95e4a2bb1d` |
| `TK780Plus_UHF_CPS.EXE` (UHF CPS) | `c72a4b6135f13d41972c158f434c74ebf04cf48a234dddd1187f130c5d7f08a3` |

Both are Visual Basic 6 native-code programs written by Quanzhou Wouxun
("KG08 series program software", project `HTY2880_PCS.vbp`, internal model
string `150M_VIP_256`). Serial I/O uses MSComm32 with late binding; the
dispatch IDs below were matched to MSComm's property order (CommPort 4,
InBufferSize 0x0B, InBufferCount 0x0C, InputLen 0x0E, PortOpen 0x14,
RThreshold 0x15, Settings 0x17, Output 0x19, Input 0x1A, CommEvent 0x1B,
InputMode 0x1D).

## Transport (VHF CPS, static)

- Port: `9600,N,8,1`, InBufferSize 1024, InputLen 1, RThreshold 1, binary
  input mode. Replies are handled in the OnComm event, which compares
  InBufferCount with a per-phase threshold and then reads the bytes.
- Host bytes are queued in a table and sent one byte per 10 ms timer tick
  (Timer.Interval = 10).
- Handshake (`DAT_0057c160`, set at 0x464dfd): `55 20 18 04 08 FF DC 02`.
- Identification reply: read once InBufferCount > 0x31. Accepted when
  byte[0] = 0x01 and byte[0x30] = 0x55, or byte[0] = 0x06 and
  byte[0x31] = 0x55 (a leading ACK, which the CPS strips). Band limits are
  stored as decimal digits, three per value: bytes 0-2 and 3-5,
  0x10-0x12 and 0x13-0x15, 0x20-0x22 and 0x23-0x25, 0x28-0x2A and
  0x2B-0x2D (MHz). Two five-character fields follow (from 0x0A and 0x1A).
- Host answers a valid identification with `06`.
- Then `53 3D F0 10` (read 16 bytes at 0x3DF0); reply handled once
  InBufferCount > 0x13 (`58 3D F0 10` + 16 data bytes).
- Channel read: `53 AH AL 40` for blocks 1..65, address = (block - 1) x
  0x40 from base 0x0000, so 0x0000-0x103F. The reply is handled once
  InBufferCount > 0x44: the CPS stores 0x44 bytes (`58 AH AL 40` + 64 data)
  and clears the input buffer, so a 69th byte (checksum or stray ACK) is
  discarded unread. Each block is acknowledged with `06`.
- Block count: 256 channels / 4 + 0.9, truncated, + 1 = 65.
- Channel write (not for implementation yet): `X` frames of 16 bytes from
  base 0x0000, each sent after the radio's `06`.
- Other forms (options, signalling) use base 0x3E00 with blocks 8-11
  remapped to 0x3F00-0x3F30 and 0x3E40 replaced by 0x3E50, and send `45`
  ("E") at the end.

## Match with CHIRP's btech family

The handshake format (`55 20 YY MM DD FF DC 02`), the 50-byte
identification, `06 53 AH AL 40` reads answered by `06 58 AH AL 40` + 64
bytes (69 bytes, the CPS's "more than 0x44" threshold), 16-byte `06 58`
writes acknowledged with `06`, the 0x3DF0 "id2" read and the dummy
first-block read are exactly what `chirp/drivers/btech.py` documents and
uses for the BTECH/QYT mobiles. The UHF CPS uses handshake
`55 20 17 05 19 FF DC 02` and 200 channels (0xC8). NewChirp's driver
reads 0x0000-0x3FFF like btech and decodes with the GMRS-50X1 layout.

## Unknown

- The 69th byte is btech's leading ACK, not a checksum; confirm on a radio.
- What the 0x3DF0 block holds (password and model checks are suspected:
  "PassWord Error, Reading Stop"). btech skips it without problems.
- Whether the GMRS-50X1 channel layout and names at 0x1000 match a real
  KT-780 Plus, and its identification fingerprint (the bytes btech keeps
  at 0x3F70).
- Why the CPS's channel form reads only 0x0000-0x103F (names and settings
  are presumably read by its other forms).
