"""Offline checks for generated bench sources. No sudo, serial or I2C access."""
import ast
import hashlib
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

from bench.configure import render, RESTRICTED

PROFILE = dict(TARGET='card1-HDMI-A-2', AUX='card1-HDMI-A-1',
               TARGET_OUT='HDMI-2', AUX_OUT='HDMI-1', AUX_MODE='1920x1080@60.000',
               BUS='/sys/devices/synthetic/i2c-99', SERIAL='/dev/serial/by-id/usb-test',
               AUX_SHA='a'*64, REFERENCE_SHA=hashlib.sha256(b'test').hexdigest(),
               BEFORE_SHA='')


def log_checker():
    # Load only the pure predicate, never the top-level privileged workflow.
    source = render(PROFILE, include_save=True)['wp-save100.py']
    tree = ast.parse(source)
    tree.body = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == 'complete_log']
    namespace = {}
    exec(compile(tree, 'log_check', 'exec'), namespace)
    return namespace['complete_log']


class BenchTests(unittest.TestCase):
    def test_standalone(self):
        profile = dict(PROFILE, SERIAL='', REFERENCE_SHA='')
        files = render(profile)
        self.assertIn('tecno-dump.py', files)
        self.assertFalse(RESTRICTED.intersection(files))
        self.assertFalse(any(b'import serial' in data for data in files.values()))
        with self.assertRaises(ValueError):
            render(dict(PROFILE, SERIAL=''), include_save=True)

    def test_same_mode(self):
        with tempfile.TemporaryDirectory() as d:
            for name, data in render(PROFILE).items():
                (Path(d)/name).write_bytes(data)
            (Path(d)/'reference.bin').write_bytes(b'test')
            with patch.dict(sys.modules, {'serial': object()}):
                cmd = runpy.run_path(str(Path(d)/'tecno-compare-wp.py'))['both']
            self.assertEqual(cmd[cmd.index('HDMI-1')+2], PROFILE['AUX_MODE'])
            self.assertEqual(cmd[cmd.index('HDMI-2')+2], '1920x1080@100.000')

    def test_backup_log(self):
        check = log_checker()
        h = 'c'*64
        log = '\n'.join(['t READER SHA256 1 '+h, 't READER SHA256 2 '+h,
                         't SHA256 new '+h,
                         't WP whole session: hw_delta=0 seen_delta=0 lost_delta=0 EDGE_lines=0',
                         't Log sample'])
        self.assertTrue(check(log, h))
        for bad in (log.split('t WP')[0], log.replace(h, 'a'*64, 1),
                    log.replace('lost_delta=0', 'lost_delta=1'),
                    log.replace('t Log', 't WP log possibly incomplete\nt Log'),
                    't EDGE sample\n'+log):
            self.assertFalse(check(bad, h))

    def test_reader_commands(self):
        files = render(dict(PROFILE, BEFORE_SHA='d'*64))
        for name in ('tecno-dump.py', 'tecno-after100.py'):
            ns = {'__name__': 'offline'}
            exec(compile(files[name], name, 'exec'), ns)
            with patch('os.write', side_effect=lambda fd, data: len(data)) as write:
                for packet in (b'MSTAR', b'\x10\x9f', b'\x10\x03\x07\xff\x80', b'\x12', b'\x24'):
                    ns['send'](-1, packet)
                for packet in (b'\x10\x06', b'\x10\x02\0\0\0', b'\x10\x20\0\0\0',
                               b'\x10\x03\x08\0\0', b'\x10\x03\0\0\x01'):
                    with self.assertRaises(RuntimeError):
                        ns['send'](-1, packet)
                self.assertEqual(write.call_count, 5)
