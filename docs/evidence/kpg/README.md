# KPG-23D / KPG-32D evidence (2026-11-26)

Files saved by the OEM programmers running in QEMU, with known values
typed in, and a byte log of a KPG-32D write against a simulated radio. See
`docs/KPG23_PROTOCOL.md`.

| File | What it is |
| --- | --- |
| `sample.u1f` | KPG-23D, TK-350 160ch 450-470 MHz; RX 460.0125 / 462.5625; default test frequencies at 0x0B00 |
| `sample.u4f` | KPG-23D, TK-350 160ch 400-430 MHz; default test frequencies |
| `uhf359.fdt` | KPG-32D, TK-359 450-470 MHz; 460.0125/465.000 and 455.500 simplex |
| `kpg32d_write_uhf359_2026-11-26.log` | KPG-32D "Write to radio" of `uhf359.fdt`: 10 `Z` fill frames, 13 `X` frames each followed by the `03` commit, `E`; result byte-identical |

The KPG-23D write log was overwritten during a follow-up NAK test; its
results (26 blocks, 0xFC00-0xFCFF skipped, byte-identical) are recorded in
`docs/KPG23_PROTOCOL.md` and the driver ledger.

## 2026-12-17: channel tables, QT/DQT, names, TX off

Saved by KPG-23D 1.01 / KPG-32D 1.00 in QEMU, each step from the previous
file (hashes and steps in `docs/KPG23_PROTOCOL.md`, "Channel tables,
QT/DQT, names and TX off"). `test/kenwood_kpg23_driver_test.py` replays
every step through the driver and compares the result byte for byte.

| File | What it is |
| --- | --- |
| `kpg23d_t1_dqt.u1f` | DQT D023N/D023I, D754N/D754I |
| `kpg23d_t2_add.u1f` | Signal DTMF on ch1; ch3 and ch20 (group 2) added; D411N/D411I |
| `kpg23d_t3_del.u1f` | ch20 deleted |
| `kpg23d_t4_add5k.u1f` | ch4 added at 461.005 (5 kHz) |
| `kpg23d_t5_del5k.u1f` | ch4 deleted |
| `kpg23d_t6_basic.usb` | Model TK-350 (32ch), Sp tune; ch16 and ch17 added |
| `kpg23d_t7_scn_2tone.usb` | ch2 Scn Del and Signal 2ToneA |
| `kpg23d_t8_g3c12.u1f` | from t5: group 3 ch12 (ch44) added |
| `kpg32d_a1_edit.fdt` | from `uhf359.fdt`: QT/DQT, rename ABCD, TX off, ch3 added |
| `kpg32d_a2_gap.fdt` | ch3 renamed XY, ch6 added (gap at 4-5) |
| `kpg32d_a8_ch12_108.fdt` | from a1: ch12 and ch108 added (default names) |

Steps on an owner's TK-359 file (mailbox UID 1093) are recorded in the
protocol notes by their bytes and hashes only; the files stay local.
