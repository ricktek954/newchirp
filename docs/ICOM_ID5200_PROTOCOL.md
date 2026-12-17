# Icom ID-5200 clone protocol and memory map

Driver: `drivers/newchirp_icom_id5200.py` (experimental, read-only).
Ledger item: `w-20261217-1ae2`.

## Evidence

| Kind | Item | SHA-256 |
| --- | --- | --- |
| OEM package | Icom America `Cs5200_ver102.zip` (CS-5200 1.02, dated Aug 26 2026, firmware_driver post 4704) | `25fd0b014c51d0ced99a505f290708dc7cdca6437d73e1514b7d348a34200e7b` |
| OEM executable | `CS5200.exe` (InstallShield `data1.cab`, DefaultComponent; 32-bit C++Builder) | `42f4c6c215722a107e16371188d653689f3259d30e7f7ebbfd3339ae7753c72f` |
| OEM help | `CS5200_ENG.chm` | `79c4048cbc521f09994d02d4af2454bc89a9cd23ab46a148e2509c9a0f2a53b2` |
| Owner file | CS-5200 clone file, mailbox INBOX UID 410 (A version, Main CPU 1.10) | `bec30ad6334ee74a750c1260e7b0dea9cf966b3fe1310a08f5c341d8b6934824` |
| Owner photo | Version screen, INBOX UID 410 | `4eacbc8744438028b4f80534808a834342e88f0331c472e23d213f5e14c9965d` |

Evidence classes:

- Static: disassembly of `CS5200.exe` (capstone), its option-list strings,
  its two embedded factory images and the help file.
- OEM file: the owner's `.icf`. It holds only factory content (two memory
  channels, four call channels, groups, a blank repeater list), so it confirms
  addresses, sizes, flags and defaults but not every field encoding.
- Replay: offline tests with synthetic images in
  `test/icom_id5200_driver_test.py`.
- Physical radio: none yet.

The owner file and the CPS are not committed.

## Transport

Same family as the ID-5100 (CHIRP `icf` module):

- `FE FE EE EF <cmd> ... FD` frames from the PC, `FE FE EF EE` from the radio.
- `E0` identification; the radio answers `E1` with model `45 37 00 01`.
- `E2` clone out (payload = model), `E4` data, `E5` end, `E6` result.
- Data frames are raw binary: 32-bit big-endian address, one length byte,
  data, checksum byte that makes the sum of address, length and data zero.
  Bytes above `F9` are escaped as `FF`, low nibble (CS5200.exe 0x43BEA4
  restores them with `| F0`).
- After unescaping the CPS adds 0x80 to every data byte (0x43C0A1), the same
  high-bit transform as the ID-5100. The image below is the transformed
  (logical) image, which is also what a CS-5200 `.icf` stores.
- Serial: CS-5200 opens the port at 9600 baud, 8N1 (0x438B70). It contains no
  38400 or faster rate, so it never uses the `E8` high-speed switch. The
  radio connects over USB (`RadioSch.ini`: `VID_0C26&PID_0053`).
- Image size 0x3F7C0 (260,032 bytes) for CS-5200 1.02, `#MapRev=3`,
  `#EtcData=00008001`. The last 16 bytes (0x3F7B0) are `IcomCloneFormat3`;
  CS-5200 compares this marker (0x4118F9) before accepting data. The driver
  refuses any other length or a missing marker rather than guessing.

## Memory map (logical image)

| Offset | Size | Content | Source |
| --- | --- | --- | --- |
| 0x00051 | 1000 x 50 | Memory channels, pool index 0-999 | 0x403F40 / 0x402A13 |
| 0x0C3A1 | 100 x 50 | Skip channels ("S: SKIP CH") | same |
| 0x0D729 | 4 x 50 | Call channels 144-C1, 144-C2, 430-C1, 430-C2 | same |
| 0x3A680 | 100 x 19 | Groups: `u8 next`, `u16le first channel`, `name[16]` | 0x447F34, 0x49B3BC |
| 0x3ADEC | 1000 x 2 | `u16le` next channel in the same group (`FFFF` ends) | 0x447F34 |
| 0x3B5BC | 100 x 13 | Per-group slot bitmap, bit set = slot unused | 0x49B0A4 |
| 0x3BAD0 | 1 | First group in display order | 0x447F65 |
| 0x3BD57 | 125 | Skip bitmap (set for Skip and PSkip) | 0x4041FF, 0x402E0B |
| 0x3BDD4 | 125 | PSkip bitmap | same |
| 0x3BE51 | 125 | Unused bitmap, bit set = channel empty | 0x40410D |
| 0x3F7B0 | 16 | `IcomCloneFormat3` | 0x4118F9 |

Bitmaps are LSB first: channel n is bit `n & 7` of byte `n >> 3`
(mask table at VA 0x6CC124 is `01 02 04 ... 80`).

Group order and numbering follow the CPS exactly: walk the group chain from
0x3BAD0; for group position p, walk its channel chain and give each channel
the next slot whose bit in bitmap p is clear. The CPS shows that as group p,
channel slot. NewChirp lists channels by pool index and shows group and slot
as read-only bank membership and extra fields.

### 50-byte channel record

Encoder 0x404187-0x404351, decoder 0x402D9B-0x402F4D.

| Byte | Content |
| --- | --- |
| 0-3 | Receive frequency, `u32` little-endian Hertz |
| 4-7 | Offset, `u32` little-endian Hertz (kept when duplex is off) |
| 8 | Frequency-resolution flags for frequency (high nibble) and offset (low nibble), computed by 0x4048E8; not needed to read |
| 9 | High nibble mode, low nibble duplex |
| 10 | Tuning step |
| 11-17 | FM / FM-N only: 11 tone mode, 12 DTCS polarity, 13 repeater tone, 14 TSQL tone, 15 DTCS code, 16-17 `u16le` TRAIN1 frequency / 10 |
| 11-33 | DV only: 11 digital squelch, 12 CSQL code, 13 UR, 20 RPT1, 27 RPT2 (7-byte packed 7-bit calls) |
| 34-49 | Name, 16 characters |

AM and AM-N records carry no tone fields.

The CPS converts stored values through small lookup tables
(`raw, internal` byte pairs, looked up by 0x404D18/0x404D48):

- Duplex (0x5635B0): 0 off, 1 DUP-, 2 DUP+.
- Mode (0x5635D6): 0 FM, 1 FM-N, 2 AM, 3 AM-N, 4 DV. Stored 5 maps to an
  internal mode with no option on this radio; the driver logs it and shows FM.
- Tuning step (0x5635B6): 0 5k, 1 6.25k, 2 8.33k, 3 9k, 4 10k, 5 12.5k, 6 15k,
  7 20k, 8 25k, 9 30k, 0A 50k, 0B 100k, 0C 125k, 0D 200k, 0E Auto.
- Tone mode (0x5635E4): 0 OFF, 1 TONE, 2 TSQL, 3 DTCS, 4 TSQL-R, 5 DTCS-R,
  6 DTCS(T), 7 TONE(T)/DTCS(R), 8 DTCS(T)/TSQL(R), 9 TONE(T)/TSQL(R),
  10 TRAIN1, 11 TRAIN2 (Japan). Note stored 3 is DTCS and 4 is TSQL-R, the
  reverse of the option-list order.
- DTCS polarity (0x5635FC): 0 Both N, 1 TR-RN (CHIRP `RN`), 2 TN-RR
  (CHIRP `NR`), 3 Both R.
- Digital squelch (0x563604): 0 OFF, 1 DSQL, 2 CSQL.
- Tone indexes use the standard 50-tone list and DTCS indexes the standard
  104-code list (CS-5200 option lists `GI_Sheet_Sel_Mch_TFreq_Cells` and
  `GI_Sheet_Sel_Mch_DTCS_Cells`, identical to CHIRP's).

Which tone byte is which: the CPS item switch at 0x4517FB maps
`CL_Mch_TONE_Freq` to internal +0x40 (stored at byte 13) and
`CL_Mch_TSQL_Freq` to internal +0x3D (byte 14), with `CL_Mch_DTCS` at +0x3E
(byte 15) and `CL_Mch_DTCS_Polarity` at +0x3F (byte 12). The CSV exporter at
0x48AE5E writes them in the same order. CS-5200 defaults (0x4028A4) are
5 kHz step, FM, both tones 88.5 Hz, DTCS 023, polarity Both N and TRAIN1
2280, which matches the owner file.

`CL_Mch_RfGain` (internal +0x3A) is not written by the channel encoder, so it
is not part of the record.

## Checks against the owner file

- Header `45370001`, `#MapRev=3`, `#EtcData=00008001`, 0x3F7C0 bytes, marker
  at 0x3F7B0.
- Memory channels 0 and 1 are in use (byte 0x3BE51 = `FC`), sit in group 00
  slots 00 and 01, and decode as 146.010 MHz FM 5 kHz and 440.000 MHz FM
  25 kHz. Channels 2-999 form the free chain at 0x3ADEC.
- Call channels decode as 146.010 and 440.000 MHz "FM Call CH". The second
  factory image embedded in CS-5200 (145/433 MHz defaults, likely the E
  version) has DV call channels 145.375 and 433.450 MHz with mode nibble 4,
  digital squelch off, 12.5 kHz step, UR `CQCQCQ` and spaces in RPT1/RPT2,
  which confirms the DV layout.
- The owner file equals the first (US) factory image in the CPS in the whole
  channel area (0x0001-0xDDAB) and in the group, channel-chain, slot and
  memory-flag tables. It differs at byte 0, in the repeater list
  (0xDDAC-0x35AAB), the skip-channel flags (0x3BECE-0x3BEE7) and some
  settings blocks after 0x3C100.

## Not yet known

- Writes. The encoder is traced, but the byte-8 resolution flags (0x4048E8,
  0x404878), the group, slot and free-list updates, the upload range and the
  end frame have not been checked against a radio. NewChirp refuses uploads.
- Settings, repeater list (0xDDAC onward), GPS memories, skip channels and
  other blocks are kept in the image but not exposed.
- Other firmware map revisions. CS-5200 1.02 knows one size; a different
  length is rejected with a request for the debug log.

## Next evidence needed

A CS-5200 `.icf` (or NewChirp download) from a radio programmed with a few
known channels: one DUP+ tone repeater, one TSQL, one DTCS with reversed
polarity, one DV repeater with RPT1/RPT2, one AM airband, channels in two
different groups, and one Skip and one PSkip.
