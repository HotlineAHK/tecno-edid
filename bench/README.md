# TECNO AXS24BC1 V001 test bench

These templates come from an experiment on one monitor. Local paths, the ESP32 serial number and the second display’s identity have been removed. The templates pin the SHA-256 hashes of the factory and corrected EDIDs. The save workflow also checks the first `0x7A000` bytes of the firmware image. A model name alone cannot establish compatibility.

**Read the [protocol notes](../docs/protocol.md) first.** Entering ISP can blank or restart the display. Interrupting a save can leave a corrupt record. Before testing on hardware, keep an independent backup and verify a recovery method. We did not test recovery of this monitor with an external programmer.

## Offline check

Run this command from this directory with Python 3.10 or later.

```sh
python3 -I -S configure.py
```

The check renders a synthetic profile in memory, compiles all ten templates, verifies three SHA-256 dependency links and tests rejection of invalid settings. It opens no device files. Each `.py.in` file exits immediately if run directly. The generator never runs the generated programs. We used the original local scripts on hardware and tested the templated versions offline only.

## Files

| Files | Bench operation |
| --- | --- |
| `tecno-live100` | Compares the DRM EDID with three direct HDMI reads at 0x50. |
| `tecno-get7b` | With the factory EDID active, checks the saved override status and reads the data if valid. This request reloads the temporary buffer. |
| `tecno-dump` | Moves video to the secondary display, waits for BurnIn confirmation and reads SPI over HDMI twice in opposite directions. Saves a file only if both reads match. |
| `tecno-compare-wp` | Runs `tecno-dump` while logging WP# and compares the dump with your `reference.bin`. |
| `wp-ram` → `tecno-ram-only` | Tests a 256-byte round trip through RAM without sending a save command. |
| `wp-save100` → `tecno-save100` | **The only pair that writes a persistent EDID.** Restricted to slot 0 of an empty sector. |
| `tecno-after100` | Reads the flash again after saving. Accepts either known EDID and compares the dump with `before.bin` and the predicted slot 0 layout. |
| `WPscope/WPscope.ino`, `wp-log` | Monitors WP# on ESP32-S3 GPIO4 and runs a rainbow LED on GPIO48. Use only one serial reader at a time. |

## Private configuration

Copy the [blank profile](profile.example.json) outside the repository. All values are strings. GNOME and Linux DRM can number outputs differently.

| Field | What to check |
| --- | --- |
| `TARGET`, `AUX` | Connector directory names for two active HDMI displays under `/sys/class/drm`, in the form `cardN-HDMI-A-M`. The scripts call the secondary display LG. |
| `BUS` | Canonical path of the target connector’s `ddc` link under `/sys/devices`, ending in `i2c-N`. It must match the corresponding i2c-dev device path. |
| `TARGET_OUT`, `AUX_OUT`, `AUX_MODE` | Two `HDMI-N` names from `gdctl show` and a supported secondary display mode with a decimal refresh rate. The scripts restore the configured dual-display layout. They do not capture your original desktop layout. |
| `AUX_SHA` | SHA-256 of the secondary display’s full binary EDID. |
| `SERIAL` | Leave empty to omit all serial wrappers and persistent writes. Otherwise supply the stable ESP32-S3 path under `/dev/serial/by-id/usb-…`. |
| `REFERENCE_SHA` | SHA-256 of an independent baseline dump named `reference.bin`. An empty string omits the WP# comparison and save pair. |
| `BEFORE_SHA` | SHA-256 of the last verified dump taken before the write. Keep a separate copy named `before.bin`. An empty string omits `tecno-after100`. |

After filling in the profile, generate a private copy for review without executing any of the programs.

```sh
python3 -I -S configure.py --profile ~/tecno-local.json --dest ~/tecno-review
```

Choose a new directory outside the repository. The generator computes dependency hashes after filling in the profile fields. It omits persistent write scripts by default. The `--include-save` flag includes them for review. A new copy does not inherit the previous attempt marker. **Never regenerate scripts to bypass this lock.**

Keep local data alongside the generated scripts. The comparisons use `AXS24BC1-HDMI.bin` and `AXS24BC1-EDID-100Hz.bin`. A dump with WP# logging produces `TECNO-AXS24BC1-YYYYMMDD-HHMMSS.bin` and `WP-ISP-*.log`. The save workflow requires matching hashes, a dump less than 30 minutes old with a completed WP log, both matching pass hashes and zero recorded WP# activity or losses, an empty AA sector, a successful RAM check, user confirmation and stable WP# before the command.

Authorization creates `TECNO-SAVE100.attempt`. If the reply is lost, the write may already have succeeded. **Do not retry.** Verify the flash contents and the live HDMI EDID separately. In our experiment, the new EDID appeared on HDMI only after disconnecting both power and HDMI and reconnecting them.

## Checking the generated reader

For a standalone firmware dump, leave `SERIAL`, `REFERENCE_SHA` and `BEFORE_SHA` empty. The generated `tecno-dump.py` expects the exact factory EDID. Run this layout check as a desktop user from the generated directory before considering ISP.

```sh
python3 -I -S tecno-dump.py --check
```

This checks DRM state and validates GNOME layouts without issuing ISP commands. The standalone reader restores the target at 1080p 60 Hz. The WP comparison wrapper and post-save reader request 1080p 100 Hz. The auxiliary screen keeps the configured mode in all three cases. After repair, use the post-save reader with a verified baseline for comparison. Keep the original attempt marker even when generating a separate read-only directory.

## Environment and limitations

- Linux with i2c-dev, GNOME with `gdctl`, Python 3.10+, pySerial for the wrappers and sudo for selected I²C operations. Dependency hashes detect accidental changes. Review every source file before running privileged code and restrict access to the generated directory.
- Arduino-ESP32 3.3.12, ESP32-S3, USB Hardware CDC on boot and 4 MiB flash. We used a high-impedance GPIO4 input with no pull resistor and a shared ground. WP# transitions alone cannot establish what was written. Verify by reading back the data.
- Keep generated scripts, profiles, logs and dumps private. They may contain device identifiers and factory settings.
