import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import tecno as t
from research.slots import append, address
from research.tables import decode


def fixture():
    # Synthetic timing layout, with no EDID identity copied from the device.
    a = bytearray(256)
    a[:8] = bytes.fromhex("00 ff ff ff ff ff ff 00")
    a[126] = 1
    a[127] = -sum(a[:127]) % 256
    a[128:132] = bytes.fromhex("02 03 18 b1")
    a[152:170] = bytes(range(18))
    a[170:178] = bytes.fromhex("68 5b 80 a0 70 38 2d 40")
    a[188:190] = bytes([24, 21])
    a[205] = 255
    a[255] = -sum(a[128:255]) % 256
    return bytes(a)


def pair():
    before = bytearray(b'\xff'*t.SIZE)
    before[t.AA] = 0xaa
    before[t.START:t.START+256] = fixture()
    before[0x78ffe:0x79000] = (sum(before[:0x70000]) & 65535).to_bytes(2, 'big')
    after = before.copy()
    target = t._transform(fixture())
    append(after, target)
    return before, after, target


class Tests(unittest.TestCase):
    def test_timing(self):
        a = fixture()
        b = t._transform(a)
        self.assertIsNone(t.inspect(a)['detailed_timings']['0xbc']['frame_hz'])
        self.assertEqual(t.inspect(b)['detailed_timings']['0xad']['frame_hz'], 100)
        self.assertEqual(b[:128], a[:128])
        self.assertEqual(b[155:191], a[152:188])
        self.assertEqual(sum(a), sum(b))
        self.assertEqual(len(b), 256)

    def test_unknown(self):
        with self.assertRaises(ValueError):
            t.repair(fixture())
        with self.assertRaises(ValueError):
            decode(bytes(t.SIZE))

    def test_corruption(self):
        a = fixture()
        for bad in (a[:-1], a[:-1]+bytes([a[-1]^1]), t._transform(a)):
            with self.assertRaises(ValueError):
                t._transform(bad)

    def test_no_overwrite(self):
        with TemporaryDirectory() as d:
            p = Path(d)/'data'
            p.write_bytes(fixture())
            with patch('tecno.FACTORY', t.sha(fixture())), \
                 patch('tecno.FIXED', t.sha(t._transform(fixture()))), \
                 patch('sys.argv', ['tecno.py','repair',str(p),str(p)]), \
                 patch('sys.stderr'), self.assertRaises(SystemExit) as exc:
                t.main()
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(p.read_bytes(), fixture())

    def test_model(self):
        a,b,target = pair()
        result = t._compare(a,b,target)
        self.assertTrue(result['checks']['sector_matches_prediction'])
        self.assertEqual(result['fixed_offsets'], ['0x7fe00'])
        b[t.SLOT+256] = 0
        self.assertFalse(t._compare(a,b,target)['checks']['sector_matches_prediction'])

    def test_overflow(self):
        self.assertEqual([address(i) for i in range(3)], [0x7fe00,0x7ff00,0x70000])
        a,_,_ = pair()
        result = [append(a,bytes([v])*256) for v in [1,2,1,2,1,2]]
        self.assertTrue(result[3][1])
        self.assertFalse(result[5][2])

    @unittest.skipUnless(os.getenv('TECNO_PRIVATE'), 'optional private fixtures')
    def test_device(self):
        root = Path(os.environ['TECNO_PRIVATE'])
        a,b = [(root/(name+'.bin')).read_bytes() for name in ('before','after')]
        self.assertEqual(t.repair(a[t.START:t.START+256]), b[t.SLOT:t.SLOT+256])
        self.assertTrue(t.compare(a,b)['matches_first_save'])
        self.assertEqual(decode(a),decode(b))
        self.assertEqual(decode(a)['Set 7B']['13'], '0x291fa')
