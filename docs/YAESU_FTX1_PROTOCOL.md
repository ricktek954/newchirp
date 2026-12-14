# Yaesu FTX-1 CAT memory notes

Last updated: 2026-11-29

## Status

Experimental live CAT memory support is implemented in
`drivers/newchirp_yaesu_ftx1.py`.

No physical FTX-1 has yet been used to validate a complete memory read,
controlled edit, write, and radio-display comparison.

## Evidence

- Yaesu FTX-1 CAT reference supplied by the public `cat-ftx1` project
  (`e77b599dbb27eff5b4bd49c01a689989cfcc9495`, `docs/CAT-FTX1.pdf`
  SHA-256 `e13d573cdd16a80ace3beb9e80d406408192b73c4c1942286d843f69fee2659b`)
- Public `cat-ftx1` implementation of the FTX-1 CAT transport and live
  radio-information behavior
- Yaesu commands `ID`, `MR`, `MT`, `MW`, `MC`, `CT`, and `CN`

## Transport

The radio uses ASCII CAT commands terminated by `;`. The driver probes
115200, 38400, 19200, 9600, and 4800 baud and requires identification answer
`ID0840;`.

Auto Information is disabled with `AI0;` while NewChirp is operating.

## Memory records

Read request:

```text
MRnnnnn;
```

Memory answer fields:

- five-digit memory number
- nine-digit frequency in Hz
- clarifier direction and four-digit offset
- RX and TX clarifier flags
- operating mode
- VFO/memory/QMB selector
- tone mode
- two reserved digits
- simplex/plus/minus shift

Write request:

```text
MWnnnnnFREQUENCY+CLARIFIERRXCLARTXCLARMODEMEMORYTONERESERVEDSHIFT;
```

`MW` is a set-only command in the CAT reference (Set O, Read X, Answer X).
Like every FTX-1 set command it returns nothing when accepted and `?;` when
the command is malformed or refused. NewChirp sends it without waiting,
checks briefly for `?;`, and then confirms the write with `MRnnnnn;`.

Field P3 is the clarifier direction and offset (`+0000` to `+9990` Hz). It
is not the repeater offset. NewChirp always writes `+0000`, `00` for RX/TX
clarifier off, and selects the repeater direction only through P10; the
radio applies its band-plan offset.

Memory names use:

```text
MTnnnnnNAME;
```

The tag field is 12 characters; NewChirp pads shorter names with spaces.
`MT` with a tag is a set command and is not answered.

## Tones

The active main-channel memory is read with `MC0;`. Selecting a main-channel
memory uses `MC0nnnnn;` and has no protocol response. The driver sends the
selection without waiting, then uses `CT` to report the CTCSS/DCS mode and
`CN` to report the tone number. The previously active channel is restored
after reading or writing the tone.

The 2026-11-08 1.0.48 field trace showed that the previous implementation sent
the invalid query `MC;`, which the FTX-1 rejected, and then incorrectly waited
for a response to the no-response `MC0nnnnn;` set command. The corrected path
uses `MC0;` for the query and treats `MC0nnnnn;` as send-only.

`CT0n;` and `CN0kiii;` set commands are likewise silent. The 2026-11-28
1.0.79 field trace (mailbox UID 1107) showed `ID` answered, `AI0;` silent,
and the first `MW` silent; the driver had waited for an answer and stopped.
`AI0;` is now send-only too.

The 2026-12-02 1.0.82 field trace (mailbox UIDs 1206/1207) wrote three TSQL
repeaters: frequency, name and shift stuck, but every tone read back as none.
Two errors against the FTX-1 CAT reference (CAT OM 2507-B):

- `CN` reads take both P1 and P2: `CN00;` (CTCSS) or `CN01;` (DCS), answered
  `CN0 P2 iii;`. The driver sent `CN0;`, which the radio refuses with `?;`.
- MR/MW P8 numbers the CTCSS modes the opposite way from `CT`: P8 `1` is
  CTCSS ENC/DEC and `2` is CTCSS ENC, while `CT0 1` is ENC and `CT0 2` is
  ENC/DEC. The driver wrote Tone and TSQL swapped in `MW`.

The driver now takes the squelch type from MR P8, reads only the tone number
with `CN00;`/`CN01;`, and writes P8 with the MR/MW numbering. Whether `CT`/`CN`
sent to a selected memory are stored in that memory (rather than only in its
memory-tune state) is still unconfirmed on hardware.

`CT`/`CN` only change the main side's working state (macOS 1.0.92, mailbox
UID 1442), and `AM` copies the whole main side into the memory last
selected with `MC`. `MC` does not switch the main side to memory mode, so
with the radio on its VFO, `AM` wrote the VFO's frequency and mode into
memory 1 (macOS 1.0.93, mailbox UIDs 1459/1461). There is no CAT command
that stores only a tone number in a memory. NewChirp now sends no `AM`,
`MA`, `CT` or `CN` while writing and reports channels whose stored tone
differs.

Yaesu's documented 50-entry CTCSS table and 104-entry DCS table are included
in the driver.

## Implemented fields

- frequency
- memory name
- every MR/MW mode code (P6); an unchanged mode keeps its own code
- standard band-dependent repeater shift
- CTCSS encode-only, CTCSS encode/decode, and DCS

The radio does not expose an arbitrary split through the basic `MR`/`MW`
record, so nonstandard repeater splits are not represented. Optional
signalling, scope settings, and radio-wide menu settings are not edited.

## Remaining validation

1. Confirm the true empty-memory `MR` response on hardware.
2. Confirm that `MW` with a zero frequency removes or blanks a memory without
   affecting adjacent records.
3. Compare CTCSS/DCS selection and standard repeater shifts against the radio
   display.
4. Make one controlled memory edit, write it, read it back, and verify it on
   the radio before declaring hardware-tested support.
