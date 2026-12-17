# KSUN UV-K60 Plus / MH-580 protocol notes

Last updated: 2026-12-17

## Status

The KSUN UV-K60 Plus uses a separate `0x2A00`-byte image and must not use the
existing UV-K5 compatibility alias. `drivers/newchirp_uvk60plus.py` reads the
radio and, since 2026-12-17, writes channels experimentally. The write path
was traced statically from MH-580 and replayed offline. It has **not** been
run against a radio yet.

The radio label supplied by the reporter identifies:

```text
Brand: KSUN
Type: X-TFSI V5: UV60dplus
Serial: 26UV60DPLUS00798
```

## Artifacts

- OEM CPS: `MH-580` version 0.2, dated 2025-10-24 (`ver0.2`, `2025.10.24`
  strings at VA `0x463cba`/`0x463cd6`). Sent by the owner (mailbox UID 661),
  archived as `~/Downloads/KSUN-MH-580-v0.2.zip`.
- CPS ZIP SHA-256:
  `790507b60b875259a1a2ba665ca39f5be31793870722706494123ddd7e8b2ac9`
- Extracted `MH-580.exe` SHA-256 (32-bit MFC, statically linked, no .NET):
  `b241af593ba2b327a0b155bd287813df37becaa275294bae5ca77b5c3a19e79f`
- `config.ini` SHA-256:
  `0fdd5d68d42068990b8faace612fb44d5497277293dd7bf4eb5417c9520782cb`
- Supplied OEM image (UID 667) SHA-256:
  `08ae6361a20c5cfa15612fbeeea6f6f5e8f62834e4165dc671e062e88af1ffbb`
- Same-state pair (UID 878): NewChirp read
  `197dd91a1d1893f593590b48376975460a1aa6abf5e8caf8681fd79bc7dcb8ea`,
  MH-580 file
  `0f99b996e3f5221a533f3b2ba6ba89bfe902b87e2a67e9a3dbe67b65a1352fa1`
- Later NewChirp read (UID 1431, 83 channels):
  `34d6d65e7e5a55c94767c0a8cdcb63e932d05b8606310a4ff182591be587aa57`
- Supplied NewChirp CSV SHA-256:
  `6ed0874d22dc8a5fe020f687966dd56a05814025c9ce0f3fc9bb3d4ad70c807b`
- Supplied user module SHA-256 (reviewed, never executed):
  `1b7c8927b90843f4f6cd17bc9da5465a7cf74d350022195400b288dac266d6d0`

The 2026-12-17 analysis used Ghidra 12.2 headless decompilation and
`objdump` disassembly of `MH-580.exe`; nothing from the package was run.

## Serial session

MH-580 drives the port from one per-byte receive state machine,
`FUN_00415ce0`, fed by its serial thread. `FUN_0040e830` queues each host
frame. Port settings: 38,400 baud (`0x9600` passed to `FUN_0040d0e0`), 8N1.

| Step | Host sends | Radio replies | MH-580 rule (state in `0x46e174`) |
| --- | --- | --- | --- |
| Entry | `50 7B 4F 4A 49 7D 45` (`P{OJI}E`) | `06` | State 0: one byte; `06` sends `02` |
| Identity | `02` | 8 bytes `P311 ?? ?? ?? FF` | State 1: bytes 0-3 `P311` and byte 7 `FF`, then sends `06` |
| Identity ack | `06` | `06` | State 2: one byte `06` |
| Password read | `52 1B 40 20` | 37 bytes (as a read) | First request of **both** read and write |
| Read block | `52 <addr:u16be> 20` | `57 <addr:u16be> 20 <32 data> <sum>` | State `0x1F`: 37 bytes, first byte `W` |
| Write block | `57 <addr:u16be> 20 <32 data> <sum>` | `06` | State 2: waits for `06` |
| End | `45` (`E`) | none | Sent after the last block |

`<sum>` is the low byte of the sum of the 32 data bytes, in both directions
(write: loop at VA `0x416209`-`0x41629c`; reads: observed in every replayed
reply). MH-580 does not verify the read checksum or the echoed address; it
stores the 32 bytes whenever byte 0 is `W`. NewChirp verifies both and
retries a read block up to three times.

### Address order (read and write)

`0x0000`, `0x0020`, ... `0x1F20`, then `0x2000` ... `0x29E0` (`FUN_00416300`
and the write branch both jump from 8000 = `0x1F40` to `0x2000`; the loop
ends at `0x2A00`). The range `0x1F40-0x1FFF` is never read or written. The
write is always the whole image: MH-580 has no partial or channel-only write
(a dormant start address `0x1CE0` exists behind a flag that nothing sets).

### Password block

Before the first data block, both the read (`FUN_00412310`, VA `0x416090`)
and the write (`FUN_00412440`, VA `0x416156`) request block `0x1B40`.
`FUN_00410430` treats its first six bytes as a password: if any byte is in
`0x30-0x7A`, the transfer continues only when the bytes equal the password
typed in MH-580 (or the master `W5880\xFF`); otherwise "Password Error !".
All three owner samples hold `00 x6`, i.e. no password. NewChirp performs the
same `0x1B40` read before writing and refuses to write unless the radio's six
bytes equal the image's (a read of the same radio guarantees this). An
optional MH-580 checkbox copies a new password into `0x1B40` before writing;
NewChirp never changes it.

In write mode MH-580 processes the password reply at 36 bytes and lets the
37th (checksum) byte fall into the next ACK wait, where it is discarded unless
it happens to be `06`. NewChirp reads all 37 bytes before the first `W`, so
the radio sees the same command sequence without that race.

### Timing and retries

A 1 ms `SetTimer(hwnd, 1, 1, NULL)` (dialog init `FUN_0040f4f0`, VA
`0x40f63f`; Windows rounds it to its ~10-16 ms tick) drives the handler at VA `0x412060`. The
counter at `0x46e1b0` is cleared by each accepted reply. After 80 ticks
without one:

- in state 0 (waiting for the entry ACK) MH-580 resends `P{OJI}E`, at most
  five more times;
- in any other state it aborts with "Check the connections are correct"
  and closes the port **without** sending `E`.

A write block is never retried. There is no delay between blocks: the next
`W` is queued as soon as the `06` arrives. NewChirp mirrors this: five entry
attempts, a 2 s wait for each ACK, any reply other than `06` or a timeout ends
the session without `E`, and no block is resent. After a completed write it
sends `E` and waits 1 s, as after a read.

## CPS buffer and file format

MH-580 keeps the image in a buffer with 32-byte rows holding 16 image bytes
each (`addr -> buf[(addr >> 4) * 32 + (addr & 15)]`). File load
(`FUN_004126a0`) copies a flat `0x2A00`-byte file into it, so MH-580 `.txt`
files are raw images. On a read, block `0x1F20` is stored in the row for
`0x1FE0` (the address counter has already jumped to `0x2000`), so MH-580
writes back stale buffer contents (zeros) at `0x1F20-0x1F3F`. All owner
samples hold zeros there, so a write of NewChirp's read sends the same bytes.

## Image layout

Traced from the channel grid (`FUN_00413f40`, mode 2, 14 columns, 199
rows), the cell editor (`FUN_00411210`) and the map helper (`FUN_00411f50`).

| Range | Content |
| --- | --- |
| `0x0010 + (n-1)*16` | Channel n record, n = 1-199 (`0x0010-0x0C7F`) |
| `0x0D40 + (n-1)*8` | Channel n name, 8 bytes, NUL padded; `FF` x8 for a new channel |
| `0x1A00-0x1A0F`, `0x1A10-0x1A18` | In-use map, bit n-1 (LSB first) for channels 1-128, then 129-199 |
| `0x1A20-0x1A2F`, `0x1A30-0x1A38` | Scan-add map, same bit order |
| `0x1B40-0x1B45` | Programming password (see above) |
| `0x14F0`, `0x1560` | Small 16-byte-record tables for MH-580's other two grids (not exposed) |
| `0x2000-0x29FF` | Radio-side default label table (`频道001` ... in GBK, 16 bytes each). MH-580 never edits it |

The earlier driver read names from `0x2000`, which only ever shows the
radio's default labels. The owner's same-state files confirm the `0x0D40`
table: channel 2 `GB3DI`, 3 `GB7NT`, 5 `GB3UB`, ..., matching his CSV.

### Channel record (16 bytes)

| Bytes | Field |
| --- | --- |
| 0-3 | RX frequency, 8 BCD digits byte-reversed, units of 10 Hz |
| 4-7 | TX frequency, same encoding; `FF FF FF FF` reads as receive-only |
| 8-9 | RX tone ("QT/DQT Dec"), 10-11 TX tone ("QT/DQT Enc") |
| 12 | Unused by MH-580 (always `00`) |
| 13 | bit 2 Busy Lock; bit 4 "SPEC"; bits 6-7 PTT ID (0 OFF, 1 BOT, 2 EOT, 3 BOTH) |
| 14 | bits 4-5 power (`0x20` High, `0x10` Mid, `0x00` Low); bit 3 Narrow; bit 6 "SPEC QT/DQT"; bit 7 Scramble |
| 15 | Not edited by MH-580. Radio-created records hold the channel index; MH-580-created records hold `00` |

Tone pair encoding (`FUN_004107a0` decode, `FUN_00411210` encode), bytes
`(low, high)`:

- `high = FF`: no tone.
- `high` bit 7 clear: CTCSS, four BCD digits of tenths of a hertz,
  byte-reversed (88.5 Hz -> `85 08`). MH-580 offers 50 tones and accepts typed
  values from 28.0 to 260.0 Hz.
- `high` bit 7 set: DCS. `high & 0x3F` is the first octal digit, `low` the
  last two as BCD, `high` bit 6 marks inverted (D023N -> `23 80`,
  D754I -> `54 C7`). MH-580's list is CHIRP's 104 codes plus 645.

Editing "QT/DQT Dec" in MH-580 also copies it to "QT/DQT Enc" (a UI
convenience); the radio stores them independently.

Frequency limits in the channel grid (`FUN_00414c00`): 50-76 MHz and
108-530 MHz for both RX and TX. Entering 0 deletes the channel, so MH-580
cannot create a receive-only (`FF` TX) channel.

### MH-580 channel operations

- **New channel** (frequency typed into an empty row): TX = RX, tones
  `FF FF FF FF`, bytes 12-15 `00 00 20 00` (High, Wide, options off), name
  `FF` x8, in-use and scan bits set.
- **Delete** (`FUN_00415710`): record `FF` x16, in-use and scan bits cleared;
  the name is left as it was.
- **Display normalisation**: after a read, records whose in-use bit is clear,
  or whose RX is outside the grid limits, are deleted in the buffer. This is
  why the owner's MH-580 file blanks records 84-97 that the radio still holds.

## NewChirp driver behaviour

- Channels 1-199. A channel is shown when its in-use bit is set and its RX
  decodes (out-of-range records are shown rather than wiped).
- Fields: RX/TX frequency (duplex `+`, `-`, split, and receive-only when the
  radio already holds it), CTCSS and DCS on RX and TX with polarity, power
  (High/Mid/Low labels; MH-580 shows no wattage), Wide/Narrow, scan skip,
  8-character ASCII name, and Busy Lock and PTT ID as per-channel extras.
- New channels and deletes follow MH-580 exactly. Edits keep every bit
  MH-580 does not edit (byte 12, byte 15, "SPEC", "SPEC QT/DQT", Scramble,
  and byte 14 bit 0, which radio-created records set). An unchanged name
  keeps its stored bytes.
- Receive-only cannot be created (MH-580 cannot either); validation says so.
- Upload writes the whole image in MH-580's order and framing.
- Offline check: all three owner images decode to 83/83/17 channels and
  re-encode byte-identically after `set_memory(get_memory(n))` for every
  channel.

## Unresolved

- No radio has accepted a NewChirp write yet. The `06` per block is MH-580's
  expectation; the radio's behaviour on a bad checksum or a stray byte is
  unknown.
- Meaning of "SPEC", "SPEC QT/DQT", byte 14 bit 0 and byte 15 on the radio.
- Settings (MH-580's other dialogs and the two small grids at `0x14F0` and
  `0x1560`) are not exposed.
- Actual transmit power for High/Mid/Low.

## Verification

- E1: static `MH-580.exe` analysis (functions and addresses above) of entry,
  identity, password block, read and write framing, address order, ACK and
  timeout handling, end of session, and the channel, name, map and tone
  encodings.
- E2: offline replay in `test/uvk60plus_driver_test.py`: fragmented reads,
  bad read checksums, the full write sequence and frames, a rejected block
  (no retry, no `E`), a password-block mismatch (nothing written), and
  MH-580's new-channel and delete bytes.
- E3: the three owner images round-trip byte-identically through the driver.
- Physical write: **not yet done.**
