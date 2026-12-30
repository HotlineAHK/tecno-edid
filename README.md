# tecno-edid

**From a 0×0 video mode to a working cold boot. Repairing HDMI on a TECNO AXS24BC1 and Radeon RX 570 while keeping 1080p at 100 Hz.**

[Root cause investigation](docs/analysis.md) · [DDC/CI protocol](docs/protocol.md) · [Lab timeline](docs/timeline.md) · [Flash comparison](docs/evidence.json) · [Bench tools](bench/README.md)

With a TECNO MegaView SE AXS24BC1 connected over HDMI, the machine hung before the bootloader appeared. Booting through a VGA adapter worked. Plugging in HDMI once Fedora was running also worked, even at 100 Hz.

Both EDID blocks passed their checksums. The last detailed timing descriptor still advertised a 54 MHz pixel clock with **zero active pixels and zero blanking**. An AMD firmware parser reproduced a divide error on that input in emulation.

We used vendor VCP code `0x7B` over HDMI to save a corrected EDID in the monitor. After disconnecting both monitor power and HDMI, reconnecting them and starting the PC, we saw GRUB. The original factory EDID remained intact. We never flashed the GPU.

![The final 4 KiB sector matched our prediction byte for byte. The first slot holds the override at 0x7FE00.](docs/first-save.svg)

**9h 59m 01s** from the first question to the save acknowledgement. **10h 09m 43s** to kernel startup after a cold boot. [The clock](docs/timeline.md) includes breaks, a DVD player detour and a rainbow LED for luck.

> [!WARNING]
> We tested one monitor with an MT9700, firmware V001 dated 2025-07-14 and an FM25Q04B. We made **one persistent save into an empty journal**. Our model predicts that the third slot falls outside the journal sector. Never retry a save just because the reply is missing or HDMI still reports the old EDID. Our monitor initially did exactly that after a successful save.

## Try it offline

Python 3.10+ and the standard library are enough. These commands need no hardware, root privileges, network connection or proprietary files.

```sh
python3 -m unittest discover -s tests -v
python3 research/slots.py
python3 -I -S bench/configure.py
```

The optional hardware-fixture test skips without private files. The slot simulation deliberately produces a sixth-write `MISMATCH` with alternating test data. That result illustrates a possible failure mode. It gives no safe write count. The last command checks the lab templates offline.

## Inspect your EDID

On Linux, choose the connected monitor under `/sys/class/drm/`. Replace the example connector below with your own. The kernel may cache this copy.

```sh
mkdir -p private
cp /sys/class/drm/card1-HDMI-A-2/edid private/monitor.bin
python3 tecno.py inspect private/monitor.bin
```

In our factory sample, the descriptor at `0xbc` has zero horizontal and vertical totals and a null frame rate. The inspector handles a 256-byte EDID with one CTA extension. Use `edid-decode --check` for broader conformance checks.

```sh
python3 tecno.py repair private/monitor.bin private/fixed.bin
python3 tecno.py inspect private/fixed.bin
```

**Repair only creates a new 256-byte file.** It refuses to overwrite a file and accepts only our exact factory SHA-256. Even a different serial number requires independent review. A monitor already reporting the fixed profile needs no further repair.

## What we verified

| Test | Result |
|---|---|
| Emulated AMD GOP parser | Divide error with the factory HDMI EDID. Normal return with the corrected timings. |
| RAM round trip | 256/256 bytes matched. No WP# edges observed. |
| Save | Reply `00 13 00`, three WP# pulses and a 256/256 match on readback. |
| HDMI after monitor restart | Three direct DDC reads and the Linux DRM copy matched the new EDID. |
| SPI flash comparison | 249 data bytes and one tag changed in sector `0x7F000`. Another 1,093 bytes changed in the settings journal at `0x7B000`. |
| First-slot prediction | All 4,096 bytes matched. Sector `0x70000` remained unchanged. |

## Compare two private captures

```sh
python3 tecno.py inspect private/before.bin
python3 tecno.py compare private/before.bin private/after.bin
python3 research/tables.py private/before.bin
TECNO_PRIVATE=private python3 -m unittest discover -s tests -v
```

Supply two full 524,288-byte SPI images. For a flash image, `inspect` shows the embedded factory EDID, slot hash and tags. The active HDMI data can differ. The comparison predicts the first save from the earlier image and lists changed sectors separately. Exit codes are 0 for a match, 1 for a mismatch and 2 for invalid input. See the [actual comparison](docs/evidence.json) and [dispatcher tables](docs/tables.json).

## Hardware and scope

The [protocol notes](docs/protocol.md) distinguish live DDC, DDC/CI staging and ISP reads. The [bench directory](bench/README.md) contains Fedora/GNOME script templates and an ESP32-S3 WP# observer. Read the limitations before connecting hardware. We used a second display while the TECNO video signal was off. Probing WP# required opening the monitor and soldering. We have not tested external programmer recovery on this monitor.

We welcome read-only reports with the monitor revision, GPU, cold-boot behavior and anonymized timings. Please keep full dumps, serial numbers and raw logs private. The exact failure inside this card and the prevalence across other production runs remain open questions.

[MIT license](LICENSE) for project code and documentation. No vendor firmware, GPU ROMs, device EDID binaries or third-party tools are bundled. This is independent research.
