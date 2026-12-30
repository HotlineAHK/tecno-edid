"""Logical model only. Simulates a successful journal rotation and ideal NOR writes."""
BASE = 0x7F000
TAGS = BASE + 0x50


def address(slot):
    if slot not in range(3):
        raise ValueError('Bad slot')
    return 0x70000 | ((0xf000 + 0xe00 + 256*slot) & 0xffff)


def append(memory, edid):
    if len(memory) != 0x80000 or len(edid) != 256:
        raise ValueError('Wrong size')
    tags = memory[TAGS:TAGS+3]
    index = next((i for i, t in enumerate(tags) if t in (0xff, 0xaa)), None)
    rotate = index is None
    if rotate:
        # Abstract the spare-sector copy. Preserve unrelated records.
        memory[TAGS:TAGS+3] = b'\xff'*3
        memory[BASE+0xe00:] = b'\xff'*512
        index = 0
    pos = address(index)
    memory[TAGS+index] = 0xaa
    for i, value in enumerate(edid):
        memory[pos+i] &= value
    memory[TAGS+index] = 0x22
    if index:
        memory[TAGS+index-1] = 0
    return pos, rotate, memory[pos:pos+256] == edid


if __name__ == '__main__':
    memory = bytearray(b'\xff' * 0x80000)
    memory[BASE] = 0xaa
    for n in range(6):
        pos, rotated, ok = append(memory, bytes([0x55 if n % 2 else 0xaa])*256)
        print(n+1, hex(pos), memory[TAGS:TAGS+3].hex(' '),
              'rotation' if rotated else 'append', 'OK' if ok else 'MISMATCH')
