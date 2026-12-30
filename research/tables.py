"""Recover the three dispatcher tables from a matching MT9700 V001 dump."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

PREFIX = '16b24acc5b2f3b3ecd1d565b0b185dbcfa0a1ff4738cbc9f9d17d63ed6afe0f9'
TABLES = {
    'CC': (0x469BC, 0x30, 207, 0x2A375),
    'Get 7B': (0x466A4, 0x14, 35, 0x28EF2),
    'Set 7B': (0x46730, 0, 54, 0x291B5),
}


def decode(blob):
    if len(blob) != 0x80000 or sha256(blob[:0x60000]).hexdigest() != PREFIX:
        raise ValueError('Unrecognized code region')
    result = {}
    for label, (addr, first, count, fallback) in TABLES.items():
        pointers = unpack_from(f'<{count}I', blob, addr)
        result[label] = {f'{first+i:02X}': hex(ptr+0x6000)
                         for i, ptr in enumerate(pointers) if ptr+0x6000 != fallback}
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dump', type=Path)
    try:
        print(json.dumps(decode(cli.parse_args().dump.read_bytes()), indent=2))
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
