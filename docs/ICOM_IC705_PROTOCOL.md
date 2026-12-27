# Icom IC-705 CI-V memory protocol

Driver: `drivers/newchirp_icom_ic7110.py`, class `IcomIC705Radio`
(experimental, read and write).

No physical IC-705 has been tested with NewChirp. The frames, record, limits
and write policy are the IC-7110's; see `docs/ICOM_IC7110_PROTOCOL.md`. This
file lists the evidence and what differs.

## Evidence

| Item | SHA-256 |
| --- | --- |
| IC-705 CI-V Reference Guide (`IC-705_ENG_CI-V_6.pdf`, icomjapan.com manual 3064) | `36876db53a4dec7a9d74133ac4546bd161bcb6d56ee7c79668ff00cf1f92ea9c` |
| IC-705 Basic Manual (`IC-705_ENG_Basic_10.pdf`, manual 3060) | `a7658124970109bfba356e8a55366dac5cbb89ee7fd54039d165be56f684c085` |
| IC-705 Advanced Manual (`IC-705_ENG_Advanced_5.pdf`, manual 3063) | `a74132ac4810f309f0f15bf249006d49fe7033b0ffb7bf803cf463fe4284ecb4` |
| CS-705 1.30 `Cs705_ver130.zip` (firmware_driver 4423) | `6740a996d6307577b949a0d657591aab3f75b34d91431c3f6219f284ad50403b` |
| `CS705.exe` (32-bit, InstallShield `data1.cab`) | `e9439e1413e1258be77e6ef2188b72276dd714642e3858f4690e5d45653aeca3` |

None of these files are committed. CS-705 was inspected statically and never
run; its clone transport was not traced.

## Checks

- Guide p. 18 gives the same 115 bytes at the same offsets as the IC-7110:
  group, channel, split/Select, 47-byte receive and transmit blocks, name.
  Mode, frequency and offset encodings (p. 17), tone and DTCS (p. 22), CSQL
  and call signs (p. 23) also match.
- wfview (an open-source IC-705 control program) independently lists the same
  field offsets in `rigs/IC-705.rig`. Read as a reference; no code was copied.
- CS-705's three factory images hold four 83-byte Call channels right after
  exactly 500 records of the same size. The Basic Manual specifies 500
  channels in 100 groups and four Call channels.
- Receive coverage in the Basic Manual: 0.030-199.999999 and 400-470 MHz.

## Differences from the IC-7110

- Address `A4` (Basic Manual, CI-V Address).
- One [microUSB] port with two serial ports. "Serial Port A (CI-V)" is used.
  USB Echo Back defaults to OFF and CI-V Transceive to ON; both are handled.
- The memory tone field documents only 0 off, 1 TONE, 2 TSQL, 3 DTCS. The
  radio also has DTCS(T), TONE(T)/DTCS(R), DTCS(T)/TSQL(R) and
  TONE(T)/TSQL(R), which command `16 5D` numbers 06-09. The IC-7110 memory
  record uses 4-7 for them. How an IC-705 memory stores them is unknown, so
  the desktop driver shows such a channel with a comment and never rewrites
  it, and does not offer cross tones. The Web Programmer keeps the stored
  value unless the tone is edited.

## Not confirmed

- Everything on a physical radio, including the blank-slot reply.
- The memory codes for cross tones: a read of one such channel settles it.
- Bluetooth and WLAN connections, radio settings (`1A 05`), group names, scan
  edges and D-STAR lists are not supported.
