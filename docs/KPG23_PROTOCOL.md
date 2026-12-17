# Kenwood KPG-23D / KPG-32D protocol notes

Last updated: 2026-12-17 (channel tables, QT/DQT, names, TX off)

## Status

Experimental read-only support exists for the Kenwood TK-350 and TK-359.
The transport and channel record layout were derived from the supplied
official DOS programmers and their sample data. No NewChirp read has yet been
performed on physical hardware.

This document distinguishes verified observations from the KPG-family replay
rule used for block data.

## Artifacts

- KPG-23D 1.01 for TK-250/TK-350.
- KPG-32D 1.00 for TK-259/TK-359.
- `kpg23d.zip`, SHA-256:
  `2407d17f2f8890db3b21bdfe69beb7154444c3ecd5d44dd743c4e9d45d0279af`.
- `kpg32d.zip`, SHA-256:
  `91b828a2d1e032b807ae3bed107426b844833483015a73c7b801f89446c8f37e`.
- KPG-23D `SAMPLE.V1B`, 3,584 bytes, SHA-256:
  `6b61db4739fc1e19d18f47171620bdbb3ced2decb63c4aca9aaa87abb970b981`.
- KPG-32D `SAMPLE.FDT`, 21,503 bytes, SHA-256:
  `0107e63b70d156acabb2873b6ab8ddcbb0e291e94b15b0cff95889ae00ba5189`.

The OEM executables were analyzed statically and run only inside an isolated
FreeDOS/QEMU VM.

## Serial session (TK-350, KPG-23D 1.01) — traced 2026-11-26

Source: `KPG23D.EXE` 1.01 (12/02/1994), SHA-256
`32973eacc6db151f3cfb2fa10591d59653da028d78651776813c529415ba8248`, run in
FreeDOS 1.4 under QEMU 11.1.3 with the `serial_write`, `serial_read` and
`serial_update_parameters` trace events, first with no radio and then with a
simulated radio on the serial socket. Model `TK-350 (160ch)`, band
`UHF 450-470 MHz`, no voice scrambler. The same settings were seen with the
program's default TK-250 file loaded.

UART set-up for every read (COM1, base 0x3F8):

| Register | Value | Meaning |
| --- | --- | --- |
| LCR | `0x87`, then `0x07` | DLAB on; then 8 data bits, no parity, **2 stop bits** |
| DLL/DLM | `0x18`, `0x00` | divisor 24 = **4,800 baud** |
| IER | `0x00` | polled, no interrupts |
| MCR | never written by KPG-23D | see below |

Bytes are sent and received through PC BIOS INT 14h (`int86(0x14)` with
AH=00 init, AH=01 send, AH=02 receive; also AH=81). An IBM-compatible BIOS
writes MCR=03 (DTR+RTS) to send a byte and MCR=01 (DTR only) to receive, so
on a real PC **DTR stays raised and RTS is raised only while sending**.
QEMU's SeaBIOS does not drive MCR in INT 14h, which is why the trace shows no
MCR writes; do not read that as "lines off". The Setup menu only chooses
COM1 or COM2; the speed is fixed.

| Step | Host bytes | Radio response |
| --- | --- | --- |
| Identity | `02` | 6 bytes (simulated `P350S 00`); content is not checked before reading (`P250S 00` read the same way) |
| Acknowledge identity | `06` | `06` |
| Read block | `52 <address:u16be> 80` | `57 <address:u16be> 80` + 128 data bytes, no checksum |
| Acknowledge block | `06` | `06` |

- 28 blocks, `0xF000` to `0xFD80` (0x0E00 bytes), strictly sequential.
- No exit command: the session ends after the last block's `06`/`06`.
- A `5A` (`Z`) reply, with or without data, makes KPG-23D show
  "Check Connection. Retry or Cancel?". It is not part of this protocol.
- Without a radio, one `02` is sent and the error appears after about six
  seconds; Retry repeats the whole set-up and sends `02` again.

Earlier notes (2026-11-13) recorded `9600,N,8,1`, an 8-byte identity, an `E`
exit and a `Z` fill reply. The trace shows those were wrong for KPG-23D: the
9600/8N1 lines are the PC BIOS initialising COM1 at boot, before KPG-23D runs.
NewChirp used 9600 8N1 with DTR/RTS on, so a TK-350 never heard the request.
This matches the 2026-11 reports (ledger 71), where no TK-350 ever answered.

The KPG-32D manual specifies a KPG-8 or KPG-22 cable. It also warns that
automatic entry into PC mode is not reliable: for a failed connection, switch
the radio off, hold `[LMP]` and `[CALL]` while switching it on, and wait for
`-PC-` on the display before starting the read.

## Serial session (TK-359, KPG-32D 1.00) — traced 2026-11-26

Source: `KPG32D.EXE` 1.00 (07/09/1996), SHA-256
`5c1014f201b0dbb8887a4789cd6380878482c7bca109db9695f4fe570283e7fa`, same
QEMU method, model `TK-359`, band `UHF 450-470 MHz`, run to "Done Reading
The Radio Data" against a simulated radio. Protocol constants sit at
DS:0x32CA: `PROGRAM`, `02`, `S`, `X`, `15`, `06`, `80`, `E`, then the
INT 14h init byte `E7` (9600 baud, no parity, 2 stop bits, 8 bits).

- UART: 9600 baud, **8N2** (LCR `0x07`, divisor 12).
- Lines: INT 14h send/receive as above (DTR raised, RTS only while
  sending). KPG-32D also writes MCR itself: `(MCR & ~DTR) | RTS` on COM1 and
  COM2 once before the session, and MCR=`01` (DTR only) after every byte.

| Step | Host bytes | Radio response |
| --- | --- | --- |
| Wake | `PROGRAM` | `06` |
| Identity | `02` | 8 bytes, checked back to front (0x15F1F): byte 7 `P`, 6 `0`, 5 `2`/`3` (TK-259/TK-359), 4 `5`, 3 `9`, 2 `1`/`2` (band), 1 `81`, byte 0 not checked. A mismatch is answered `15` and "Check Radio Type". |
| Acknowledge identity | `06` | `06` |
| Read block | `53 03 <high+0xAC> <low> 80` (24-bit address 0x03AC00 + offset, no carry into the top byte) | `58 03 <high+0xAC> <low> 80` + 128 data bytes + sum8 of the data |
| Fill reply | (same request) | `5A 03 <high+0xAC> <low> 80` + **one** fill byte, no checksum; the whole block is that value (0x16468, `Z` at DS:0x32DF). Real TK-359s send it for blank blocks (owner reports 2026-11-26: `5a 03 ac 00 80`, then `ff`). |
| Acknowledge block | `06` (bad checksum: `15`, radio `06`, retry up to 3) | `06` |
| Leave | `45` (`E`) | `06` |

The block list is data-driven: KPG-32D always reads 0x0000-0x03FF and
0x0500-0x06FF, then 3 bytes at 0x3232, then the channel areas those bytes
select, 0x3200-0x33FF, 0x3400 and 0x5380. It never reads 0x0400-0x04FF.
With all-`FF` data it requested every block up to and past 0x5400.
NewChirp reads every 0x80 block from 0x0000 to 0x53FF except 0x0400-0x04FF,
a superset of the CPS reads; radio offsets equal `.FDT` file offsets (the
served `SAMPLE.FDT` decoded to the same channels in KPG-32D).

`SAMPLE.FDT` is a **TK-259 (VHF 150-174 MHz)** codeplug: KPG-32D shows
channels 1-3 at 150.000, 151.000 and 152.000 MHz. The TK-359 (UHF) channel
decoding in NewChirp was derived from it and is not yet validated against a
UHF image.

Earlier notes (2026-11-13) had the TK-359 on the TK-350 protocol (9600 8N1,
bare `02`, `R`/`W` blocks from 0xF000). That was wrong; a TK-359 would not
have answered.

## Write sessions — traced 2026-11-26

Same QEMU method as the reads, with "Program > Write to radio" against a
simulated radio that logs every byte. Each CPS wrote the loaded test file
(`sample.u1f`, `uhf359.fdt`) and ended with "Done Writing The PC Data.";
the simulated memory afterwards was byte-identical to the file.

### TK-350 (KPG-23D 1.01)

| Step | Host bytes | Radio response |
| --- | --- | --- |
| Identity | `02` | 6 bytes. **Checked on write** (not on read): it must equal the file's model/band record at 0x0D00 (`P3501 01`); `P350S 00` or a different band (`P3504 01`) gives "Model Type is wrong. Overwrite ?" (the user can override). |
| Acknowledge | `06` | `06` |
| Write block | `57 <address:u16be> 80` + 128 bytes, no checksum | `06`; anything else (e.g. `15`) aborts with "Check Connection", no per-block retry |

- 26 blocks, ascending: 0xF000-0xFB80 and 0xFD00-0xFD80. **0xFC00-0xFCFF is
  never written** (read, but never written: likely factory alignment).
- No host `06` after a block's `06`, no exit command; the next frame
  follows the radio's `06` within ~5 ms.

### TK-359 (KPG-32D 1.00)

| Step | Host bytes | Radio response |
| --- | --- | --- |
| Wake / identity / ack | `PROGRAM`, `02`, `06` | `06`, 8-byte identity (checked as on read), `06` |
| Uniform block | `5A 03 <hi+AC> <lo> 80 <fill>` (`Z`, 0x168a9) | `06` |
| Data block | `58 03 <hi+AC> <lo> 80` + 128 bytes + sum8 (`X`, 0x168ae) | `06`, then host sends `03` (DS:0x32DE, commit) and the radio answers `06` |
| Leave | `45` (`E`, DS:0x32D8) | `06` |

Block order (top-level routine 0x16542): 0x0000-0x03FF (all `FF` here, sent
as `Z`), skip 0x0400-0x04FF, 0x0500-0x06FF, then from 0x0700 the
signalling sections at 0x0700, 0x1200 and 0x2200 sized by their entry
counts (0x16634), then 0x3200-0x33FF, then only the channel blocks that
cover the used channel range (0x16782: four 32-byte channels per 0x80
block, range from two bytes of the CPS's channel table), then 0x5380, then
`E`. For `uhf359.fdt` that was 23 frames (10 `Z`, 13 `X` with 13 commits):
0x0000-0x0380, 0x0500-0x0700, 0x1200, 0x2200-0x2300, 0x3200-0x3380, 0x3400,
0x5380.

### Write policy for NewChirp (implemented 2026-11-26, still gated)

- TK-350: refuse unless the radio's identity equals the image's 0x0D00
  record; write the same 26 blocks in the same order; never 0xFC00-0xFCFF.
- TK-359: write only blocks inside the CPS's writable set that differ from
  the image just read from the radio, as `Z` when uniform and `X` + commit
  otherwise; never 0x0400-0x04FF.
- TK-359 reads now store the image as read (`newchirp_kpg32_baseline`) and
  the 128th byte of the last block (`newchirp_kpg32_tail`, which the
  0x53FF-byte image cannot hold) in the image metadata; a write without
  them is refused.
- Channel edits (2026-11-26): existing channels only. TK-350: RX/TX in
  6.25 or 5 kHz steps, TX off as word `FFFF` (KPG-23D's empty Transmit
  column), 4-character names. TK-359: RX/TX frequencies only. Every encode
  must decode back to the same value. Since 2026-12-17 both radios also
  add, delete and rename channels, turn TX off and set QT/DQT tones as
  traced in "Channel tables, QT/DQT, names and TX off" below.
- TK-350 writing is enabled (2026-11-26) after the owner's read matched his
  channel plan; it graduates after one controlled write/read-back. The
  write waits for the identity `06` (as KPG-23D does) so a late reply cannot
  shift the block acknowledgements.
- TK-359 writing is enabled (2026-12-01) for a controlled owner test: the
  owner confirmed channels with TX flag 0x00 and 0x80 both transmit, so the
  flag does not mean TX off. The Web Programmer runs the same session and
  compares with the image last read from the radio in the page (never an
  imported file); it refuses a change to the partial last block 0x5380
  because the 0x53FF-byte image cannot hold its last byte.

## Memory size and records

Checked 2026-11-26 by saving files from the OEM programmers in QEMU with
known frequencies typed in (kept as evidence, SHA-256 below), and by loading
the CPS's own sample files.

| File | Made with | SHA-256 |
| --- | --- | --- |
| `sample.u1f` | KPG-23D, TK-350 160ch, 450-470 MHz, RX 460.0125 / 462.5625 | `6c0c8bcf21297cf84925580085251d8649a981f2082ad6bab4844310443001b4` |
| `sample.u4f` | KPG-23D, TK-350 160ch, 400-430 MHz, default test frequencies | `377e8389aa852648e273318d3826c29d3805dc4dbefd5bbac14c0168b964c04a` |
| `uhf359.fdt` | KPG-32D, TK-359, 450-470 MHz, 460.0125/465.000 and 455.500 | `5129af7f5b2bc8cdd7c804a04d4c0768182961a235b727764360bb67623a9dd4` |

### TK-350 (KPG-23D)

- Image: `0x0E00` bytes (radio 0xF000-0xFDFF = file offsets 0-0xDFF).
- 160 channel records of 16 bytes from offset 0; name: four ASCII bytes at
  record offset `0x08` (KPG-23D pads with spaces on both sides, e.g. `  1 `).
- Erased slot: RX/TX words `FFFF` (option byte 13 stays `E0`).
- Option byte 12 (KPG-23D 1.01, options toggled and saved in QEMU
  2026-11-27): `FF` default; Power Med clears bit 6; Busy lockout Yes
  clears bit 4; Shift Yes clears bit 5. Signal DTMF clears bit 15 of the
  decode QT word. Scan Del is a bitmap near `0x0D40` (ch1 = bit 0 of
  `0x0D40`), not in the record.
- Option byte 13, step size: bit 5 set = RX word counts 6.25 kHz steps,
  clear = 5 kHz; bit 6 the same for TX; bit 7 always set. Records loaded
  into KPG-23D show RX `535A` as 460.0125 (bit set) / 377.020 (clear) and
  TX `6940` as 450.000 / 360.000, so the 5 kHz anchors at 450 MHz are RX
  `8C5E` and TX `AF90`. An owner's TK-350 had channel 114 at `80`
  (428.310 / 435.910); NewChirp 1.0.76 wrote 6.25 kHz words into it and the
  radio received/transmitted on 353.020 / 344.010 instead of 430.0125.
- QT tones: little-endian words at record `+4` (Decode, receive) and `+6`
  (Encode, transmit). Bits 15-14 set = CTCSS, bits 13-0 = Hz x 10
  (`e8 c3` 100.0, `55 c4` 110.9, `07 c7` 179.9 in the KPG-23D samples);
  `FFFF` = none. DQT: see "Channel tables, QT/DQT, names and TX off"
  below (traced 2026-12-17).
- Model/band record at `0x0D00`: `P350` + band digit — `1` 450-470, `2`
  470-490, `3` 490-520, `4` 400-430 MHz (TK-250 files carry `P250`).
- Test frequencies (Edit > Test frequency): six RX/TX word pairs at
  `0x0B00`, 16-byte stride.
- The `.V1B` samples shipped with KPG-23D (`SAMPLE`, `KPG23D`, `POLICPLU`,
  `VARFF`, `KGRUDAI`) are TK-250 VHF files: TX word × 5 kHz or × 6.25 kHz,
  RX = TX + 45.05 MHz. They do not use the UHF anchors below.

Each channel begins with a 16-bit RX word and 16-bit TX word:

```text
rx_word = u16le(record[0:2])
tx_word = u16le(record[2:4])
```

With byte 13 bits 5/6 set, the words encode frequency in 6.25 kHz steps, the same for every UHF band
(450-470 and 400-430 MHz files both decode with these anchors):

```text
RX steps = signed16(rx_word - 0x4D18)
TX steps = signed16(tx_word - 0x6940)
frequency = 450000000 + steps * 6250
```

With the bit clear (5 kHz): `steps = signed16(word - 0x8C5E)` (RX) or
`signed16(word - 0xAF90)` (TX), `frequency = 450000000 + steps * 5000`.

KPG-23D-saved values:

| Source | Frequency | Word |
| --- | --- | --- |
| u1f ch1 RX | 460.0125 MHz | `535A` |
| u1f ch2 RX | 462.5625 MHz | `54F2` |
| u1f test 2 | RX 450.1 / TX 450.0 | `4D28` / `6940` |
| u1f test 3 | RX 469.975 / TX 469.9875 | `5994` / `75BE` |
| u4f test 1 | RX 418.1 / TX 418.0 | `3928` / `5540` |
| u4f test 2 | RX 406.1 / TX 406.0 | `31A8` / `4DC0` |

### TK-359 (KPG-32D)

- Image: `0x53FF` bytes; radio offsets equal `.FDT` file offsets.
- Identity copy at `0x0500` (`00 81 31 39 35 33 30 50`; byte 2 is the band,
  `1` 450-470, `2` 406-430 MHz).
- 250 channel records of 32 bytes from `0x3400` (offset 0 is unused `FF`).
- Record: `+02` RX flag, `+03..04` RX step count (big-endian), `+08..09` TX
  step count (big-endian), `+0A` TX flag, `+11..14` name, 4 bytes stored
  last character first (a real radio holds "OPEN" as `NEPO`).
- Counts are 6.25 kHz steps. RX flag bit 0: step-count bit 16. Flag bit 7
  is not a step-size bit (corrected 2026-11-28): two owners' radios
  (mailbox UIDs 1054, 1093) store words with bit 7 clear that only decode in
  band at 6.25 kHz, including KPG test pairs RX 460.100 / TX 460.000,
  450.100 / 450.000 and 469.900 / 470.000; flags seen are RX `EF`, `FF`,
  `6F` and TX `80`, `40`, `00`. Their meaning is unknown, so writes keep
  them. The 5 kHz encoding (if any) is not traced; NewChirp refuses TK-359
  frequencies that are not 6.25 kHz multiples.
  For TX, NewChirp sets bit 16 when the count would decode below 300 MHz
  (true for every TK-359 frequency except 406-409.6 MHz at 6.25 kHz).
- Erased slot: `FF FF FF` at `+02`.
- Test frequencies: 3-byte flag + big-endian count entries at `0x3300`
  (`81 1F 90` = 460.100 MHz).

| Source | Bytes | Frequency |
| --- | --- | --- |
| uhf359 ch1 RX | `EF 1F 82` | 460.0125 MHz |
| uhf359 ch1 TX | `22 A0`, flag `80` | 465.000 MHz |
| uhf359 ch2 RX/TX | `EF 1C B0` / `1C B0 80` | 455.500 MHz |
| SAMPLE.FDT ch1 (TK-259) | `EC 5D C0` | 150.000 MHz |

The remaining record bytes contain signalling and channel options. They are
preserved but not exposed until their UI labels and bit meanings are traced.

## Channel tables, QT/DQT, names and TX off (traced 2026-12-17)

Ledger items `w-20261127-dc5d` (TK-350 DQT), `w-20261127-75b5` (TK-350 add
channels) and `w-20261217-8241` (TK-359 rename, TX off, add/delete).

Method: same QEMU set-up as above (FreeDOS 1.4 floppy edition,
`FD14-FloppyEdition.zip` SHA-256
`45b1fa7c52dd996c3bfa5e352ffcd410781b952a6ad629f15a4c9ec4bbaefc5a`, from
the official FreeDOS distribution), KPG23D.EXE 1.01 and KPG32D.EXE 1.00
with the hashes above. Known values were typed into the programmers, the
file was saved after each step, and consecutive files were diffed. This is
OEM-file evidence: it shows what the programmers store, not yet what a
radio does with it. The files made from Kenwood's samples are in
`docs/evidence/kpg/` and the driver tests replay every step byte for byte.
Steps made on an owner's TK-359 file (mailbox UID 1093) are recorded below
by their bytes; that file stays out of Git.

### TK-350 (KPG-23D 1.01)

| File (`docs/evidence/kpg/`) | Step | SHA-256 |
| --- | --- | --- |
| `kpg23d_t1_dqt.u1f` | `sample.u1f`, ch1 TX 460.0125, Decode D023N, Encode D023I; ch2 TX 462.5625, D754N / D754I | `b27a5f67311154c711fbe1dc50c5c242758599f91ee6d244a22c4c90acf1d881` |
| `kpg23d_t2_add.u1f` | ch1 Signal DTMF; ch3 added 461.000 simplex D411N / D411I "AB12"; group 2 ch4 (ch20) added 462.000 / 467.000 "G2C4" | `5b0f0091e5a1d085b950718606041c0823fc4a7ab68494ab31c5abc2480bf42c` |
| `kpg23d_t3_del.u1f` | ch20 deleted (RX field cleared) | `9a3ed344161a9a50438144bf7aa124f7b8046b3b451e399b0bf606b692c82123` |
| `kpg23d_t4_add5k.u1f` | ch4 added 461.005 simplex (5 kHz only) | `3a2caad213a9cb9bb45296b5b4da6d9dfd4783f17f599ec5453da552b7d6eb36` |
| `kpg23d_t5_del5k.u1f` | ch4 deleted | `fab44ca9c94c1dda025c77c3b50163fb47b3fa9580d21d9406155f4bb048efaa` |
| `kpg23d_t6_basic.usb` | Model changed to TK-350 (32ch), band Sp tune; ch16 449.100 and ch17 449.200 added | `6c9f8e3848a7c18be01d6d768f56074457737fa8bd52af9aa028d3698b4f0981` |
| `kpg23d_t7_scn_2tone.usb` | ch2 Scn Del, Signal 2ToneA | `f32ad55001e70d1f63d00b934268782598cac64a559bf0edac43a6f7adc98a5d` |
| `kpg23d_t8_g3c12.u1f` | from t5: group 3 ch12 (ch44) added 463.500 | `52d41e7ca675b703b2f551dd01539e37e44c361c8217b75e611c0c9ee4969975` |

QT/DQT words (little-endian at record `+4` Decode and `+6` Encode):

- QT: bits 15-13 `110`, bits 12-0 Hz x 10 (`e8 c3` = 100.0 Hz).
- DQT: bits 15-12 `1110`; bits 11-0 hold the 12 bits `1 0 0 c8 ... c0`
  (the code's three octal digits as 9 bits) **in reverse bit order**;
  Inverse is the 12-bit complement. Saved values: D023N `81 ec`, D023I
  `7e e3`, D754N `79 e3`, D754I `86 ec`, D411N `09 e9`, D411I `f6 e6`.
- `FF FF` = none. KPG-23D asks for a TX frequency before it accepts an
  Encode value, so TX-off channels have no Encode.
- Bit 15 of the **Decode** word is the Signal option, not part of the tone:
  Signal DTMF changed ch1's Decode from `81 ec` to `81 6c`; Signal 2ToneA
  clears it and also bit 2 of option byte 12 (`ff` -> `fb`). "No tone with
  signalling" is `ff 7f` (the radios' own test-channel table holds it).
  NewChirp decodes the tone with bit 15 forced on and keeps the bit when it
  rewrites the word.

Channel tables:

- Model record `0x0D00`: `P350` + band + type. Band `S` is "Sp tune",
  UHF 327-550 MHz (the owner's radios are `P350S`). Type byte `0x0D05`:
  `00` = Basic 32ch, `01` = Full 160ch. A Basic radio uses channels 1-32;
  a Full radio has 10 groups of 16 (KPG-23D numbers channels 1-16 within
  each group; NewChirp numbers them 1-160, group-major, as before).
- There is no channel count. A channel exists when its RX word is not
  `FFFF`. KPG-23D's erased record is `FF`*13, `E0`, `FF FF` (also after
  deleting a 5 kHz channel whose byte 13 was `80`).
- Scan bitmap `0x0D40` (20 bytes): channel n is bit `(n-1) % 8` of byte
  `0x0D40 + (n-1) // 8`; set = Scn Del. A new channel gets Scn Add (bit
  cleared); deleting a channel leaves its bit as it was.
- Group bitmap `0x0D60`-`0x0D61` (Full 160ch only): group g is bit
  `(g-1) % 8` of `0x0D60 + (g-1) // 8`; set = Group Del. Adding a channel
  to an empty Del group sets it to Add; deleting a group's last channel
  sets it to Del. Basic files keep `0x0D60` at `FF`.
- New channel: byte 12 `FF` (Pwr Hi, Busy No, Shift No), byte 13 `E0` or
  the step bits the frequencies need (6.25 kHz preferred when both fit, as
  KPG-23D stored 461.000), default name = the channel number within its
  group right-aligned in three places plus a space (`"  4 "`, `" 12 "`).
- No other byte changed in any step, so adding ch121 on the owner's 120-ch
  Full radio (group 8 already Add) or ch16-32 on his 15-channel Basic radio
  touches only that record and its Scan bit.

### TK-359 (KPG-32D 1.00)

| File | Step | SHA-256 |
| --- | --- | --- |
| `kpg32d_a1_edit.fdt` (in Git) | `uhf359.fdt`; ch1 Decode D754N, Encode 100.0, name ABCD; ch2 TX deleted, Decode D754I; ch3 added 462.000 / 467.000, Decode 100.0, Encode D023N | `b889e9969651c03628d1d61415958ebeadc1d47d18deba0aeac3e38b8f19d186` |
| `kpg32d_a2_gap.fdt` (in Git) | ch3 renamed XY; ch6 added 463.000 (ch4-5 left empty) | `1b8c6aed702c8e1d1f1f219d8a1f22c596f0204da0624b271b298eae30108fc0` |
| `kpg32d_a8_ch12_108.fdt` (in Git) | from a1: ch12 463.500 and ch108 464.000 added | `a4c700b370de417d19e5040aae58aaf88388c0544f662da67794298f1567edcb` |
| owner file, re-saved unchanged (local) | owner's TK-359 (UID 1093) loaded and saved | `a547e053510ca919ec92f601fe97d786754283f563dd3802d3c9a899c1bd4317` (identical to the input) |
| owner file, ch10 TX edited (local) | ch10 TX 458.5625 | `e5271d96b160e41ca44f9d5512a1ad63c14a4c6467a4a5d0d3c2ec6a5fd00385` |
| owner file, ch1 TX deleted (local) | | `46b38bc5443e982caf17feef4e9293e3f5209d30b5546aa31e235f5e8d13558b` |
| owner file, ch1 deleted (local) | | `7be06994a92fc825d9e4bedcbb2d9cc5b78b87436f7ffd5825340c0cf4ddcb97` |
| owner file, ch2 tones cleared (local) | | `a9b43fd61cd75a3ab7c117ea3b3b52fb8d54e166add290851c186bab565be0b0` |

KPG-32D also displays the owner's file (UID 1093) with CH25/CH31/CH36 at
118.8 Hz, CH05 151.4, CH06 210.7, CH07 D023N and CH08 D023I, which agrees
with the decode below.

Tones (big-endian words; record `+0` Decode, `+6` Encode):

- Types in record `+5`: bits 1-0 Decode, bits 3-2 Encode; `00` none,
  `01` QT, `10` DQT (`f6` = Decode DQT + Encode QT; `f9` the reverse). The
  upper nibble is kept.
- QT word: Hz x 10 (`03 e8` = 100.0, `04 a4` = 118.8).
- DQT word: `0x0800` | the octal code as 9 bits, bit 15 set for Inverse
  (`09 ec` D754N, `89 ec` D754I, `08 13` D023N, `88 13` D023I). This is
  not the TK-350 encoding.
- A cleared tone becomes `(old & 0x7000) | 0x8FFF` (`04 a4` -> `8f ff`);
  a word that was never set stays `FF FF`.

TX off (KPG-32D clears the Transmit field):

- TX count `+8..9` = `FF FF`; RX flag bit 3 cleared (`ef` -> `e7`); Encode
  type bits cleared; Encode word `(old & 0x7000) | 0x0FFF` (`ff ff` ->
  `7f ff`, `04 a4` -> `0f ff`); TX flag `+0x0A` unchanged. Every channel on
  both owners' radios has RX flag bit 3 set, and all of them transmit.

Names: 4 characters at `+0x11..+0x14`, first character at `+0x14`; a
shorter name is padded with `FF` in front (`XY` -> `ff ff 59 58`). A new
channel's default name is the number followed by a space, right-aligned in
three places (`" 3 "`, `"12 "`, `"108 "`). The owner's radios also hold
text at `+0x0C..+0x10` (for example `RP1-1`, `TONE2`), which KPG-32D 1.00
does not show; NewChirp keeps it.

Channels in use: `0x050C` = lowest and `0x050D` = highest channel number
in use (uhf359: `01 02`; after adding ch3 `01 03`; after adding ch6 with
4-5 empty `01 06`; after deleting ch1 of the owner file `02 15`). Gaps are
allowed. KPG-32D recomputes both bytes whenever a channel is edited, added
or deleted, but not on load/save (the owner file re-saved unchanged keeps
`01 03`). The radio uses only channels up to `0x050D`: the second owner's
radio (UID 1093) holds 20 channels but `0x050D` = 3, and the owner sees
only CH25/CH31/CH36 (ledger, UID 1237). This byte is also the "used channel
range" KPG-32D's write routine (0x16782) reads.

New channel record (KPG-32D): Decode word, RX flag `e6` | bit 3 (TX on) |
bit 0 (step bit 16), RX count, `f0` | tone types, Encode word, TX count,
TX flag `80`, `1f`, `FF`*5, name, `01`, `FF`*10. Deleted record: `FF`*5,
`f3 7f`, `FF`*25 (the owner's radio already had one at channel 4).

### Driver policy from these traces

- TK-350: QT and DQT, Normal and Inverse, Decode and Encode independently
  (CHIRP Tone/TSQL/DTCS/Cross); Signal bit kept. Add channels in empty
  slots up to the model's 32 or 160, delete channels (never the last one),
  Scn Del as CHIRP Skip, group bits maintained as KPG-23D does. Frequencies
  that change must be in the band (Sp tune 327-550 MHz, otherwise
  400-520 MHz as before); values already in the radio stay editable.
- TK-359: QT/DQT as above, rename (4 characters), TX off and back on, add
  and delete channels (never the last one), `0x050C`/`0x050D` recomputed
  when a record changes. An unchanged write-back leaves the image
  byte-identical, so it still sends nothing. Because KPG-32D recomputes the
  range on any edit, the first real edit of the UID 1093 radio raises
  `0x050D` from 3 to 21 and makes its channels 5-21 usable on the radio,
  exactly as an edit in KPG-32D would.
- 5 kHz TK-359 frequencies stay refused (encoding not traced).

## Driver policy

- Read and retain the complete image.
- Decode RX/TX frequency and name records as laid out above.
- Preserve all option bytes.
- Show every channel in any UHF band; treat only erased slots, or values
  decoding outside 300-600 MHz, as blank. (Before 2026-11-26 the TK-350
  hid everything outside 450-470 MHz, and the TK-359 read 16-byte records
  from offset 0, which is unused.)
- Write only as described under "Write policy for NewChirp" above.

## Remaining work

1. Capture one complete KPG-23D read from a TK-350.
2. Capture one complete KPG-32D read from a TK-359.
3. Confirm the three response header bytes and final partial-block handling.
4. Compare all decoded channels with the OEM CPS.
5. Trace power, signalling, scan, and option fields.
6. Validate write ranges and response behavior before enabling any upload.
