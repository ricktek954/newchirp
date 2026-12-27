# Wouxun KG-905G (original) protocol

Evidence behind `drivers/newchirp_kg905g_original.py` and the website's
`lib/wouxun-kg905g-web.ts`. This is the discontinued KG-905G, not the KG-905G
Plus. The two share no protocol, memory map or image format; the Plus is in
[KG905G_PROTOCOL.md](KG905G_PROTOCOL.md).

## Evidence

- Product page: `https://www.buytwowayradios.com/wouxun-kg-905g.html`
- Package: `wouxun_kg_905g_programming_software_v3_0_4.zip`, SHA-256
  `b34d3f82c97dc5d690dcd39fb3ab78b8d6aa6cc5e72a48b04107dfc71fe6e868`
- Extracted CPS `KG-905G.exe` (Delphi, 1,623,040 bytes), SHA-256
  `2841c64ad2c53e868dbfdc8d5dc08e75f3e856b9733f405230e3e5f099c74758`
- Wouxun's default codeplug `kg-905g-defaults.dat`, SHA-256
  `7658d92fa4b7308598e18db6f3b898a73b87915b6652c3fac23058cfa2f058bd`
- Owner's manual v2: 400-479.995 MHz receive, 5 W and 0.5 W, 16 groups of 16.

| Kind | What it covers |
| --- | --- |
| Static | Every operation below, from the CPS machine code. Addresses are in the CPS. |
| CPS code executed | Handshake proof bytes and starting key: 5,000 random challenges run through the CPS's own instructions (`0x4D1CC9-0x4D1D64`) match the driver. |
| Official data | The default codeplug decodes to the 22 GMRS channels and 8 repeaters with the right names, power, bandwidth and scan flags. All 30 re-encode byte-identical. |
| Replay | Simulated radio only. No serial capture of the CPS exists. |
| Physical radio | None. |

## Serial link

`TWRITEFORM.Comm1`: 9600 baud, 8 data bits, no parity, one stop bit, DTR and
RTS asserted, 25 ms gap ends a received message. The CPS form also turns on
XON/XOFF. The enciphered data is binary and can contain `11` and `13`, so
NewChirp leaves software flow control off. This is the one deliberate
difference from the CPS link settings.

## Session (`Comm1ReceiveData`, `0x4D1A08`)

| Step | Computer sends | Radio answers |
| --- | --- | --- |
| 0 | `02 "RWITF" FF FF` to read, `02 "WRITF" FF FF` to write; repeated every 500 ms, 9 tries (`Timer1Timer`, `0x4D0828`) | message ending in `06` |
| 1 | `A5` and 15 random bytes, each 0-254 | `50`, 8 limit bytes, proof 1, unknown byte, model byte `1E` |
| 2 | `06` | proof 2 |
| 3 | `06` | `06` |
| 4 | blocks, below | |
| 5 | `T` (`54`) | nothing expected |

With the challenge as `b[0..15]`, all arithmetic modulo 256:

```text
proof 1 = (((b4+b6+b8+b9+b11+b14) ^ b15) + b3 + b5) ^ b7
proof 2 = (((b3+b5+b7+b8+b10+b13) ^ b14) + b2 + b4) ^ b6
key     = b1 ^ b3
```

The CPS checks only that the reply in step 1 has the fields above. Its total
length is not known statically, so the driver takes at least 12 bytes and then
waits for a quiet gap.

Limit bytes are BCD in units of 0.1 MHz: RX low, RX high, TX low, TX high, two
bytes each. The CPS adds 1 MHz to each high value and treats it as exclusive.
It refuses to write any channel outside them.

### Rolling key

Every byte after the leading `W` is enciphered, in both directions, with one
key that never resets during a session:

```text
cipher = plain ^ key
key    = (key + cipher) & FF
```

A lost byte or a resent block therefore breaks everything after it. The driver
checks each echoed address and never retries inside a session.

### Blocks

```text
read   W | 00 addrHi addrLo 10            ->  W | 00 addrHi addrLo 10 | 16 bytes
write  W | 00 addrHi addrLo 10 | 16 bytes ->  06 (not enciphered)
```

The CPS uses `W` for reads too. It reads 383 blocks, `0x0000-0x17EF`, and
writes the same range, skipping empty channel records in `0x0100-0x0D7F`.

## Memory map

```text
0x0000  settings, VFO, DTMF and call IDs (read, preserved, never written)
0x0100  channel records, 256 * 16
0x1100  channel names, 256 * 6
0x1700  channel-present bits, 32 bytes, least significant bit first
0x1720  scan-add bits, 32 bytes, least significant bit first
```

The CPS file format is a `0x2148`-byte record: `03 "WYF"` at `0x26`, model
`1E` at `0x38`, and the memory image XOR `55` from `0x145`.

### Channel record

```text
0-3   RX frequency, little-endian BCD, 10 Hz units; byte 3 above 99 = empty
4-7   TX frequency, same; all zero = transmit off
8-9   RX tone ("QT/DQT Dec")
10-11 TX tone ("QT/DQT Enc")
12    bits 0-1 power (0 Low, else High); bits 6-7 mute (QT, QT*DT, QT+DT)
13    bits 0-1 busy lock; bits 3-7 call ID 1-20
14    0 narrow, else wide
15    scan add (the radio's scan list is the 0x1720 bitmap)
```

Tones are a kind byte and a value byte:

```text
00 00        none
01 n         CTCSS, n-th of 50 tones, from 1
02 n / 03 n  DCS normal / inverted, n-th of 105 codes, from 1 (includes 645)
1h ll        hand-typed CTCSS, hll in tenths of a hertz
8a bc / Ca bc  hand-typed DCS abc, normal / inverted
```

Names hold indexes into `0-9 A-Z - = + * _ space`. A first byte of `32` or
more means no name; the CPS writes `FF` six times.

## Transmit policy

The CPS offers only OFF or the 30 GMRS frequencies as a transmit frequency,
for every channel, while allowing any receive frequency in range. The driver
does the same. The seven 467 MHz interstitial frequencies are forced to Low
and narrow, as in Wouxun's default codeplug.

## Write policy

1. Read the whole radio in a read session.
2. Compare only the channel, name and bitmap blocks with the image.
3. Refuse if the radio's limits cannot be decoded, or a changed channel falls
   outside them.
4. Send only the changed blocks in a write session, in address order, so the
   present bits come last. Stop at the first refusal.

Sending a subset is an inference: the CPS already skips blocks and every block
carries its own address.

## Image

`0x1800` bytes: the `0x17F0` bytes read, then NewChirp's marker `NCKG905G` and
the 8 limit bytes. The radio's memory has no model name of its own. The last
16 bytes are never sent.

## Not implemented

Radio settings, VFO, DTMF and call IDs are decoded in the CPS but not exposed.
Busy lock, mute mode and call ID are preserved on edit.
