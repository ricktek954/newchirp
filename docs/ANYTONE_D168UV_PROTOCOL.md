# AnyTone AT-D168UV protocol notes

Last updated: 2026-12-25

## Status

`drivers/newchirp_anytone_d168uv.py` reads the whole codeplug and writes
channels (add, edit, delete), zones and radio settings. The write is
experimental: checked on one radio (see "Physical write test"). A physical
read of a factory-reset radio matched the owner's CPS v1.07 export on 8
channels (mailbox UIDs 1488/1491). On 2026-12-25 the current driver read a
maintainer radio (firmware V100; 571 channels, 39 zones, 75 talk groups),
read-only, and re-encoding every channel and setting changed no byte.

## Linux CPS source

The layout and write method come from the D168UV Linux CPS
(`anytone-atd168uv-cps`, branch `master`, commit
`3736ef4`, GPL-3.0-or-later), worked out by
watching the vendor CPS 1.07 talk to an emulated radio.
`drivers/newchirp_anytone_d168uv_codeplug.py` holds its functions, copied
unchanged except that `read_everything()` fetches records without decoding
them. Do not edit the layout there by hand; change it in the CPS repository
and copy it again. `drivers/newchirp_anytone_d168uv_aprs.py` is a copy of its
`d168aprs.py`. The CPS repository records its own evidence in
`docs/D168UV_PROTOCOL.md`: among it, a 2026-12-25 round trip through the
vendor CPS wrote 11,062 blocks, all present in the editor's data, with
channel and zone records identical.

Per that repository, its editor has written a real radio successfully for:
renaming a channel, adding and deleting one channel and one zone, and
setting the call sign and DMR ID. Contacts, lists, further channel options
and radio settings were checked only against an emulated radio and the
vendor CPS.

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
| 0x22 | bit 3 DMR CRC ignore according to QDMR; not used by NewChirp (see 0x34) |
| 0x34 | bit 7 DMR CRC ignore: what the vendor CPS 1.07 changes; which byte the firmware reads is untested |
| 0x23-0x32 | name, 16 ASCII, NUL padded |
| 0x3F | D168-only value 13 (CPS column `DisturFreq`), preserved |

## NewChirp image and write policy

- The image holds every block the CPS reads, both as read and as edited.
  Images from NewChirp 1.0.86-1.0.99 (channels and zones only) still open
  but cannot be written.
- A write does nothing when nothing changed. Otherwise it reads the codeplug
  again and refuses, with nothing written, if the channel or zone bitmap
  differs from the one read earlier, or a byte changed here was also changed
  in the radio.
- Only the changed bytes are applied to the fresh read, then the CPS write
  set is sent (as the Linux CPS editor does), one acknowledged frame at a
  time, with no frame retries. The radio restarts; NewChirp reconnects and
  reads the written blocks back.
- A new channel is a copy of the first channel and its extension record with
  the options reset. Deleting removes the channel from zones and scan lists;
  it is refused for the last channel or if a scan list would be empty. A
  zone left without channels is removed; settings that named it are
  repointed.
- APRS (station, beacon, analog transmit, frequencies, fixed points, digital
  reports) is shown under Settings; only changed fields are written. The
  vendor CPS has read every field back except the fixed location beacon
  (`0x02501477`, shared with the satellite location; unresolved there).
  Never written to a real radio, and whether the firmware acts on it is not
  known. A report channel of 4000 or above shows as "Current channel"
  (the maintainer radio holds 4000).
- A channel changed to digital only is set to 12.5 kHz.
- Not edited: contacts, scan lists, receive group lists, radio ID list
  (except the radio's own call sign and ID), messages, FM presets, roaming,
  repeater offsets, VFOs.
- Before the first frame of a write, the driver saves what it just read from
  the radio to the app's write backup (`write-backups`, newest 20 kept). No
  backup, no write. Writing that file back (or "Undo last write") writes the
  whole saved snapshot, not only the differences, because **the radio erases
  records that a write does not send again**: after a channel is deleted its
  record reads `FF`. A restore that patched only the differences left a
  restored channel erased (maintainer radio, 2026-12-25; repaired from the
  backup). A restore therefore does not check for changes made in the radio.
- Restore checked on the maintainer radio, each compared by a full read with a
  backup taken before (0 bytes different): a rename plus Undo in the app; a
  rename, a deleted and an added channel and a new zone; and a settings write
  (the last two through the bridge commands). A write cut off part way has only
  been tried on an erasing fake radio (every cut point of an edit to a copy of
  the codeplug).

## Physical write test (2026-12-25)

Maintainer radio, firmware V100, through the app's bridge commands, each
result compared byte for byte by a separate full read with the Linux CPS
code against a backup taken first:

- Renamed a channel, changed its TX color code, added a channel and a zone,
  changed power-on text line 2 and the APRS comment text. Only those bytes
  and the two bitmaps changed.
- Reverting (which deletes the added channel and zone) left nothing different
  from the backup in what a read covers.
- The first run showed that a new channel lost its option fields (PTT
  prohibit, color code): the bridge dropped extras for an empty slot. Fixed
  with `NEWCHIRP_NEW_CHANNEL_EXTRAS`, then rewritten and read back correctly.

Power-cycle check, same day: the changes were written again, the owner
switched the radio off and on, and a full read differed in no byte from what
had been written. The original values were then restored; only three unused
bytes after the APRS comment differ (the radio had set them to FF, NewChirp
writes 00).

Vendor CPS V1.07 check, same day: it read the memory saved after the power
cycle (served by a fake radio, with the rest of the talk group index added from
the radio), and its export matched NewChirp's decoding in 16 fields of all 642
channels and in all 42 zones. The added channel, zone, APRS comment, power-on
text and talk groups were shown. Writing that codeplug back to the fake radio
changed none of the 711 bytes NewChirp had changed. It also read the real radio
(values restored by then): 641 channels and 41 zones matched. Nothing was
written to the radio with the vendor CPS.

Not checked: how the radio behaves with the written channels.

## Remaining validation

1. Check a written codeplug on the radio's display and on the air.
2. Frequency and tone edits, further settings and APRS behaviour on a radio.
