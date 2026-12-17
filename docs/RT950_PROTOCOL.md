# Radtel RT-950 experimental protocol notes

These notes document the interoperable facts used by
`drivers/newchirp_rt950.py`. The implementation is original NewChirp code; the
Radtel CPS executable and extracted vendor files are not part of this
repository.

## Evidence

- CPS: Radtel RT-950 English CPS v1.3.0 (251119), the newest base RT-950
  CPS on radtels.com's Software/Firmware Download page as of 2026-12-17
- Package: `RT-950_EnCPS_Setup_v1.3.0.rar` from Radtel's Shopify CDN
  (`.../files/RT-950_EnCPS_Setup_v1.3.0.rar?v=1763533007`), SHA-256
  `ef5b7766c5b9ddb6b83e774d752df92efa9c5484aec43246ec6b480c29771b8f`
  (re-downloaded 2026-12-17; identical to the 2026-11-02 copy)
- Artifact: `BT-9000_CPS.exe`
- SHA-256: `605054c46ec17520b0f79b78585c3be431a6dcb95164dc638985455e813d7a1e`
- Format: .NET Framework 4.0 managed PE32
- Analysis: REA managed static metadata/CIL inspection plus targeted IL
  disassembly; 2026-12-17 ILSpy 11.2 decompilation of `KDH.RWDataOperation`
  (`HandShake`, `ReadRadioData`, `WriteRadioData`, `SetCHInfo_Parameter`,
  `SetCHOtherInfo_Parameter`), `KDH.SerialPortHelper`,
  `KDH.View.FormProgressBar`, `KDH.View.FormCHInfo`, `KDH.QtTables`,
  `KDH.FreqHelper`, with the `SetCHOtherInfo_Parameter` IL checked by hand

## Serial setup

- 115200 baud, 8 data bits, no parity, one stop bit
- RTS and DTR asserted
- CPS serial handshake: `None` (no RTS/CTS or XON/XOFF flow control)

The current driver uses the same settings. The earlier note incorrectly
described the separately asserted RTS/DTR lines as hardware flow control.

## Programming handshake

1. Send ASCII `PROGRAMBT9000U`.
2. Read one byte and require `0x06`.
3. Send ASCII `F` and read/discard 16 bytes.
4. Send ASCII `M` and read 12 bytes. The trimmed model code is `BT-9000`.
5. Send the 25-byte randomized `SEND` authentication packet.
6. Read one byte and require `0x06`.

After a successful handshake, a read session sends 128-byte block commands and
ends with ASCII `E`.

`HandShakeStep4` accepts only the model code `BT-9000` (`strModelCode`). The
one field report of model code `RT-950` (INBOX:309, 2026-11-01) came from an
RT-950 Pro, whose CPS requires `RT-950`. NewChirp still reads a radio that
reports `RT-950` with this profile, but refuses to write it before the `SEND`
packet and points the owner to the RT-950 Pro profile.

The `SEND` packet contains:

- Bytes 0-3: ASCII `SEND`.
- Byte 4: a random encryption-symbol selector.
- Bytes 5-24: random indexes into a twenty-entry four-character symbol table.
- The selected symbol is four ASCII bytes and is retained for the session.

## Read framing

Request:

```
52 AH AL 80
```

- `0x52` is `R`.
- `AH:AL` is the big-endian memory address.
- `0x80` is the payload length.

Response: 132 bytes total. The CPS validates the two address bytes at offsets
one and two, then copies the 128-byte payload beginning at offset four. It does
not require a specific response command byte.

The 128-byte payload is encrypted with the four-byte symbol selected by the
`SEND` packet. Bytes equal to `0x00`, `0xFF`, the symbol byte, or its complement
are left unchanged; the remaining bytes are XORed with the rotating symbol.

The current Web Programmer reader allows 3.5 seconds for each 132-byte block
response. A macOS 1.0.36 report timed out after 2.0 seconds with zero bytes,
so the desktop driver uses the same 3.5-second response window.

`ReadRadioData` walks these blocks, in this order (249 blocks):

```
0x52  0x0000-0x77FF  channel records (240 blocks)
0x52  0x8000-0x807F  VFO A/B/C
0x52  0x9000-0x907F  function settings parts 1-3
0x52  0xA000-0xA17F  DTMF data
0x52  0xB000-0xB07F  modulation data
0x52  0xC000-0xC0FF  zone names
0x54  0x0000-0x007F  APRS data
```

The NewChirp image is `0xC180` bytes: the `0x52` space mirrored 1:1 and the
APRS block at `0xC100`. Unread gaps are retained as `0xFF`. Images saved before
2026-12-17 are `0xC100` bytes without APRS; they still open but cannot be
edited or written, because the write must send the APRS block back.

## Channel records

There are 960 fixed 32-byte records at `0x0000`.

| Offset | Meaning |
| --- | --- |
| `0x00-0x03` | RX frequency, little-endian packed decimal in 10 Hz units |
| `0x04-0x07` | TX frequency, same encoding |
| `0x08-0x09` | RX tone |
| `0x0A-0x0B` | TX tone |
| `0x0C` | Signalling group, low nibble |
| `0x0D` | PTT ID, low nibble |
| `0x0E` | TX power in low nibble; voice inversion in high nibble |
| `0x0F` | Mode and feature flags |
| `0x10-0x13` | FHSS code |
| `0x14-0x1F` | 12-byte channel name encoded with GB2312 |

Frequency bytes hold a two-digit decimal value in BCD form, least-significant
group first. For example, 146.52000 MHz is represented by `00 20 65 14`, and
462.57500 MHz is represented by `00 75 25 46`.

A 2026-11-02 field image displayed a `462.575000` MHz channel as `7.525460`
MHz because the driver decoded these bytes in the opposite order.

Tone words use little-endian bytes:

- All zero or all `0xFF`: off
- High byte zero: DCS table index in the low byte, one-based
- Otherwise: CTCSS frequency in tenths of a hertz

The DCS table has 105 normal codes followed by the same 105 reversed codes.

Mode flags in byte `0x0F`:

- bit 0: AM receive modulation when set, FM otherwise
- bit 1: not a setting. `SetCHOtherInfo_Parameter` writes it as
  `(EnableTx % 1 + 1) << 1` (IL `rem 1; add 1; shl 1`), so it is always set,
  and `GetCHOtherInfo_Parameter` forces `EnableTx` to 1 on read. Earlier notes
  called it "transmit disabled"; that was wrong. Transmit off is an empty TX
  frequency (`FF FF FF FF`). The RT-950 Pro CPS 1.3.3 leaves the bit clear.
- bit 2: scan add when set, scan skip otherwise
- bit 3: busy-channel lockout
- bits 4-5: encryption key
- bit 6: narrow FM
- bit 7: frequency hopping

Power values are `0 = High`, `1 = Middle`, and `2 = Low`.

Byte 12 is the signalling group index (CPS labels 1-15, read `% 15`); byte 13
is PTT ID (`OFF`, `BOT`, `EOT`, `BOTH`, read `% 4`). Bytes 16-19 hold the FHSS
code as three bytes, byte 18 first with a three-bit first digit, and marker
`A0` in byte 19; otherwise all `FF`. Empty channels are 32 bytes of `FF`.
`SetSubaudio_StrToHex` writes CTCSS as tone x 10 little-endian, DCS as
`QtTables.DcsTable` index + 1 with a zero high byte (normal codes 1-105,
inverted 106-210), and OFF as `00 00`.

## Write (`WriteRadioData`)

1. Same handshake as a read (including `SEND`), with model code `BT-9000`.
2. For each block in the read order above, send
   `57 AH AL 80 <128 bytes>` (`58 00 00 80 <128 bytes>` for APRS). The payload
   uses the same symbol substitution as a read; the rule is its own inverse.
3. Wait for one `0x06`. `WriteStep2` reads single bytes and ignores anything
   other than `0x06`.
4. Timing: a 1000 ms auto-reset timer. Each expiry only decrements a counter
   of three; the CPS never resends a write block. After the fourth expiry
   (about four seconds) it returns `TOOVER` and closes the port without `E`.
   (The CPS also resets its channel index on an expiry, so a slow ACK in the
   channel area would make it send the wrong channels; field use implies ACKs
   arrive well within one second.)
5. After the ACK for the APRS block, send ASCII `E` and close the port.

There is no checksum, length field, or separate commit command. The CPS
re-encodes every channel from its own model; settings blocks are rebuilt from
parsed values.

NewChirp policy:

- Writes the same 249 blocks in the same order and ends with `E` only after
  the last ACK. Blocks it does not edit are sent back exactly as read.
- A channel the app sends back unchanged keeps its original 32 bytes (so tones
  and flags CHIRP cannot represent survive). An edited channel is encoded as
  `SetCHInfo_Parameter` does, including bit 1 of byte 15.
- Waits up to four seconds for each ACK, never resends a block, and on a
  missing ACK stops without `E` and tells the owner to power-cycle and write
  again or restore the backup.
- Refuses a `0xC100` legacy image and a radio reporting `RT-950` before any
  memory write.
- Read-back (NewChirp addition; the CPS has none): two seconds after `E`, a new
  handshake (three attempts) reads the 240 channel blocks and compares every
  32-byte record with what was written. A difference names the channels; a
  read-back that cannot start is reported as unverified, not as success.
  Settings blocks are not compared because the radio may update VFO or menu
  state itself.

## Write status

Experimental. Static CPS evidence (E1) and offline replay against a simulated
radio (E2) only. No write has been confirmed on a physical RT-950. The
two-second post-`E` delay before the read-back is a NewChirp choice, not
observed OEM behaviour.
