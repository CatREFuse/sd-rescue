"""Synthetic-only regression tests. Run: python -m unittest discover -s tests -v."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'scripts' / 'recovery_audit.py'
SCAN = ROOT / 'scripts' / 'scan_fragments.py'


class Helpers(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='photo-card-test-')
        # Resolve macOS /var -> /private/var; scanner rejects path aliases.
        self.root = Path(self.temp.name).resolve()

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, script, *args, code=0, python_args=()):
        p = subprocess.run([sys.executable, *python_args, str(script), *map(str, args)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p

    def scan_fixture(self):
        rng = random.Random(97)
        small, large = bytes(range(16)), rng.randbytes(4096)
        data = bytearray(rng.randbytes(3 * 1024 * 1024 + 37))
        positions = [0, 700000 - 8, 1024 * 1024 - 8, len(data) - len(small)]
        for offset in positions:
            data[offset:offset + len(small)] = small
        long_at = 2 * 1024 * 1024 - 2048
        data[long_at:long_at + len(large)] = large
        image = self.root / '镜像 空格.img'
        image.write_bytes(data)
        patterns = self.root / 'patterns.json'
        patterns.write_text(json.dumps([{'id': 'short', 'hex': small.hex()},
                                       {'id': 'long', 'hex': large.hex()}]), encoding='utf-8')
        expected = {('short', p) for p in positions} | {('long', long_at)}
        return image, patterns, expected

    def scan(self, image, patterns, output, *extra, code=0):
        self.invoke(SCAN, '--image', image, '--patterns', patterns, '--output', output,
                    '--chunk-mib', 1, *extra, code=code)
        return json.loads((output / 'scan.json').read_text(encoding='utf-8'))

    def test_boundary_resume_and_unchanged_input(self):
        image, patterns, expected = self.scan_fixture()
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        modified = image.stat().st_mtime_ns
        out = self.root / 'scan'
        a = self.scan(image, patterns, out, '--max-bytes', 700000)
        self.assertFalse(a['complete'])
        self.assertEqual(a['covered'], [0, 700000])
        self.scan(image, patterns, out, '--resume', '--max-bytes', 1048576)
        a = self.scan(image, patterns, out, '--resume')
        self.assertTrue(a['complete'])
        self.assertEqual(a['covered'], [0, image.stat().st_size])
        self.assertEqual({(h['id'], h['offset']) for h in a['hits']}, expected)
        self.assertEqual(len(a['hits']), len(expected))
        self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), digest)
        self.assertEqual(image.stat().st_mtime_ns, modified)
        self.invoke(SCAN, '--image', image, '--patterns', patterns, '--output', out, code=2)

    def test_changed_image_rejects_resume(self):
        image, patterns, _ = self.scan_fixture()
        out = self.root / 'scan'
        self.scan(image, patterns, out, '--max-bytes', 700000)
        with image.open('r+b') as f:
            f.seek(10)
            f.write(b'changed')
        a = self.scan(image, patterns, out, '--resume', code=2)
        self.assertFalse(a['complete'])
        self.assertEqual(a['status'], 'input_changed')

    def test_repetition_limit_is_incomplete(self):
        image = self.root / 'repeat.img'
        image.write_bytes(b'A' * 200000)
        patterns = self.root / 'patterns.json'
        patterns.write_text(json.dumps([{'id': 'repeat', 'hex': (b'A' * 16).hex()}]), encoding='utf-8')
        a = self.scan(image, patterns, self.root / 'scan', code=2)
        self.assertFalse(a['complete'])
        self.assertEqual(a['covered'], [0, 0])
        self.assertEqual(a['hits'], [])

    def test_inventory_names_times_and_output_guard(self):
        source = self.root / '照片 副本'
        (source / 'one').mkdir(parents=True)
        (source / 'two').mkdir()
        for folder in ('one', 'two'):
            p = source / folder / '同名.jpg'
            p.write_bytes(b'synthetic bytes')
            os.utime(p, ns=(1600000000123456789, 1600000000123456789))
        before = {p.relative_to(source).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                  for p in source.rglob('*.jpg')}
        self.invoke(AUDIT, 'inventory', '--source', source, '--output', source / 'bad', code=2)
        self.assertFalse((source / 'bad').exists())
        out = self.root / 'inventory'
        self.invoke(AUDIT, 'inventory', '--source', source, '--output', out, '--hash')
        a = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
        self.assertTrue(a['complete'])
        self.assertEqual({r['path'] for r in a['files']}, set(before))
        for r in a['files']:
            data, timestamp = before[r['path']]
            self.assertEqual(r['mtime_ns'], str(timestamp))
            self.assertEqual(r['sha256'], hashlib.sha256(data).hexdigest())
            self.assertEqual((source / r['path']).stat().st_mtime_ns, timestamp)
            self.assertEqual((source / r['path']).read_bytes(), data)
        self.invoke(AUDIT, 'inventory', '--source', source, '--output', out, code=2)

    def test_missing_dependencies_not_corruption(self):
        path = self.root / 'test.jpg'
        path.write_bytes(b'synthetic placeholder')
        p = self.invoke(AUDIT, '_worker', path, python_args=('-S',))
        self.assertEqual(json.loads(p.stdout)['status'], 'verification_unavailable')

    def test_nonfinite_timeout_rejected_before_output(self):
        source = self.root / 'empty.jpg'
        source.touch()
        for value in ('nan', 'inf', '-inf', '0', '-1'):
            output = self.root / ('timeout-' + value)
            self.invoke(AUDIT, 'verify', '--source', source, '--output', output,
                        '--timeout=' + value, code=2)
            self.assertFalse(output.exists())

    @unittest.skipUnless(importlib.util.find_spec('PIL'), 'Install Pillow for MPO fixtures')
    def test_mpo_never_passes_first_frame_only_check(self):
        from PIL import Image
        rng = random.Random(3)
        source = self.root / 'mpo'
        source.mkdir()
        a = Image.frombytes('RGB', (128, 96), rng.randbytes(128 * 96 * 3))
        b = Image.frombytes('RGB', (128, 96), rng.randbytes(128 * 96 * 3))
        path = source / 'good.mpo'
        a.save(path, format='MPO', save_all=True, append_images=[b])
        data = path.read_bytes()
        (source / 'bad-second-frame.mpo').write_bytes(data[:-102] + data[-2:])
        output = self.root / 'verify'
        self.invoke(AUDIT, 'verify', '--source', source, '--output', output, code=2)
        rows = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))['files']
        self.assertEqual(next(r for r in rows if r['path'] == 'good.mpo')['status'], 'needs_review')
        self.assertTrue(all(r['status'] != 'decode_pass' for r in rows))

    @unittest.skipUnless(importlib.util.find_spec('PIL'), 'Install Pillow for image fixtures')
    def test_images_empty_truncated_and_multiframe(self):
        from PIL import Image
        source = self.root / 'images'
        source.mkdir()
        good = source / 'good.jpg'
        Image.new('RGB', (80, 60), (10, 90, 220)).save(good)
        (source / 'truncated.jpg').write_bytes(good.read_bytes()[:-20])
        (source / 'empty.raf').touch()
        Image.new('RGB', (80, 60), 'red').save(source / 'frames.tif', save_all=True,
                                             append_images=[Image.new('RGB', (80, 60), 'blue')])
        out = self.root / 'verify'
        self.invoke(AUDIT, 'verify', '--source', source, '--output', out, code=2)
        a = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
        rows = {r['path']: r for r in a['files']}
        self.assertEqual(rows['empty.raf']['status'], 'empty')
        self.assertEqual(rows['truncated.jpg']['status'], 'decode_failed')
        self.assertIn(rows['good.jpg']['status'], ('decode_pass', 'needs_review'))
        self.assertEqual(rows['frames.tif']['status'], 'decode_pass')
        self.assertEqual(len(rows['frames.tif']['frames']), 2)
        self.assertFalse(rows['good.jpg']['original_full_frame_proven'])

    @unittest.skipUnless(importlib.util.find_spec('rawpy') and importlib.util.find_spec('tifffile'),
                         'Install rawpy and tifffile for synthetic DNG fixtures')
    def test_raw_full_pixels_and_truncation(self):
        import numpy as np
        import tifffile
        import rawpy
        source = self.root / 'raw'
        source.mkdir()
        pixels = np.arange(128 * 96, dtype=np.uint16).reshape(96, 128) * 4 + 1024
        tags = [(271, 's', 0, 'Synthetic', False), (272, 's', 0, 'Test CFA', False),
                (50706, 'B', 4, (1,4,0,0), False), (50707, 'B', 4, (1,1,0,0), False),
                (50708, 's', 0, 'Synthetic Test CFA', False),
                (33421, 'H', 2, (2,2), False), (33422, 'B', 4, (0,1,1,2), False),
                (50710, 'B', 3, (0,1,2), False), (50711, 'H', 1, 1, False),
                (50714, '2I', 1, (0,1), False), (50717, 'I', 1, 65535, False),
                (50721, '2i', 9, (1,1,0,1,0,1,0,1,1,1,0,1,0,1,0,1,1,1), False),
                (50728, '2I', 3, (1,1,1,1,1,1), False), (50778, 'H', 1, 21, False),
                (50829, 'I', 4, (0,0,96,128), False), (50719, 'I', 2, (0,0), False),
                (50720, 'I', 2, (128,96), False)]
        path = source / 'good.dng'
        tifffile.imwrite(path, pixels, photometric=32803, metadata=None, extratags=tags)
        with rawpy.imread(str(path)) as r:
            self.assertTrue(np.array_equal(pixels, r.raw_image))
        (source / 'truncated.dng').write_bytes(path.read_bytes()[:-1000])
        out = self.root / 'verify'
        self.invoke(AUDIT, 'verify', '--source', source, '--output', out, code=2)
        a = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
        rows = {r['path']: r for r in a['files']}
        self.assertEqual(rows['good.dng']['status'], 'decode_pass')
        self.assertEqual(rows['good.dng']['raw_shape'], [96, 128])
        self.assertEqual(rows['good.dng']['rendered_shape'], [96, 128, 3])
        self.assertEqual(rows['truncated.dng']['status'], 'decode_failed')


if __name__ == '__main__':
    unittest.main()
