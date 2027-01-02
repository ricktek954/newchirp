# KSUN UV125D protocol

Evidence behind `drivers/newchirp_ksun_uv125d.py` and the Web Programmer's
`lib/ksun-uv125d-web.ts`.

## Evidence

- Programming software sent by an owner (mailbox UID 1581):
  `KSUN_UV125D_CPS.rar`, SHA-256
  `393464629628fe85e5c36bf9f5961fa3b2f3a20be5677b30f1c422a65091855a`
- Installer "UV-10F Setup v1.01", SHA-256
  `2f03eaa97aa77910f8f04e9fb32541ed7046653452fd92d8fd90116d9071cfe8`
- `CPS.exe`, native MFC, RadioType `UV TD` 1.01, SHA-256
  `1e1a4f752aae702ae3b6328cd30ae1713c0b43716d7be8b80378a8bb17cbedaf`
- Static analysis only (disassembly, dialog resources, language file). Its
  transport code was also compared with the Radioddity GA-510 V2 CPS, which
  shares most of it. No serial capture and no radio test.

Addresses below in the form `0x41A820` are functions in `CPS.exe`.

## Serial session

57,600 baud, 8N1. The read and write worker is `0x41A820`.

| Step | Host | Radio |
| --- | --- | --- |
| Search | `PSEARCH` (3 tries) | `06` + 7 bytes |
| Lock status | `PASSSTA` | `P`, write lock, read lock (`A5` = locked) |
| Ready | `SYSINFO` | `06` |
| Information | `56 00 00/10/20 0A 0D` | `56`, byte, length, data; then `06` / `06` |
| Version | `56 00 00 00 04` | as above; byte 11 of the data `0` or `1` = 64-byte blocks, higher = 128 |
| Memory range | `56 00 00 00 0A` | as above; first address at bytes 0-2, last at 4-6, little-endian |
| Unlock | `FF FF FF FF 0C` | none |
| Identity | `PROGRUV` | `06` (the GA-510 V2 uses `DMR1702`) |
| Identity 2 | `02`, then `06` | 8 bytes (not checked), then `06` |
| Read | `52` address:3 length | `52` address:3 length data; then `06` / `06` |
| Write | `57` address:3 length data | `06` |

There is no end command. For a locked radio the CPS sends `PASWORD` and then
the owner's password. NewChirp stops there and asks the owner to remove the
lock with the KSUN software.

On a read the CPS also fetches 0x140 bytes with command `47`. It does not on a
write, so the session does not need it, and NewChirp leaves it out.

## Page map

Memory is a set of 4 KiB pages at any position in the reported range. Byte
`0xFFF` of a page is its marker. NewChirp's image holds these pages in CPS
order, so image address = CPS image address - `0x3000`:

| Image | Marker | Contents |
| --- | --- | --- |
| `0x0000`-`0x5FFF` | `16`-`1B` | VFO A, VFO B and 1000 channels |
| `0x6000`-`0x8FFF` | `24`-`26` | Channel names |
| `0x9000` | `04` | Settings and zone names |
| `0xA000` | `06` | Signalling, not decoded |
| `0xB000` | `03` | Not decoded |
| `0xC000` | `07` | Not decoded |

Marker `02` holds tuning data. The CPS reads it but starts its normal write
after it (`0x41BB70`). NewChirp neither reads nor writes it.

The CPS gives a missing page a free one. NewChirp does not. A radio may lack
its last channel or name pages: one with 33 channels had no `1A` or `1B`
(mailbox UID 1905). NewChirp then offers only the channels those pages can hold
(1-677 there) and refuses, before the first write, a file that needs a page
the radio lacks. A gap (`19` missing while `1A` is there) or a missing first
page or settings page still stops the read and the write. A missing `06`, `03`
or `07` page is skipped.

## Channel record

24 bytes. Channels 1-167 start at `0x0040`; each later page holds 170 from its
start (`0x424790`). VFO A and B are at `0x0010` and `0x0028`.

| Byte | Contents |
| --- | --- |
| 0-3 | Receive frequency, little-endian BCD, 10 Hz units; `FF` = unused |
| 4-7 | Transmit frequency, same form; blank below 136 MHz |
| 8-9 | Receive tone |
| 10-11 | Transmit tone |
| 12 | Bits 0-1 power (low, middle, high); 2-3 width (narrow, middle, wide); 4-5 PTT ID; 6 busy lock; 7 receive only |
| 13 | Bits 0-3 scrambler; 4 compander; 5-6 reverse / talk around |
| 14 | Bit 0 in scan; 1 frequency hopping; 2-3 squelch mode; 4-6 signalling type |
| 15 | Bits 0-3 step; 4-5 offset direction (VFO) |
| 16 | Signalling code |
| 17-23 | Not used by the CPS |

A tone is little-endian: BCD tenths of a hertz (88.5 Hz = `85 08`), or
`0x8000` + BCD DCS code, `0xC000` when inverted (D023I = `23 C0`), or `FFFF`.

Names are 10 bytes, 11 apart, with 4 spare bytes after every 372 names, padded
with zeros, all `FF` when blank (`0x426D70`).

The CPS accepts receive 108-560 MHz and transmit 136-560 MHz, and rounds to
2.5 or 6.25 kHz steps. NewChirp refuses other steps instead of rounding.

## Settings

`SETTING_GROUPS` in the driver lists every offset and bit. Preserved but not
shown: passwords and locks, colours, GPS, frequency-range limits, VFO records,
the designated start-up zone, DTMF, 2-tone, 5-tone and MDC1200 data.

## Validation status

- Static: complete session, page map, channel codec and settings map.
- Offline: simulated radio with shuffled pages, 64 and 128-byte blocks, locks,
  wrong identity, missing pages and a refused block.
- Physical: one radio (mailbox UIDs 1997, 1998) was read in full with macOS
  1.0.115 and the owner says it writes back; no test yet of a changed channel
  read back after a power cycle.
- Channels 100-102, 200-202, ... 600-602 on that radio are stored in the
  radio: KSUN's own file of it holds the same records, without names. They are
  not added by NewChirp.
