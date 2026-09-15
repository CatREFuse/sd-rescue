#!/usr/bin/env python3
"""Read-only inventory and isolated full-pixel decode of exported photo copies."""
import argparse
import csv
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import shutil
import stat
import struct
import subprocess
import sys
import time
import warnings

RAW = {'.raf', '.dng', '.nef', '.nrw', '.cr2', '.cr3', '.crw', '.arw', '.sr2',
       '.srf', '.rw2', '.orf', '.ori', '.pef', '.srw', '.3fr', '.fff', '.iiq', '.rwl'}
RASTER = {'.jpg', '.jpeg', '.jpe', '.png', '.tif', '.tiff', '.webp', '.bmp', '.gif', '.mpo'}


def emit(value):
    print(json.dumps(value, ensure_ascii=True, allow_nan=False))


def atomic_json(path, value):
    temp = path.with_suffix('.tmp')
    with temp.open('w', encoding='utf-8', newline='\n') as f:
        json.dump(value, f, ensure_ascii=True, indent=2, allow_nan=False)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def identity(s):
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns]


def metadata(s):
    result = {'size': s.st_size, 'mtime_ns': str(s.st_mtime_ns),
              'birthtime_ns': None, 'birthtime_source': 'unavailable'}
    if hasattr(s, 'st_birthtime_ns'):
        result.update(birthtime_ns=str(s.st_birthtime_ns), birthtime_source='stat.st_birthtime_ns')
    elif hasattr(s, 'st_birthtime'):
        result.update(birthtime_ns=str(round(s.st_birthtime * 1_000_000_000)),
                      birthtime_source='stat.st_birthtime_float_approximation')
    elif os.name == 'nt':
        result.update(birthtime_ns=str(s.st_ctime_ns),
                      birthtime_source='Windows_stat_creation_time_legacy')
    return result


def is_link(path):
    s = path.lstat()
    return path.is_symlink() or bool(getattr(s, 'st_file_attributes', 0) &
                                   getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as f:
        while chunk := f.read(8 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def worker(path, strict_jpeg):
    if path.suffix.lower() in RAW:
        if importlib.util.find_spec('rawpy') is None:
            return {'status': 'verification_unavailable', 'reason': 'rawpy is not installed'}
        import rawpy
        try:
            with rawpy.imread(str(path)) as raw:
                sizes = raw.sizes
                sensor_shape = list(raw.raw_image.shape)
                visible_shape = list(raw.raw_image_visible.shape)
                rgb = raw.postprocess(half_size=False, output_bps=16, user_flip=0)
                result = {'status': 'decode_pass', 'decoder': 'rawpy',
                          'decoder_version': rawpy.__version__,
                          'libraw_version': list(rawpy.libraw_version),
                          'raw_shape': sensor_shape, 'visible_shape': visible_shape,
                          'rendered_shape': list(rgb.shape),
                          'sizes': {key: getattr(sizes, key) for key in
                                    ('raw_width', 'raw_height', 'width', 'height',
                                     'top_margin', 'left_margin', 'iwidth', 'iheight', 'flip')},
                          'original_full_frame_proven': False}
                if path.suffix.lower() == '.raf':
                    with path.open('rb') as f:
                        header = f.read(108)
                    if header.startswith(b'FUJIFILMCCD-RAW ') and len(header) == 108:
                        pairs = [struct.unpack_from('>II', header, offset) for offset in (84, 92, 100)]
                        result['raf_header_blocks'] = [{'offset': o, 'length': n} for o, n in pairs]
                        result['raf_bounds_ok'] = all(n == 0 or (o >= 108 and o + n <= path.stat().st_size)
                                                     for o, n in pairs)
                        if not result['raf_bounds_ok']:
                            result.update(status='needs_review', reason='RAF header block exceeds file bounds')
                return result
        except rawpy.LibRawFileUnsupportedError as e:
            return {'status': 'unsupported', 'reason': str(e),
                    'note': 'Unsupported format or damaged identifying data; not proof of permanent loss'}
        except rawpy.LibRawError as e:
            return {'status': 'decode_failed', 'reason': str(e), 'exception': type(e).__name__}
    if path.suffix.lower() not in RASTER:
        return {'status': 'unsupported', 'reason': 'Extension is outside this helper; use a format-specific decoder'}
    if importlib.util.find_spec('PIL') is None:
        return {'status': 'verification_unavailable', 'reason': 'Pillow is not installed'}
    import PIL
    from PIL import Image, ImageFile, UnidentifiedImageError
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    # Large camera images are expected; an isolated worker bounds execution time.
    # This is not a hard memory sandbox. Limit concurrency for large images.
    Image.MAX_IMAGE_PIXELS = None
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            with Image.open(path) as im:
                fmt = im.format
                im.verify()
            frames = []
            with Image.open(path) as im:
                for index in range(getattr(im, 'n_frames', 1)):
                    im.seek(index)
                    im.load()
                    frames.append({'index': index, 'size': list(im.size), 'mode': im.mode})
            result = {'status': 'decode_pass', 'decoder': 'Pillow', 'decoder_version': PIL.__version__,
                      'format': fmt, 'frames': frames, 'warnings': [str(w.message) for w in caught],
                      'original_full_frame_proven': False}
            if result['warnings']:
                result.update(status='needs_review', reason='Decoder emitted warnings')
            if fmt in {'JPEG', 'MPO'}:
                if strict_jpeg:
                    check = subprocess.run([strict_jpeg, '-strict', str(path)], stdout=subprocess.DEVNULL,
                                           stderr=subprocess.PIPE)
                    result['djpeg'] = {'returncode': check.returncode,
                                       'stderr': check.stderr.decode('utf-8', errors='replace')}
                    if check.returncode or check.stderr.strip():
                        result.update(status='needs_review', reason='Strict JPEG check failed or emitted diagnostics')
                else:
                    result.update(status='needs_review', reason='Pillow decoded; strict djpeg check unavailable')
                if fmt == 'MPO':
                    result.update(status='needs_review',
                                  reason='MPO requires strict validation of every original JPEG frame; djpeg checks only the first')
            return result
    except (OSError, ValueError, SyntaxError, UnidentifiedImageError) as e:
        return {'status': 'decode_failed', 'reason': str(e), 'exception': type(e).__name__}


def decode(path, timeout, strict_jpeg):
    command = [sys.executable, str(Path(__file__).resolve()), '_worker', str(path)]
    if strict_jpeg:
        command.extend(['--djpeg', strict_jpeg])
    # A worker owns its codec subprocess. Kill the process group on POSIX on timeout.
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=os.name != 'nt')
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
            if proc.poll() is None:
                proc.kill()
        else:
            import signal
            os.killpg(proc.pid, signal.SIGKILL)
        stdout, stderr = proc.communicate()
        return {'status': 'timeout', 'reason': f'Decode exceeded {timeout} seconds',
                'stderr': stderr.decode('utf-8', errors='replace')}
    diagnostic = stderr.decode('utf-8', errors='replace')
    if proc.returncode:
        return {'status': 'verification_unavailable', 'reason': 'Decoder worker exited unexpectedly',
                'returncode': proc.returncode, 'stderr': diagnostic}
    try:
        result = json.loads(stdout)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return {'status': 'verification_unavailable', 'reason': f'Invalid decoder response: {e}',
                'stdout': stdout.decode('utf-8', errors='replace'), 'stderr': diagnostic}
    if diagnostic.strip():
        result['worker_stderr'] = diagnostic
        if result['status'] == 'decode_pass':
            result.update(status='needs_review', reason='Decoder emitted diagnostics')
    return result


def entries(root):
    if root.is_file():
        yield root, root.name
        return
    # os.walk does not follow symlinks; explicitly report links/reparse points as excluded.
    def walk_error(error):
        raise error
    for base, dirs, files in os.walk(root, topdown=True, onerror=walk_error, followlinks=False):
        dirs.sort()
        for name in list(dirs):
            path = Path(base) / name
            if is_link(path):
                dirs.remove(name)
                yield path, path.relative_to(root).as_posix()
        for name in sorted(files):
            path = Path(base) / name
            yield path, path.relative_to(root).as_posix()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for verb in ('inventory', 'verify'):
        p = sub.add_parser(verb)
        p.add_argument('--source', required=True, type=Path)
        p.add_argument('--output', required=True, type=Path)
        p.add_argument('--hash', action='store_true', help='Hash inventory files; verify always hashes')
        p.add_argument('--timeout', type=float, default=180, help='Per-file decoder seconds')
    p = sub.add_parser('_worker', help=argparse.SUPPRESS)
    p.add_argument('file', type=Path)
    p.add_argument('--djpeg')
    args = parser.parse_args()
    if args.command == '_worker':
        emit(worker(args.file, args.djpeg))
        return 0
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('--timeout must be finite and positive')
    if is_link(args.source):
        parser.error('Source must not be a symlink or reparse point')
    source = args.source.resolve(strict=True)
    if not (source.is_dir() or source.is_file()):
        parser.error('Source must be regular file(s), never a raw device')
    output = args.output.resolve()
    if output.exists() or args.output.is_symlink():
        parser.error('Output must be a new directory')
    if source.is_dir() and output.is_relative_to(source):
        parser.error('Reports must be outside the source tree')
    strict_jpeg = shutil.which('djpeg') if args.command == 'verify' else None
    djpeg_version = None
    if strict_jpeg:
        version = subprocess.run([strict_jpeg, '-version'], capture_output=True, timeout=10)
        djpeg_version = (version.stdout + version.stderr).decode('utf-8', errors='replace').strip()
    manifest = {'schema': 1, 'run_id': str(time.time_ns()), 'mode': args.command,
                'source': str(source), 'python': sys.version, 'platform': platform.platform(),
                'djpeg': strict_jpeg, 'djpeg_version': djpeg_version,
                'complete': False, 'full_recovery_verdict': 'not_determined_by_this_helper', 'files': []}
    output.mkdir(parents=True, exist_ok=False)
    atomic_json(output / 'manifest.json', manifest)
    try:
        for path, relative in entries(source):
            record = {'path': relative}
            try:
                before = path.lstat()
                record.update(metadata(before))
                if is_link(path) or not stat.S_ISREG(before.st_mode):
                    record.update(status='excluded', reason='Not a regular file; link/reparse point not followed')
                else:
                    if args.command == 'verify' or args.hash:
                        record['sha256'] = sha256(path)
                    if before.st_size == 0:
                        record.update(status='empty', reason='No bytes available in this exported file')
                    elif args.command == 'verify':
                        record.update(decode(path, args.timeout, strict_jpeg))
                    else:
                        record['status'] = 'inventoried'
                    if identity(path.stat()) != identity(before):
                        record.update(status='changed_during_check', reason='Source identity, size or modification time changed')
            except OSError as e:
                record.update(status='io_error', reason=str(e), exception=type(e).__name__)
            manifest['files'].append(record)
            atomic_json(output / 'manifest.json', manifest)
            emit({'path': relative, 'status': record['status']})
        manifest['complete'] = True
    finally:
        counts = {}
        for row in manifest['files']:
            counts[row['status']] = counts.get(row['status'], 0) + 1
        manifest['counts'] = counts
        atomic_json(output / 'manifest.json', manifest)
        fields = ['path', 'status', 'size', 'sha256', 'mtime_ns', 'birthtime_ns', 'birthtime_source', 'reason']
        for filename, rows in [('files.csv', manifest['files']),
                               ('needs_attention.csv', [r for r in manifest['files']
                                 if r['status'] not in {'decode_pass', 'inventoried'}])]:
            with (output / filename).open('w', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
                writer.writeheader()
                writer.writerows(rows)
    emit({'complete': manifest['complete'], 'counts': manifest['counts'], 'report': str(output)})
    return 0 if all(r['status'] in {'decode_pass', 'inventoried'} for r in manifest['files']) else 2


if __name__ == '__main__':
    raise SystemExit(main())
