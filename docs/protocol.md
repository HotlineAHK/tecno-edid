# HDMI EDID on the TECNO AXS24BC1

We tested one monitor with a MediaTek MT9700 controller, firmware V001 dated 2025-07-14, and a 512 KiB FM25Q04B SPI NOR flash chip. This document covers measurements and firmware analysis for that revision. Byte values in tables are hexadecimal. I²C addresses are 7-bit. Instruction offsets are relative to the start of the flash image.

**Saving changes the contents of flash.** A lost reply, the old EDID still appearing on HDMI, or a verification error can all occur after a successful write. Never retry a save automatically. Even units with the same model number may use different commands or storage layouts.

## Three ways to read the EDID

| I²C address | Data source | What the result tells you |
|---|---|---|
| `0x50` | Two 128-byte EDID blocks at offsets `00` and `80` | Which EDID the video source can read right now |
| `0x37` | Extended DDC/CI messages, VCP `7B` | What the staging buffer or saved record contains |
| `0x49` | SPI via the controller’s in-system programming (ISP) interface | Where the record resides and which bytes changed on the chip |

The DRM copy of the EDID in sysfs may be cached. For each direct block read at `0x50`, we used two I²C messages with a repeated START between setting the address pointer and reading the data. The first message carried only the one-byte pointer, with no EEPROM data. We compared all 256 bytes across three independent reads.

## DDC/CI framing

Send a request to `0x37`, then read the reply in a separate transaction. Let `P` be the payload and `L = 0x80 | len(P)`. The function `xor(seed, ...)` starts with the seed and XORs in each subsequent byte.

| Direction | I²C bytes after the address phase | Final byte |
|---|---|---|
| Request | `51 L P X` | `X = xor(0x6E, 0x51, L, P)` |
| Reply | `6E L P X` | `X = xor(0x50, 0x6E, L, P)` |

The reply frame is `(L & 0x7F) + 3` bytes long. Ignore any trailing bytes. Check the prefix, the high bit of the length byte, a nonzero payload length, frame completeness, XOR checksum, and payload format. We requested 11 bytes for most replies and 25 for chunk reads. We waited 60 ms before each request and 100 ms before reading the reply, extending the latter delay to 250 ms for the save command. These timings worked on our setup. We did not establish minimum delays.

### Example of reading a saved EDID

| Meaning | Complete frame |
|---|---|
| Request to load the record into RAM | `51 85 01 7B 00 14 02 D6` |
| No valid record | `6E 85 00 14 02 01 00 AC` |
| Valid record found | `6E 85 00 14 00 01 00 AE` |

**Command `14` replaces the contents of the staging buffer.** Do not issue it between uploading a candidate to RAM and checking that candidate with `15`. Status `02` alone cannot establish that the sector is erased. An incomplete or corrupt record may produce the same result.

### Extended VCP 7B

The table below shows payloads only. The subcommand field occupies two bytes. Selector `02` identifies HDMI. `HH LL` is the big-endian offset from the start of the EDID, `N` is the byte count, `D` is the data, and `S` is the status. We tested 16 chunks of 16 bytes each (`N = 10` in hex), with offsets from `00 00` through `00 F0`.

| Operation | Request | Reply |
|---|---|---|
| Load the stored record into RAM | `01 7B 00 14 02` | `00 14 S 01 00` |
| Read a RAM chunk | `01 7B 00 15 02 HH LL N` | `00 15 S HH LL N D` |
| Clear the buffer and set the length to 256 | `03 7B 00 11 02 01 00` | `00 11 S` |
| Send a chunk to RAM | `03 7B 00 12 02 HH LL N D` | `00 12 S HH LL N` |
| **Save to SPI NOR** | `03 7B 00 13 02` | `00 13 S` |

Status `00` means success. Error codes depend on the command. From the firmware path for `13`, we infer that `01` indicates a selector problem, `02` a failed checksum before the save, and `03` a failed verification afterward. On hardware, we observed only the success reply for `13`.

With normal video active, we tested RAM staging and readback, then saved the corrected EDID once. For the full comparison before saving, we used `15` without `14`. To verify the persistent record after saving, we issued `14` followed by `15` for every chunk. The saved data matched immediately, while `0x50` still returned the factory EDID. After disconnecting and reconnecting both monitor power and HDMI, all three direct reads returned the corrected bytes.

## Firmware analysis

| File offsets | Finding |
|---|---|
| `0x2920C`, `0x28EB8`, `0x2917E` | Main dispatcher and the Get/Set paths for `7B`. Jump tables at `0x466A4` and `0x46730`. |
| `0x28C52`, `0x2856B`, `0x285FF` | Initialize, write, and read the staging buffer at RAM address `0xB0001FEC`. |
| `0x279AB–0x279CB` | The timeout clears flag `0x20`. We found no save operation on this path. The counter starts at 500. The tick duration is unknown. |
| `0x29070`, `0x29058`, `0x2E147` | The firmware checks the sum over the full length modulo 256, then passes the HDMI EDID to storage as a 256-byte record of type 6. |
| `0x28F2B`, `0x29147` | After saving, the firmware checks the header and individual block checksums. It compares only the final byte against the original buffer. We therefore compared every byte on the host. |
| `0x14014`, `0x13FB2` | At startup the header check determines whether to use the saved or factory EDID. A valid header can still accompany invalid timings. |

A separate `0xCC` dispatcher at `0x2A308` shares opcodes with the [fwupd MediaTek plugin](https://github.com/fwupd/fwupd/blob/2.1.10/plugins/mediatek-scaler/fu-mediatek-scaler.rs). Compatibility with that updater remains unverified. Only VCP `7B` was used to save the EDID.

## Reading flash through ISP

On our setup, reads worked with the TECNO video signal disabled while the monitor cycled through colors in BurnIn service mode. A second display remained active. Entering ISP can freeze the screen. Even a read-only session changes controller state and ends with a reset request. A single `FF` reply from `0x49` does not establish ISP support.

| Step | Transaction at `0x49` |
|---|---|
| Enter ISP | ASCII `MSTAR` |
| Identify flash | `10 9F`, then pointer `11` and a repeated START to read three bytes. The observed ID was `A1 40 13`. |
| Read a block | `10 03 A2 A1 A0`, with a three-byte address, most significant byte first. Then pointer `11` and a repeated START to read 128 bytes. |
| End each SPI command | `12` |
| Request a reset on exit | `24` |

The first pass read blocks in ascending address order and the second in descending order. We assembled both images by offset and compared them in full. The only SPI instructions used in this mode were `9F` and `03`. We did not test erasing, changing status registers, or programming through ISP.

## WP# measurements

An ESP32-S3 with GPIO4 configured as an input with no internal pulls recorded three high pulses during the save. They lasted 1218, 9949, and 1991 µs, with low intervals of 22 and 6 µs between them. The hardware counter and interrupt handler each registered six edges, with no reported losses. The line ended low. We saw no edges in the separate RAM-only test.

The waveform is consistent with the sequence “temporary marker → data → active marker.” We did not decode SPI traffic during the save. WP# alone cannot identify the command or address, or prove that no write occurred.

## HDMI record journal in SPI NOR

**Verified on hardware.** Before the save, the sector at `0x7F000` began with tag `AA`, followed by 4095 bytes of `FF`. After the save, the entire sector matched the slot 0 prediction. The 250 changed bytes consisted of one marker and 249 data bytes. Seven bytes of the EDID already matched the erased value `FF`. Another 1093 bytes changed in the settings journal sector at `0x7B000`. We did not establish the cause of each of those changes.

| Offset | State after saving |
|---|---|
| `0x40874–0x40973` | All 256 factory bytes unchanged |
| `0x78FFE–0x78FFF` | `B7 6E`, matching the low 16 bits of the byte sum over `[0x00000, 0x70000)` |
| `0x7F050–0x7F052` | Changed from `FF FF FF` to `22 FF FF` |
| `0x7FE00–0x7FEFF` | Exact match for the corrected EDID. The CTA extension begins at `0x7FE80`. |
| `0x7FF00–0x7FFFF` and the sector at `0x70000` | Unchanged |

**Inferred from code and modeling only.** At `0x2BC76` and `0x2BD0F`, reads look for the first `22` marker. Saves look for the first `FF` or `AA`. A record marker of `AA` indicates a write in progress and has a different role from the sector tag. After writing the data, the firmware sets the marker to `22`, then clears the previous marker to zero. An interrupted save can leave partial data or two active markers.

At `0x2E295–0x2E2A6` and `0x2BE47–0x2BE58`, the offset calculation truncates the result to 16 bits. At `0x2D605–0x2D620`, the firmware sets the high byte of the SPI address separately.

```text
offset = (0xF000 + 0xE00 + slot * 0x100) & 0xFFFF
address = 0x70000 | offset
```

Indices 0, 1, and 2 yield `0x7FE00`, `0x7FF00`, and **`0x70000`**, respectively. The last address falls outside the journal sector. In the model, cleanup using a spare sector begins only on the next save. We tested only index 0 on hardware.

We found no dedicated DDC/CI command to delete the record. Saving the factory bytes in the second slot worked only in simulation and would restore the original defect. If the result is ambiguous, stop writing and compare a fresh flash image with the backup. Do not rely on the monitor’s factory reset menu for recovery.
