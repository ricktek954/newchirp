# Retevis RT97L / RT97L GMRS protocol notes

These notes document the interoperable facts used by `drivers/newchirp_rt97l.py`
(`Retevis_RT97L` and `Retevis_RT97L_GMRS`). They were recovered by static
analysis of the official Retevis programmers, following
`docs/REA_PLAYBOOK.md`. No OEM code is included in this repository and the
programmers were never executed.

Evidence class: **static (E1) plus replay tests**. No OEM serial capture and
no physical-radio read or write has been recorded yet.

## Evidence

Downloaded 2026-12-17 from the RT97L product pages on retevis.com
(Relevant Documents tab, `/api/file/download-file`):

| Artifact | SHA-256 |
| --- | --- |
| `RT97L-Programming-Software-GMRS.zip` | `78dd810ce72281cf2f99c6440b843dd6ab6e629f748d28f8329a00780431ced4` |
| `RT97L-software/RT97L_setup250421.exe` (Setup Factory 8) | `c64aaf96afa37a03b8c2a281f678c691dad661b76ac2879f2f304c2dc2a66fa4` |
| GMRS `RT97L.exe` (MFC, i386, "2025.4.21") | `d382a9aff607e95cac01375f5658504e4ea96e388c169103aeb48d5eb8d692b9` |
| GMRS `config.ini` (`[FREQ_BAND] BAND=2`) | `8c4bdd84e7ff97fc0c330d63276333d6f2d16bd48a41a6c1436bf925ee0e4592` |
| `RT97L-Programming-Software-Custom.zip` | `88139fa53a9b3558b3427581380a66e9d092f96a15ad979cbc775004ad0157d9` |
| `RT97L-CUSTOM_setup250613(1).exe` | `94a0304d775b0cf99179c61a18e525250b2d9552c78c5888df3e071175f03763` |
| Custom `RT97L.exe` | `1d2cfd579eaaa0807b13c8b2476995cd79ea92b6fb353798cee3f1c7337988ca` |
| `RT97L-User-Manual-GMRS.pdf` | `58760161ce2008c7880e4abbb848f7e460e9f6e92811ce9444a23ff7942eee5e` |

The GMRS zip is byte-identical to the package the ledger #99 reporter sent
(file drops 9-11). The reporter's OEM save file `RT97L-GMRS.txt`
(`7e1d7299ce1aee079afff3feb999f996167f4d2246854ee9651a4fe230436e45`) is
consistent with the decoder below; it is not committed.

Both installers carry the same `MSCOMM32.OCX`, `Msflxgrd.ocx` and installer
images; only `RT97L.exe` differs. Function addresses below are from the GMRS
`RT97L.exe` (image base 0x400000); the Custom build has the same functions
at nearby addresses.

The earlier read-only driver was based on public notes
(`briankwest/rt97l-tool`, tree `378b6fb6`) and never completed a read on
hardware (field diagnostics 2026-10-27, INBOX:786, UID 1129: no ACK, even
after an STX wake-up). The OEM programmer shows why: the radio waits for a
7-byte programming request that the old driver never sent. The old notes'
big-endian frequencies and one-byte tone indexes were also wrong.

## Serial setup

`FUN_00409d90` -> CSerialPort `FUN_00405b30(port, 9600, 'N', 8, 1, EV_RXCHAR|EV_RXFLAG|EV_TXEMPTY, 0x200)`:

- `baud=9600 parity=N data=8 stop=1` through `BuildCommDCB`; RTS control
  forced to `RTS_CONTROL_ENABLE`; DTR left at its default (enabled)
- `COMMTIMEOUTS` all 1000 ms
- `PurgeComm(PURGE_TXABORT|RXABORT|TXCLEAR|RXCLEAR)` before every write
  (`FUN_004070c0`)
- Received bytes are posted one at a time (message 0x407) to the receive
  state machine `FUN_0040bd40`, which counts bytes and acts on fixed frame
  lengths (1, 8 or 36 bytes)

## Session state machine (`FUN_0040bd40` and the 1 ms `OnTimer` at 0x409aa0)

| Step | Host bytes | Radio reply | Completeness rule | Next |
| --- | --- | --- | --- | --- |
| Open | `50 48 4F 47 52 92 25` ("PHOGR", 0x92, "%") | `06` | 1 byte; any other byte is discarded | send STX |
| Identify | `02` | 8 bytes: `'P' '3' x x x x x FF` | 8 bytes; only bytes 0, 1 and 7 are checked | send ACK |
| Confirm | `06` | `06` | 1 byte | read or write |
| Read block | `52 hi lo 20` (`'R'`, big-endian address, length 0x20) | `57 hi lo 20` + 32 data bytes | 36 bytes, first byte `'W'` | see below |
| Block ACK | `06` | `06` | 1 byte | next block |
| Write record | `57 hi lo 10` + 16 data bytes | `06` | 1 byte | next record |
| End | `45` (`'E'`) | none | - | close port after about 20 timer ticks |

Retry and timeout (OnTimer): a counter increments every timer tick (1 ms
requested, so 10-16 ms in practice) and is cleared by every accepted frame.
After 80 ticks without progress:

- while waiting for the ACK to the programming request, the request is resent,
  at most 5 times (6 requests in total), then "Check the connections are
  correct";
- in any later state the session aborts. No read or write frame is ever
  retried.

NewChirp sends the request up to 6 times with a 1 s ACK window each, and
allows 2 s for every later reply. It purges input before every write, as the
OEM wrapper does.

### Download

1. Programming request, identify, confirm.
2. `R 0000 20`, receive 36 bytes. The OEM programmer checks the password
   (below) and sends the next request **without** an ACK.
3. For 0x0020 ... 0x00E0: `R addr 20`, receive 36 bytes, send `06`, wait for
   `06`.
4. Send `E` after the ACK that follows block 0x00E0.

Eight blocks, 256 bytes. The OEM code stores each block sequentially and
checks only the `'W'` byte; NewChirp also requires the echoed address and
length to match.

### Upload

1. Programming request, identify, confirm.
2. `R 0000 20`, receive 36 bytes, no ACK (password check, state 0x20).
3. For 0x0000 ... 0x00F0 in steps of 0x10: `W addr 10` + 16 bytes, wait for
   `06`.
4. Send `E`.

The OEM programmer writes exactly 0x0000-0x00FF. There are no flash,
calibration or firmware commands in this path. If the "new password" option
is ticked it replaces the six password bytes in the first two records.

## Password

Bytes 13-15 of records 1 and 2 (image 0x0D-0x0F and 0x1D-0x1F) are six ASCII
characters. `FUN_00408440`: if any byte is in 0x30-0x7A a password is set
and the user's entry must match it, or the master "288288". The check runs
only in the PC programmer; the radio sends every block regardless.
NewChirp does not enforce the password and never changes it: before an
upload it copies those six bytes from the block 0x0000 it just read into the
outgoing image.

## Image layout

The radio image is 256 bytes: sixteen 16-byte channel records. The OEM save
file (`.txt`, 2048 bytes) is 128 records of 16 bytes, written from a 32-byte
in-memory stride (save handler at 0x40a0f0); records 0-15 are the radio
image byte-for-byte and record 127 starts with the model string `CX-525`.

### Channel record

| Offset | Meaning | Evidence |
| --- | --- | --- |
| 0-3 | RX frequency, BCD, 10 Hz units, **least-significant byte first** (`00 50 75 46` = 467.55000 MHz) | `FUN_0040a550`, encoder `FUN_004091b0` |
| 4-7 | TX frequency, same encoding; `00000000` = blank (no transmit) | same |
| 8-9 | "CT/DCS Dec" (receive squelch tone) | column 3 |
| 10-11 | "CT/DCS Enc" (transmit tone) | column 4 |
| 12 | bit 0x20 = High power (clear = Low); bit 0x10 = Wide (clear = Narrow); other bits are not channel fields | columns 5-6 |
| 13-15 | settings bytes in some records (below); password in records 1-2 | settings dialogs |

A record whose RX frequency is outside the programmer's band is shown empty.
Delete (`FUN_0040b890`) sets bytes 0-11 to `FF` and clears the scan bit,
keeping bytes 12-15. A newly entered channel gets byte 12 = `0x38`, tones off
and the scan bit cleared.

Tone word (low byte first), `FUN_00408810` / `FUN_00408690` / `FUN_004086f0`:

- high byte `FF`: off
- high byte below `0x0B`: CTCSS, word = tone x 10 in binary (`02 03` = 77.0 Hz,
  `55 05` = 136.5 Hz); the programmer offers the 50 standard tones
- high byte `0x28` or above: DCS. The 9-bit value is the octal code
  (bits 0-7 in the low byte, bit 8 in bit 0 of the high byte); high byte
  `0x28 | bit8` for normal and `0xA8 | bit8` for inverted (D023N = `13 28`,
  D754I = `EC A9`). The programmer offers the 104 standard codes.

### Variant differences

| | RT97L GMRS programmer | RT97L Custom programmer |
| --- | --- | --- |
| Scan-add bits (channels 1-8, 9-16; bit = channel - 1; set = "Add") | 0x4E, 0x4F | 0x3E, 0x3F |
| Band selector | 0x4D (0-4); entry fixed at 400-520 MHz (`FUN_0040ae50`) | 0x3D: 136-174, 136-520, 400-480, 400-520 or 350-390 MHz |
| Other settings bytes (combo-box indexes) | 0x2D-0x2F, 0x3D-0x3F, 0x5D-0x5F, 0x6D-0x6F, 0x7D-0x7F, 0x8D-0x8E, 0xCC, 0xCE | 0x1D-0x1F, 0x2D-0x2F, 0x4D-0x4F, 0x5D-0x5F, 0x6D-0x6F, 0x7D-0x7E, 0xBD-0xBE |

The Custom programmer reads its password from the same six bytes, but its
settings dialog also stores small indexes in 0x1D-0x1F, so on that layout a
password can only live in 0x0D-0x0F in practice.

The two layouts conflict (for example 0x3E holds scan bits in one and a
setting in the other), so the user must choose the matching model. The
identification reply does not distinguish them as far as the programmers
show: both check only `P3 ... FF`.

In the GMRS layout the settings dialog stores a 0-9 index in the whole of
image byte 0xCC (channel 13, byte 12). That byte also carries channel 13's
power and bandwidth bits; the reporter's file holds `0x35`. NewChirp changes
only bits 0x30 of byte 12, so the low nibble is preserved.

The GMRS programmer defaults (`FUN_0040b2d0`) and the GMRS manual agree:
channels 1-8 are 467.5500-467.7250 MHz receive / 462.x transmit, 136.5 Hz,
High, Wide; channels 9-16 repeat them Narrow. Output power is 22 W / 5 W.

The settings dialogs map to the manual's menu (channel lock, scan, backlight,
low-temperature mode, volume, modem level, repeater switch and delay,
squelch, STE, channel mode). Their control-to-byte mapping is known
(`FUN_004043e0`) but the dialog labels have not been matched to each control,
so NewChirp does not expose settings yet; it preserves every settings byte.

## Driver policy

- `Retevis_RT97L_GMRS`: experimental, download and upload. Upload writes
  only 0x0000-0x00FF in 16-byte records, as the OEM programmer does, with no
  record retries; password bytes are always taken from the radio.
- `Retevis_RT97L` (Custom layout): experimental, download only
  (`NEWCHIRP_WRITE_DISABLED`). Its write path is the same, but the Custom
  layout has had less review.

## Unresolved

- No physical download, OEM capture or write/read-back yet.
- The five identity bytes between `P3` and `FF` are not interpreted.
- Settings labels per control; CHIRP settings are not exposed.
- Whether the firmware reads image 0xCC as a whole byte or only its low
  nibble.
