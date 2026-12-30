# Retevis H777D programming protocol

Recovered from Retevis's own H777D programming software (FRS and PMR446
editions, both "0509"). The software is a .NET program (assembly title
`H777D-FRS` / `H777D-PMR`, version 1.0.0.0, project name `BF480`). It was
decompiled with ILSpy and never run.

## Evidence

| Item | SHA-256 |
| --- | --- |
| FRS download (`H777D-FRS Setup 0509.zip`) | `e98b080c4905fcd48aeaac8511983b94290fe0f5573ece241655e216c3914b27` |
| PMR download (`H777D-PMR Setup 0509.zip`) | `2874a7df2ed7d202d9f952d307458210cfb7d48de0f7ae4a0e310be21385b3f0` |
| FRS program (installer payload `3`) | `711743b36abd2120d0a8e79c56beccf59cd090790b2b327d5c5997e4c8377aec` |
| PMR program (installer payload `3`) | `cd89362db424b2fee55515faaa6bfdddd5cace2d4f5ecc8e580b59df9c3a423c` |

Evidence level: static (decompiled source) only. There has been no OEM
serial capture and no physical-radio test.

## Serial

9600 baud, 8N1, DTR and RTS asserted.

## Handshake (`AFRW`)

1. Send magic `50 BB FF 20 12 07 25`; expect `06`. Up to 3 attempts.
2. Wait 300 ms, send `02`; read at least 8 ident bytes (`ident[5]` is the
   mode type; the software does not reject any value).
3. Send `06`; expect `06`.

## Read (`AFRW.ReadFromRadio`)

- First block: `53 00 00 40` → 68 bytes (`58 00 00 40` + 64 data).
- Every later block: `06 53 hi lo 40` → 69 bytes (`06` ACK of the previous
  block, then the `58 hi lo 40` header and 64 data bytes).
- Blocks read: 0x0000-0x00FF (channels) and 0x0800-0x10FF (settings,
  DTMF and names). 40 blocks in all.
- Finish with a single `06`.

The driver checks each header's address and length and the leading ACK.

## Write (`RW2_write.WriteWTdata`)

Every frame is `58 hi lo 10` + 16 bytes. The CPS (`SC_Send.SCsend1`) takes
`06` or `00` as success, clears its buffers and waits about 35 ms per row. An
H777D PMR answered `06` to the first row and `00` to the second (mailbox UID
1918); NewChirp stopped there until 2026-12-30 and now follows the CPS. Any
other reply, or none, stops the write. Rows go in this order (row = address /
16):

1. Channel rows 0-15. A channel that is empty (number > 1 and first byte
   `FF`) is written as the one-byte frame `58 hi lo 01 FF`.
2. Settings rows 128, 160-191, 192-207, 224-232 and 240-246.
3. Name rows 256-271. The CPS writes a single `FF` for a channel without a
   name; NewChirp always writes the full row, because a single byte would
   leave the old name's tail on the display (a cleared "FRS 1" would show
   " RS 1").
4. `58 11 00 01 FF`, then `58 18 00 01 FF` (closing frames, sent exactly as
   the CPS sends them).

Nothing outside these rows is ever written.

## Channel record (16 bytes at 0x0000 + 16·n)

| Bytes | Field |
| --- | --- |
| 0-3 | RX frequency, little-endian BCD, 10 Hz units |
| 4-7 | TX frequency, same encoding |
| 8-9 | RX tone (little-endian 16-bit) |
| 10-11 | TX tone |
| 12-13 | Unknown; preserved |
| 14 | bit0 low power, bit1 frequency hop (0 = on), bit2 scramble; bits 3-7 preserved |
| 15 | bit6 wide, bit3 busy-channel lockout, bit2 scan, bits 0-1 PTT-ID (Off/BOT/EOT/Both) |

Tones: `0` or `FFFF` = off (the CPS writes off as `00 00`); CTCSS =
frequency × 10; DCS = index 1-105 normal, 106-210 inverted, indexing the
UV-5R 105-code list (104 standard codes plus 645).

A new channel gets TX = RX, bytes 8-15 zeroed, wide and scan on.

## Names

12 characters at 0x1000 + 16·n. The CPS fills the 12 bytes with `FF`, then
copies the name; bytes 12-15 are left alone.

## Fixed fields

The H777D is a licence-free FRS / PMR446 radio. After loading, the CPS makes
RX/TX frequency and bandwidth read-only for programmed channels; the PMR
edition also locks power. NewChirp follows the same policy: frequency,
duplex, offset and mode are immutable, and power too on the PMR variant.
Band limits in the CPS: 136-174, 400-470 and 450-520 MHz.
