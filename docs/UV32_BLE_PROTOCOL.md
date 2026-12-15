# Baofeng UV-32 Bluetooth programming (OEM app)

Evidence: static analysis only (jadx). No OEM capture and no physical-radio
test yet.

- Source: Baofeng's official download page, file
  `Baofeng_UV-32_APP_Programmer_v1.4.7.zip` (S3 `baofeng.s3.amazonaws.com`,
  27,788,111 bytes, SHA-256
  `55d53896e9332170059100a6e2ef4f903d274df517f3b97f705dc36b532eeef6`).
- APK inside: `Baofeng UV-32 App.apk`, SHA-256
  `a7857a17927e97f053e6cb167fc070c9e5f2ca85975738d0e5b34df88b470e28`,
  package `com.silictec.kdh.radio` 1.4.7, label "Radio Frequency
  Programmer", signer `OU=KDH, L=QZ, C=China` (cert SHA-256
  `f47fb2ec…2e35b`).
- The owner (mailbox UID 1470) named Baofeng's Play Store app "Ola Radio"
  (`com.aewt.app.friends`). That APK was not obtained: APK mirrors sit behind
  a bot check. The KDH app above is Baofeng's own UV-32 app programmer.

## Model entry

`DeviceUtil`: `new DeviceBean("UV32Pro Series", "BF-UV32PRO", 100, 2)`;
`GetDeviceID()` maps `BF-UV32PRO` to device type 16 (shared with the
AR-152 Pro, UV-28 Pro and UV-21 Pro handlers, `BF_AR152PRO`).
Frequency scope 100–520 MHz.

## BLE link

- Scan name: `walkie-talkie`.
- Data: characteristic `…ffe1` (write, notify). Notifications are enabled on
  `ffe1` only; every reply, including the module's, arrives there.
- Module control: characteristic `…ff31` (write). Matched by substring
  `ff31` during service discovery.
- Writes are plain `writeCharacteristic` calls; long frames are split by the
  library's `BleSendTest`.

## Module step (before any radio traffic)

This is what NewChirp mobile does not do today.

1. **Challenge** (`InterphoneUtil.generateSerialNum`): write 20 bytes to
   `ff31`: `3F 3F 3F 3F 02` then 15 random bytes in 0..98 (byte 4 is `02`
   for device type 16).
2. **Key**: the module notifies 20 bytes on `ffe1`. The app accepts either
   `generateSecretKey(serial)` or `generateSecretKey_new(serial)`; both start
   `21 21 21 21 21`:

   ```
   key[i]     (i>=5) = sum(serial[0 .. i])        % (serial[24-i] + (i-4))
   key_new[i] (i>=5) = sum(serial[19-i .. 24-i])  % (serial[24-i] + (25-i))
   ```
   (Java signed bytes; serial bytes are all < 0x80.)
3. **Baud query**: write `AT+BAUD?` to `ff31` (retried every 500 ms, up to
   3 times). If the reply (hex chars 18..32 of the notification) is
   `115200b`, go to the radio handshake. If no usable reply after 3 tries,
   the app proceeds anyway.
4. **Baud set** if different: write `AT+BAUD=7` (7 = 115200 for device type
   16) then `AT+RST` to `ff31`. The module restarts; the app rescans for
   `walkie-talkie`, reconnects to the same MAC, and writes a fresh challenge
   (step 1) before the handshake. `AT+BAUD` is persistent in the module.

Hypothesis for w-20261124-70d9 / w-20261202-dba0: the module's UART is not
at 115200, so `PROGRAMCOLORPROU` reaches the radio garbled and the only
reply is `00`. Unconfirmed until an owner tests a build that does the step
above.

## Radio sequence (device type 16)

Same as CHIRP `baofeng_uv17Pro` over USB at 115200:

| Step | Send | Expect |
|---|---|---|
| handshake | `PROGRAMCOLORPROU` | `06` |
| 2 | `46` (`F`) | any reply |
| 3 | `4D` (`M`) | `UV32PRO` (`5556333250524F`) |
| 4 | `SEND` + 21-byte key (`handshakeCode_BFUV20`, sets the encryption factor) | `06` |
| read | `52 hi lo 80` | `52 hi lo 80` + 128 bytes (264 hex chars) |
| write | `writeNewData_BFAR152` per 128-byte block | `06` |

Reads run from 0x0000 to 0xB000 in 128-byte steps, with the next address taken from
`InterphoneUtil.getValidAddr` (not yet traced for device type 16). Each step is retried up to 5 times on a bad
reply.
