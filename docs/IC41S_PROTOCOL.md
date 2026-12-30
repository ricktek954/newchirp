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
both to 0) and E5 has none. The 2026-12-01 note that the normal-speed path
builds its `E8` frames and discards them was wrong: see "E8 preamble"
below. The speed setup stores them as the session's preamble (`+0x4C`,
`FUN_00434afc`) at both speeds.

The CPS serial settings are 9600 8N1 for normal cloning and 38400 8N1 for high
speed. NewChirp uses normal speed only. Its reads send no `E8`; its writes
send CS-41S's fixed normal-speed `E8` preamble (see "E8 preamble"). The initial image reports model header `29280000`, map
revision `1`, 16-byte ICF records, and a decoded image size of `0x7D80`
bytes. That is the CS-41S file size, not the radio's: see "Clone size".

## Owner captures (2026-12-05)

An IC-41S owner (mailbox UIDs 1269 and 1271; ledger `w-20261128-ac5c`) ran
a Windows serial-port monitor while Icom's programs read the radio through
the same level-converter cable that NewChirp used. The radio identifies as
`29 28 01 00`, "IC-41S 15092011 Icom Aust" (80-channel narrowband
Australian conversion). Evidence (not committed):

| File | SHA-256 | Content |
| --- | --- | --- |
| `cs41ascii.txt` (UIDs 1269, 1271) | `c10361e251efc783…` | CS-41S Rev. 1.3 reading the radio |
| `cs41adj-read.txt` (UID 1271) | `2216cf40ce0b2417…` | CS-41S ADJ Rev. 1.1 reading the radio |
| `cs41adj-modn-modratio.txt` (UID 1271, UTF-16) | `090a61d2d544ef0a…` | ADJ read, then MOD N / MOD ratio slider changes |
| `newchirpascii.txt` (UIDs 1269, 1271) | `4a66a32bec56eeb2…` | NewChirp 1.0.84 identify attempt |
| `cs41files.zip` (UID 1271) | `63e46d9d5458a44f…` | the four files above |

Each capture's single CS-41S or ADJ session was decoded from
`IOCTL_SERIAL_SET_BAUD_RATE`, `SET/CLR_DTR/RTS`, `Write` and `Read`
records. Every frame the PC sends comes back first as a cable echo.

CS-41S read (`cs41ascii.txt`). The port is reopened for each step with RTS
set and DTR cleared:

```text
38400  FE x20 EE EF E8 29 28 00 00 01 32 37 FD   echo only
 9600  FE FE  EE EF E8 29 28 00 00 55 30 30 FD   echo only
38400  (first E8 again)                          echo only
 9600  FE x14 EE EF E0 29 28 00 00 FD            E1 reply after ~300 ms:
       FE FE EF EE E1 29 28 01 00 50 00 "IC-41S 15092011 Icom Aust" ... FD
38400  (first E8 again)                          echo only
 9600  FE FE  EE EF E8 29 28 00 00 55 30 30 FD   echo only
 9600  FE x20 EE EF E8 29 28 00 00 01 30 39 FD   echo only
38400  FE x50 EE EF E2 29 28 00 00 FD            radio sends 408 E4 frames
       (0x0000-0x197F, 16 bytes each) and E5 "Icom Inc.98" in 5.8 s
```

The radio never answers an `E8`. It answers `E0` at 9600, and after the
last `E8` (sent at 9600) it answers `E2` at 38400. That `E8` therefore
switches the radio to 38400, and 48 fill bytes before `E2` is the
high-speed fill count found statically. This session is CS-41S's high-speed
path.

CS-41S ADJ read (`cs41adj-read.txt`). One port open at 9600, RTS **and DTR
set**, no fill and no `E8`:

```text
9600  FE FE EE EF E0 29 28 00 00 FD   E1 reply after ~300 ms
9600  FE FE EE EF E2 29 28 01 00 FD   radio sends 408 E4 frames
      (0x0000-0x197F) and E5 in 22 s, all at 9600
```

ADJ then uses `E8 29 28 01 00 <register> <two hex digits> FD` frames to
read and set alignment values (for example registers `03`, `09`-`14` while
the MOD N and MOD ratio sliders move). So `E8` is the radio's general
setting command, not only a speed switch.

NewChirp 1.0.84 (`newchirpascii.txt`): one 9600 open with RTS and DTR set,
`FE x14 EE EF E0 29 28 00 00 FD`, the cable echo, and nothing more. The log
ends 0.12 s after the port opened. The driver read with a 250 ms timeout,
shorter than the radio's ~300 ms reply delay.

## E8 and clone speed

Resolved 2026-12-06 from the captures above:

- The radio clones at 9600 without any `E8`: the ADJ session reads the full
  clone that way. High speed is optional, and NewChirp stays at 9600.
- NewChirp's read sends no `E8` and has matched CS-41S byte for byte on the
  owner's radio (UID 1383).
- Neither DTR nor the fill decides whether the radio answers: ADJ holds DTR
  high and sends no fill, and the radio answers. The 1.0.84 failure fits the
  250 ms read timeout. Since 1.0.86 the driver clears DTR as CS-41S does and
  waits 1 s (`NEWCHIRP_READ_TIMEOUT`); either change alone may be enough.
- The radio ignores the second model word in requests: CS-41S sends
  `29 28 00 00`, ADJ sends `29 28 01 00`, and both get the clone.

## E8 preamble (EX2928E.exe, 2026-12-17)

Ghidra 12.2 on `EX2928E.exe` (SHA-256 `1b47aae5…`), disassembly of
`FUN_00432f38` at `0x432fac`-`0x4330f2`. It is called as
`FUN_00432f38(session, high_speed, 0, direction)`: identify
(`FUN_004332fc`) passes speed 0 and direction 0, clone-out
(`FUN_00433190`) the user's speed and 0, clone-in (`FUN_00433230`) the
user's speed and 1. The format arguments are the model word `0x2928`, 0,
and two ASCII digits pushed as immediates:

```text
38400  FE x20 EE EF E8 29 28 00 00 01 '2' '7' FD      always
 9600  FE FE  EE EF E8 29 28 00 00 55 '0' d   FD      d = '1' clone-in
normal speed:
38400  FE x20 EE EF E8 29 28 00 00 01 '2' '7' FD      then 9600, 12 FE fill
high speed:
 9600  FE x20 EE EF E8 29 28 00 00 01 '0' '9' FD      then 38400, 48 FE fill
```

Every capture agrees: identify sessions show the normal form with `'0' '0'`,
and the write capture's last three sessions the high-speed form with
`'0' '1'`. The radio answers none of these frames. `01` selects the clone
speed (`'2' '7'` 9600, `'0' '9'` 38400) and `55` the direction. They carry
model word `0000`; the ADJ program's alignment registers use
`29 28 01 00`, and NewChirp never sends that form.

For a write NewChirp sends the normal-speed preamble with `'0' '1'`,
exactly as CS-41S does at normal speed, then E3 at 9600. It waits 0.2 s
after each frame (CS-41S reopens the port for each, about 0.19 s apart in
the captures) and discards the echo. Reads stay without a preamble, as
they work on hardware.

## Clone size

The radio sends `0x0000`-`0x197F` (6,528 bytes, 408 records) and then E5,
in both captures. CHIRP's `icf` reader truncates the image at E5, so the
driver accepts a `0x1980`-byte image from the radio as well as a
`0x7D80`-byte CS-41S file. Before 2026-12-06 it accepted only `0x7D80`, so
even a successful transfer would have ended with "IC-41S image is 6528
bytes; expected 32128". In the owner's CS-41S backup (UID 1159, SHA-256
`d3dc668baa307844…`), all bytes from `0x1980` on are `00`, so CS-41S pads
its files. The radio image places the zone table and 128 channel records
from `0x0240` and the settings signature at `0x0D40`, which
`_find_channel_layout` handles.

## Writing (CS-41S capture, UID 1297)

`cs41WRITE.txt` (UID 1297, received 2026-12-06) is CS-41S Rev. 1.3 writing
the owner's radio, captured 2026-12-05. It holds 12 port sessions: two
identify passes (E8 speed probes, then E0/E1 at 9600) and the write:

```text
38400  FE x20 EE EF E8 29 28 00 00 01 32 37 FD   echo only
 9600  FE FE  EE EF E8 29 28 00 00 55 30 31 FD   echo only ("U01")
 9600  FE x20 EE EF E8 29 28 00 00 01 30 39 FD   echo only
38400  FE x48 EE EF E3 29 28 00 00 FD            radio: FB after ~280 ms
       392 x E4, 0x0100-0x197F, 16 bytes each, ascending, ASCII hex with
       checksum; eight frames, then the radio sends FB (49 groups)
       FE FE EE EF E5 "Icom Inc.88" FD           radio: FE FE EF EE E6 00 FD
```

- **Range:** CS-41S never writes `0x0000`-`0x00FF`. That block differs
  between radios and holds alignment values (the ADJ program edits it), so
  NewChirp never sends it. Reads still cover `0x0000`-`0x197F`.
- **Pacing:** after E3 and after every eighth E4 the PC waits for the
  radio's single `FB` byte. The cable echoes everything; echoed frames never
  contain `FB`, because E4 data is ASCII hex.
- **End frame:** `FEFE EE EF E5 "Icom Inc." %02X FD`, where the two hex
  digits are the low byte of the number of E4 frames in the transfer
  (`FUN_00434f34` state `0x0D` formats the counter `param_4[0x15]`, which
  it increments per E4; `FUN_004366a0` checks the radio's E5 the same
  way). 392 frames written give `88`; the radio's 408-frame clone gives
  `98`, which is why every read ends `Icom Inc.98` even when the data
  differs (UIDs 1269, 1383). So `88` is fixed for this write range, and the
  driver computes it from the frame count.
- **Answers:** after E3 and each group CS-41S reads bytes until `FB`; `FA`
  stops the transfer with an error (states `0x0A`/`0x0C`). The final
  `FE FE EF EE E6 00 FD` means success; anything else is an error (state
  `0x0E`). CS-41S allows 2 s per answer; NewChirp waits 3 s.
- **Speed:** CS-41S wrote at 38400 in the capture because the owner's copy
  is set to high speed. Its normal-speed write is the same transfer at 9600
  after the normal preamble (see "E8 preamble"); NewChirp uses that. If no
  `FB` follows E3, NewChirp stops before sending any data.
- **Header bytes:** CS-41S rebuilds the image from its document, so it
  wrote zeros at `0x0100`-`0x0107` and `0x010A`-`0x010B`, where the radio's
  own clone holds `ICOM Inc` and `29 28`; later reads show the radio's
  values again. `0x0141` and `0x0148`-`0x014A` change with radio use.
  NewChirp writes back what it read (or what a CS-41S file holds).

Replay check (2026-12-17): given the captured data, the driver's E4 and E5
frames equal the capture's 18,049 bytes exactly, and its preamble equals
the capture's identify preamble except for the direction digit, which
matches the write session's `'0' '1'`. The capture and image are private
and not committed.

Writing is enabled as experimental from 2026-12-17. It has not been
confirmed on a radio.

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

Flag `0x40` marks an active channel. Flag `0x20` makes the radio show the
channel's name: three CS-41S backups from one owner set it on every named
channel, simplex or repeater, and on no unnamed one. Until 2026-12-30 it was
taken for a split flag, because the first sample named only its repeaters, so
a NewChirp write hid the names of simplex channels (mailbox UID 1934). A split
channel is simply one whose TX frequency differs from RX. Flag `0x08` is set
on simplex records and clear on repeaters; its meaning is unproven and it is
preserved, so a simplex channel changed to split keeps it. The tone encoding,
radio settings, scan-list membership, and zone-record fields remain
provisional and are preserved without modification.

The supplied sample contains 93 channel records. The CPS help specifies 450
to 520 MHz private-channel operation, 2.5 and 3.125 kHz steps, eight zones,
and eight-character private-channel names.

## Validation limits

Physical evidence so far: the owner's CS-41S backup (UID 1159), the
2026-12-05 serial captures of CS-41S and CS-41S ADJ reading the radio and
of CS-41S writing it (UID 1297), and a NewChirp read that matched a
same-day CS-41S read byte for byte (UID 1383; error-free read on the
Windows update, UID 1466). A NewChirp 1.0.114 write reached the radio and hid
its channel names (UID 1934, see flag `0x20`); a corrected write has not been
tried.

Next steps:

1. Done (UID 1383): NewChirp read equals CS-41S read (0x0000-0x197F).
2. Done (UID 1297, EX2928E.exe): range, pacing, answers, E8 preamble and
   end frame.
3. Write enabled (experimental, 2026-12-17). Change one simplex and one
   split channel, write, power-cycle, and verify both with a readback.
