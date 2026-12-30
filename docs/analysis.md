# The 54 MHz mode with no pixels

The monitor worked at 100 Hz once the operating system was running. The failure happened earlier, when the PC started with HDMI attached. Changing cables and ports did not resolve it. A VGA adapter let the machine boot. That gave us two sets of display data to compare.

## One descriptor survived both checksums

Three direct reads of I²C address `0x50` returned the same 256 bytes. We found the identical sequence at SPI offset `0x40874`. Each 128-byte block summed to zero modulo 256.

At EDID offset `0xBC` (flash offset `0x40930`), the fourth detailed timing descriptor across both blocks contained these 18 bytes.

```text
18 15 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 FF
```

The little-endian clock field is `0x1518` or 5,400 in units of 10 kHz. A nonzero clock identifies a timing descriptor. Here both active dimensions and blanking intervals are zero. Any refresh-rate calculation must reject this timing before dividing by either total. A valid block checksum says nothing about those fields.

## Reproducing a plausible failure

We ran an x86-64 AMD Graphics Output Protocol parser in Unicorn with a mapped PE image. Entry RVA was `0x9EC8`. The test isolated the parser from the rest of the firmware and the HDMI hardware.

| Input | Horizontal totals in parse order | Result |
|---|---|---|
| VGA adapter | 2200, 858 | Returned |
| Factory HDMI | 2200, 2080, 2080, **0** | CPU exception at `DIV ECX`, RVA `0xA2D8` |
| Repaired HDMI | 2200, 2080, 2080 | Returned |

The AMD image came from a separate source. We could not read the installed RX 570 ROM. This experiment demonstrates a failure mechanism in the tested parser. We have no instruction trace from the affected PC and no evidence about how the descriptor entered production.

## Exact repair

All offsets below are relative to the 256-byte EDID. Ranges include both endpoints.

| Offset | Operation | Reason |
|---|---|---|
| `00–7F` | Preserve the entire base block | Keep the preferred 60 Hz mode and display identity |
| `82` | Change `18` to `1B` | Start CTA timings three bytes later |
| `98–9A` | Insert `E2 0D 81` | Video Format Preference Data Block referencing the first DTD |
| `9B–BE` | Copy the original `98–BB` from the unmodified input | Preserve the two valid CTA timings byte for byte |
| `BF–FE` | Zero-fill | Remove the malformed timing and pad the remaining space |
| `FF` | Recompute CTA checksum, `49` becomes `02` | Restore the block checksum |

We originally considered replacing the embedded EDID in place. The preference block kept the total byte sum unchanged, a constraint from that earlier design. The actual repair used the firmware's separate override slot. Only 42 of the 256 bytes differ between the two EDIDs.

The 100 Hz timing is exact. A 234 MHz clock divided by 2,080 pixels per line and 1,125 lines per frame gives 100 frames per second. The other detailed timings are 60 Hz and approximately 74.573 Hz.

The repaired EDID still fails full `edid-decode --check` conformance. The factory speaker/audio inconsistency, missing Video Capability Data Block, VIC 22 horizontal frequency outside the declared range and a serial-number warning remain. We left unrelated capabilities alone.

## What persisted

The [before/after comparison](evidence.json) found the override once, at `0x7FE00`. The factory copy remained at `0x40874`. The monitor initially still served the old bytes over HDMI. Following a full monitor power cycle including HDMI disconnection, the DRM copy and three direct reads matched the override. The PC subsequently booted to GRUB over HDMI.

The service menu displayed `B76E`. The big-endian word at `0x78FFE` and `sum(image[:0x70000]) & 0xFFFF` both yield that value before and after the save. Ending at `0x60000` also works because the intervening 64 KiB of erased bytes contribute zero modulo 65,536. These samples alone cannot distinguish the two boundaries.

## Reference SHA-256 values

```text
Factory EDID   54ec0565574781800096ccb4a881ab12a210bca08d9ece5d3ec561830030f0c3
Repaired EDID  63d4bd167c87ef3fa98aa195651930da7006ff40987466dba3f14cce787f60bc
AMD GOP image  29075fa52348435255d5b3159bea60a1bb9c58fbdb7ad0f1501e1f90dda10241
```

See the [protocol notes](protocol.md) for the readback paths and the limits of the slot model.
