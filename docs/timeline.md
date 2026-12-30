# Under ten hours to the save acknowledgement

**9 hours, 59 minutes, 1 second to save. 10 hours, 9 minutes, 43 seconds to a confirmed boot.**

The clock starts with the first question about the monitor on 30 December 2026. All times are local (UTC+8). These are elapsed times including breaks, soldering and a detour testing the backup programmer on a DVD player flash chip.

| Time | Milestone | Evidence |
|---|---|---|
| 05:14:36 | First report of the HDMI cold-boot hang | Conversation timestamp |
| 05:14:49 | First display capture through the VGA adapter | File timestamp |
| 05:16:10 | Direct HDMI connected after boot | Conversation |
| 05:24:03 | Early parser experiment with the suspect timing cleared | Emulator log |
| 07:08:03 | First complete 512 KiB SPI image over HDMI | Two matching reads |
| 07:27:17 | Final 100 Hz EDID produced | File timestamp |
| 09:49:02 | Brightness changes produced WP# pulses | ESP32-S3 trace |
| 10:32:20 | All 256 bytes survived a RAM round trip with no WP# edges observed | DDC/CI and ESP32-S3 logs |
| 15:11:43 | Fresh backup before saving | Two matching reads |
| 15:13:36.967 | Single save authorized | Host log |
| 15:13:37.220 | Monitor replied `00 13 00` | Host log |
| 15:13:41.245 | Live HDMI still returned the factory EDID | DDC read |
| 15:13:44.043 | Saved override matched all 256 bytes | Service readback |
| By 15:20:32 | After the monitor restart, HDMI served the new EDID three times | Readback posted in conversation |
| 15:24:19 | Kernel started after the successful cold boot | System boot timestamp |
| 15:28:37 | GRUB photo shared | Message timestamp |
| 15:41:29 | Final SPI capture confirmed slot zero at `0x7FE00` | Two matching reads and [comparison](evidence.json) |

The boot timestamp is an upper bound on when POST completed. The photo timestamp records when we shared the result. The save time uses the monitor's acknowledgement rounded to the nearest second.

## Bench numbers

- **4 MiB** of SPI payload across four full captures, each read twice.
- **42 bytes** changed between the factory and repaired EDIDs.
- **13.158 ms** total WP# high time across pulses of 1,218, 9,949 and 1,991 µs during the save. Six edges observed, zero reported losses. This measures the pin, not the duration of flash programming.
- **4,096 of 4,096 bytes** in the final sector matched the first-save prediction.
- **10h 26m 53s** from the first question to the final flash capture.
- **One rainbow LED** on the ESP32-S3, retained for good luck. No control group.
