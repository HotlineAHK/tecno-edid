"""Generate private bench sources offline. Never open devices or execute templates."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
GUARD = "raise SystemExit('Bench template only. Review README.md before use.')\n"
SHA256 = r'[0-9a-f]{64}'
FIELDS = {
    'TARGET': r'card\d+-HDMI-A-\d+',
    'AUX': r'card\d+-HDMI-A-\d+',
    'BUS': r'/sys/devices/[A-Za-z0-9_:./-]+/i2c-\d+',
    'TARGET_OUT': r'HDMI-\d+',
    'AUX_OUT': r'HDMI-\d+',
    'AUX_MODE': r'\d+x\d+@\d+\.\d+',
    'AUX_SHA': SHA256,
    'SERIAL': r'/dev/serial/by-id/usb-[A-Za-z0-9_:.-]+',
    'REFERENCE_SHA': SHA256,
    'BEFORE_SHA': SHA256,
}
PAIRS = {
    'tecno-compare-wp.py': 'tecno-dump.py',
    'wp-ram.py': 'tecno-ram-only.py',
    'wp-save100.py': 'tecno-save100.py',
}
RESTRICTED = {'wp-save100.py', 'tecno-save100.py'}
TOKEN = re.compile(r'@([A-Z_]+)@')


def render(profile, include_save=False):
    if not isinstance(profile, dict) or set(profile) != set(FIELDS):
        raise ValueError('Expected exactly the fields of profile.example.json')
    for key, pattern in FIELDS.items():
        value = profile[key]
        if key in ('REFERENCE_SHA', 'BEFORE_SHA', 'SERIAL') and value == '':
            continue
        if not isinstance(value, str) or not re.fullmatch(pattern, value) or '..' in value:
            raise ValueError('Missing or invalid field ' + key)
    if profile['TARGET'] == profile['AUX'] or profile['TARGET_OUT'] == profile['AUX_OUT']:
        raise ValueError('Two distinct monitors required')
    if include_save and not (profile['REFERENCE_SHA'] and profile['SERIAL']):
        raise ValueError('Reference hash and serial device required for save templates')
    values = dict(profile, NODE=Path(profile['BUS']).name)
    scripts = {}
    files = (HERE / 'templates').glob('*.py.in')
    for path in sorted(files, key=lambda p: (p.stem in PAIRS, p.name)):
        name = path.stem
        template = path.read_text(encoding='utf-8')
        if not template.startswith(GUARD):
            raise ValueError('Missing template guard in ' + name)
        if name in RESTRICTED and not include_save:
            continue
        if any(not values[k] for k in ('REFERENCE_SHA', 'BEFORE_SHA', 'SERIAL') if f'@{k}@' in template):
            continue
        subst = dict(values)
        if name in PAIRS:
            subst['READER_SHA'] = hashlib.sha256(scripts[PAIRS[name]]).hexdigest()
        code = TOKEN.sub(lambda m: subst[m[1]], template[len(GUARD):])
        if TOKEN.search(code):
            raise ValueError('Unresolved placeholder in ' + name)
        compile(code, name, 'exec')
        scripts[name] = code.encode('utf-8')
    return scripts


def self_test():
    sample = dict(TARGET='card8-HDMI-A-6', AUX='card8-HDMI-A-7',
                  TARGET_OUT='HDMI-6', AUX_OUT='HDMI-7', AUX_MODE='800x600@60.000',
                  BUS='/sys/devices/synthetic/i2c-99', SERIAL='/dev/serial/by-id/usb-test',
                  AUX_SHA='a'*64, REFERENCE_SHA='b'*64, BEFORE_SHA='c'*64)
    scripts = render(sample, include_save=True)
    if len(scripts) != 10 or RESTRICTED.intersection(render(sample)):
        raise ValueError('Unexpected template selection')
    for parent, child in PAIRS.items():
        if hashlib.sha256(scripts[child]).hexdigest().encode() not in scripts[parent]:
            raise ValueError('Wrong dependency hash in ' + parent)
    for invalid in [dict(sample, BUS='bad'), dict(sample, SERIAL="bad'"),
                    dict(sample, REFERENCE_SHA=''), dict(sample, AUX=sample['TARGET'])]:
        try:
            render(invalid, include_save=True)
        except ValueError:
            continue
        raise ValueError('Invalid profile accepted')
    print('OK: 10 templates, 3 dependency hashes, rejected invalid profiles. No devices opened.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path)
    parser.add_argument('--dest', type=Path)
    parser.add_argument('--include-save', action='store_true',
                        help='Also generate persistent-write sources for review')
    args = parser.parse_args()
    if not any((args.profile, args.dest, args.include_save)):
        self_test()
        return
    if not args.profile or not args.dest:
        parser.error('Supply both --profile and --dest')
    if os.geteuid() == 0:
        parser.error('Generate private sources as a regular user')
    for p in (args.profile, args.dest):
        if p.resolve().is_relative_to(HERE.parent):
            parser.error('Keep profile and generated files outside the repository')
    scripts = render(json.loads(args.profile.read_text(encoding='utf-8')), args.include_save)
    os.umask(0o077)
    args.dest.mkdir(mode=0o700, exist_ok=False)
    for name, data in scripts.items():
        with (args.dest / name).open('xb') as f:
            f.write(data)
        print(name, hashlib.sha256(data).hexdigest())


if __name__ == '__main__':
    main()
