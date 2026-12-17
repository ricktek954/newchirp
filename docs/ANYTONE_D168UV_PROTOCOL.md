# AnyTone AT-D168UV protocol notes

Last updated: 2026-12-17

## Status

`drivers/newchirp_anytone_d168uv.py` reads conventional channels and zones
and has an experimental, controlled channel write. A physical read of a
factory-reset radio matched the owner's CPS v1.07 export on 8 channels
(mailbox UIDs 1488/1491). The write has not yet been run on a radio.

## Evidence

| Item | SHA-256 |
| --- | --- |
| BridgeCom package `D168UV V1.07 official release 250614.zip` | `a517795a49beead86dea25f16009343e1bf08c6c73ec0a1e59972b7fd9b3f7ef` |
| `D168UV V1.07 CPS/D168UV_Setup_1.07.exe` (Inno Setup 5.5.7) | `68c2a58a6e3e738b993d431a8d99c4261b12fa47ec0b349ad9238885626fcef1` |
| `{app}/D168UV.exe` (VB6 native code, file version 1.00.0007, image base 0x400000) | `184db500c2c77c82914fdafe3d19bc68a201a6a5ca8d4b0d98278376036ea8c5` |
| NewChirp image of a factory-reset radio (mailbox UID 1488) | `54d1c6added42dc3bc24e08e9b305ab630c9d2797c39996eaa4d33a50fedd850` |
| Owner's CPS v1.07 backup zip, same state (mailbox UID 1491) | `9ae401610233c760d1b369eda6fda7da865c52f2bac40b621e684421ab7dd4f5` |

Static analysis only: the installer was unpacked with innoextract and
`D168UV.exe` disassembled (objdump, Intel syntax; Ghidra 12.2 import for
cross-checks). The CPS was never run. QDMR commit
`fb9c96af53f646c0706fa360209b2e0e6cd79a08` (`anytone_interface.cc`,
`d878uv_codeplug.hh`, `d168uv_codeplug.cc`) was used as an independent
implementation reference.

The `.rdt` codeplug files the CPS saves are VB6 record dumps (fields one by
one, frequencies as little-endian 10 Hz integers), not radio memory images,
so they cannot be compared with radio addresses byte for byte. The radio
image and the CPS CSV export of the same state were compared field by field
instead.

## Serial transport

STM32 USB virtual COM port (USB 2E3C:5740, QDMR), 115200 8N1.

```text
PC    -> PROGRAM
Radio -> QX 06
PC    -> 02
Radio -> I model[7] bands version[6] 06      ("D168UV")
PC    -> R addr[4, big endian] 10            read 16 bytes
Radio -> W addr[4] 10 data[16] sum 06        24 bytes
PC    -> W addr[4] 10 data[16] sum 06        write 16 bytes, 24 bytes
Radio -> 06
PC    -> END
```

`sum` is the low byte of the sum of frame bytes 1-21 (address, length and
data).

### CPS write frame (static, `D168UV.exe`)

- Routine at `0x5826d9`-`0x582a51`: allocates a 0x18-byte buffer, takes the next marked frame
  address from `0x5badd0`, stores `0x57` ("W"), the address big-endian in
  bytes 1-4, `0x10` in byte 5, copies 16 bytes of the CPS memory image
  (`[0x8525f4] + addr`) into bytes 6-21, stores the checksum from
  `0x5b6980` in byte 22 and `0x06` in byte 23, then sends it through
  `0x5b6550` expecting a 1-byte reply.
- `0x5b6980`: sums buffer bytes 1 through UBound-2 (21) and keeps the low
  byte.
- `0x582130` builds the read request the same way: `0x52` ("R"), address
  big-endian, `0x10`; reply length 0x18.
- The CPS sends one frame and waits for the reply before the next; no
  block-level checksum or commit frame was found. The session ends with
  "END" (bytes built at `0x5834b4`/`0x583954`).

### What the CPS writes

The CPS keeps one byte per 16-byte frame (`[0x860834]`) and transfers the
frames whose mark matches the current phase (`0x5bad60`, `0x5badd0`).

- Write (`0x555ca0`, one phase): encoders mark the regions they fill with
  `0x5bd610(addr, len)`. The channel encoder `0x555dc0` marks the channel
  bitmap `0x024C1500` (0x200 bytes) and, for every used channel, the
  64-byte record and the 64-byte extension record at record + 0x2000
  (`0x556042`-`0x556085`). The zone encoder `0x559f80` uses the zone bitmap
  `0x024C1300` and the zone A/B channel table `0x02500100`.
- Read (`0x5bb110` then `0x5bb600`, two phases): fixed regions first, then
  the records selected by the bitmaps just read. Channels: for i in
  0..3999, if bit `i % 8` of byte `0x024C1500 + i / 8` is set, mark
  `0x00800000 + (i / 128) * 0x40000 + (i % 128) * 0x40` and that address
  + 0x2000, 0x40 bytes each (`0x5bc0d4`-`0x5bc208`). Zones 0..249: zone
  bitmap `0x024C1300`, channel lists `0x01000000 + i * 0x200`, names
  `0x02540000 + i * 0x20` (`0x5bbe77`-`0x5bbf2d`). Channels 4000/4001 (VFO
  A/B) are always read (`0x5bb17e`).

## Channel record (64 bytes)

Matches QDMR `AnytoneCodeplug::ChannelElement`; checked against the
owner's CPS export of the same radio state.

| Byte | Field |
| --- | --- |
| 0x00-0x03 | RX frequency, BCD big-endian, 10 Hz |
| 0x04-0x07 | TX offset, BCD, 10 Hz (CPS default 0.1 MHz, ignored when simplex) |
| 0x08 | bits 0-1 channel type (0 A-Analog, 1 D-Digital, 2 A+D TX A, 3 D+A TX D), bits 2-3 power (Low, Mid, High, Turbo), bit 4 bandwidth (1 = 25K), bits 6-7 repeater (0 simplex, 1 +, 2 -) |
| 0x09 | bits 0-1 RX signalling, bits 2-3 TX signalling (0 off, 1 CTCSS, 2 DCS), bit 5 RX only, bit 7 talkaround |
| 0x0A / 0x0B | TX / RX CTCSS index (51 = custom tone at 0x10) |
| 0x0C / 0x0E | TX / RX DCS, little-endian octal-as-binary, +512 inverted |
| 0x10-0x11 | custom CTCSS, little-endian 0.1 Hz (default 131.8) |
| 0x14-0x17 | TX contact index |
| 0x1C | RX group-list index |
| 0x20 | RX color code (the TX color code is extension byte 3) |
| 0x21 | bit 0 time slot |
| 0x22 | bit 3 DMR CRC ignore (D168UV, QDMR) |
| 0x23-0x32 | name, 16 ASCII, NUL padded |
| 0x3F | D168-only value 13 (CPS column `DisturFreq`), preserved |

## NewChirp write policy

- Writes only the 64-byte records of channels already set in the radio's
  channel bitmap, in the same "W" frames as the CPS. The channel bitmap,
  extension records, zones, zone A/B table, scan lists, contacts and
  settings are not written.
- After PROGRAM/identity and before the first write frame, the radio's
  channel bitmap is read again; any difference from the image stops the
  write with nothing written.
- A record that the user did not change is written back unchanged; within
  an edited record only the changed field groups (frequency/duplex, mode,
  power, tones, name, contact, RX group, slot, RX only, talkaround) are
  re-encoded. Mixed A+D channels keep their type unless the user changes
  between analog and DMR.
- Adding a channel, deleting one, editing zones and changing the color code
  are refused (the CPS writes the extension record, zone references or the
  TX color code for those). The first write frame that is not acknowledged
  with 06 stops the write; frames are not retried.

## Remaining validation

1. Owner: CPS backup, NewChirp read, one channel name/frequency change,
   write, power cycle, NewChirp read and CPS read compared.
2. After that, add channel creation (with the extension record) and zone
   writes using the CPS regions above.
