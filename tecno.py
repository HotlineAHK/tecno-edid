"""Offline inspection, repair and evidence comparison for one AXS24BC1 revision."""
import argparse
import hashlib
import json
from pathlib import Path

SIZE = 0x80000
START = 0x40874
AA = 0x7F000
TAG = AA + 0x50
SLOT = AA + 0xE00
FACTORY = '54ec0565574781800096ccb4a881ab12a210bca08d9ece5d3ec561830030f0c3'
FIXED = '63d4bd167c87ef3fa98aa195651930da7006ff40987466dba3f14cce787f60bc'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate(edid):
    require(len(edid) == 256, "Expected exactly two EDID blocks")
    require(edid.startswith(bytes.fromhex("00 ff ff ff ff ff ff 00")), "Bad header")
    require(edid[126] == 1 and edid[128] == 2, "Expected one CTA extension")
    require(sum(edid[:128]) % 256 == sum(edid[128:]) % 256 == 0, "Invalid checksum")


def timing(d):
    def pair(i):
        return d[i] + ((d[i+2] & 240) << 4), d[i+1] + ((d[i+2] & 15) << 8)
    x, dx = pair(2)
    y, dy = pair(5)
    pixels = (x + dx) * (y + dy)
    clock = int.from_bytes(d[:2], 'little') * 10000
    return dict(width=x, height=y, htotal=x+dx, vtotal=y+dy, clock_hz=clock,
                interlaced=bool(d[17] & 128),
                frame_hz=round(clock / pixels, 6) if pixels else None)


def inspect(edid):
    validate(edid)
    offset = edid[130]
    require(offset == 0 or 4 <= offset <= 127, "Bad CTA offset")
    starts = list(range(54, 126, 18))
    if offset:
        starts.extend(range(128 + offset, 238, 18))
    return dict(sha256=sha(edid), profile={FACTORY: 'factory', FIXED: 'fixed'}.get(
        sha(edid), 'unknown'), detailed_timings={
            hex(i): timing(edid[i:i+18]) for i in starts if any(edid[i:i+2])})


def _transform(edid):
    validate(edid)
    require(edid[128:132] == bytes.fromhex("02 03 18 b1"), "Unexpected CTA header")
    require(edid[188:255] == b"\x18\x15" + bytes(15) + b"\xff" + bytes(49),
            "Unexpected trailing descriptor or padding")
    out = bytearray(edid)
    out[130] = 27
    out[152:155] = bytes.fromhex("e2 0d 81")
    out[155:191] = edid[152:188]
    out[191:255] = bytes(64)
    out[255] = -sum(out[128:255]) % 256
    require(sum(out) == sum(edid), "Byte sum changed")
    validate(out)
    return bytes(out)


def repair(edid):
    require(sha(edid) == FACTORY, "Unsupported input. Only the exact factory EDID is accepted.")
    out = _transform(edid)
    require(sha(out) == FIXED, "Unexpected repair result")
    return out


def _compare(before, after, target):
    require(len(before) == len(after) == SIZE, "Expected two 512 KiB dumps")
    validate(target)
    model = bytearray(before[AA:])
    model[0x50] = 0x22
    model[0xe00:0xf00] = target
    changes = {}
    for i in range(0, SIZE, 4096):
        indices = [j for j in range(i, i+4096) if before[j] != after[j]]
        if indices:
            changes[hex(i)] = dict(count=len(indices), first=hex(indices[0]), last=hex(indices[-1]))
    def find(blob):
        return [hex(i) for i in range(len(after)) if after.startswith(blob, i)]
    original = before[START:START+256]
    checks = dict(
        empty_before=before[AA:] == b'\xaa' + b'\xff'*4095,
        sector_matches_prediction=after[AA:] == model,
        factory_unchanged=after[START:START+256] == original,
        slot0_exact=after[SLOT:SLOT+256] == target,
        slot1_unchanged=after[SLOT+256:] == before[SLOT+256:],
        wrap_sector_unchanged=after[0x70000:0x71000] == before[0x70000:0x71000],
        other_regions_unchanged=before[:0x7a000] == after[:0x7a000]
            and before[0x7e000:AA] == after[0x7e000:AA],
        checksum_matches=(sum(after[:0x70000]) & 65535)
            == int.from_bytes(after[0x78ffe:0x79000], 'big') == 0xb76e)
    return dict(before=sha(before), after=sha(after), factory_offsets=find(original),
                fixed_offsets=find(target), fixed_cta_offsets=find(target[128:]),
                tags_before=before[TAG:TAG+3].hex(' '), tags_after=after[TAG:TAG+3].hex(' '),
                changed_sectors=changes, checks=checks, matches_first_save=all(checks.values()))


def compare(before, after):
    return _compare(before, after, repair(before[START:START+256]))


def load(path):
    with path.open('rb') as f:
        blob = f.read(SIZE+1)
    require(len(blob) in (256, SIZE), "Expected 256 B EDID or 512 KiB SPI dump")
    return blob


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='task', required=True)
    for name in ['inspect', 'repair', 'compare']:
        cmd = sub.add_parser(name)
        cmd.add_argument('source', type=Path)
        if name == 'repair':
            cmd.add_argument('output', type=Path)
        if name == 'compare':
            cmd.add_argument('after', type=Path)
    args = parser.parse_args()
    try:
        raw = load(args.source)
        if args.task == 'compare':
            result = compare(raw, load(args.after))
        elif args.task == 'repair':
            fixed = repair(raw)
            with args.output.open('xb') as f:
                f.write(fixed)
            require(load(args.output) == fixed, 'Output verification failed')
            result = inspect(fixed)
        elif len(raw) == SIZE:
            result = dict(factory=inspect(raw[START:START+256]),
                          tags=raw[TAG:TAG+3].hex(' '), slot0_sha256=sha(raw[SLOT:SLOT+256]))
        else:
            result = inspect(raw)
        print(json.dumps(result, indent=2))
        return 0 if result.get('matches_first_save', True) else 1
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
