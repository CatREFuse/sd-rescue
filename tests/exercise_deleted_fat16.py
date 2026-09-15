#!/usr/bin/env python3
"""Exercise TSK recovery of a deleted JPEG in a newly generated FAT16 image.

Only writes a new --output directory. Never accepts a source disk or image.
Requires Pillow, libjpeg-turbo djpeg, and fls/icat from The Sleuth Kit.
"""

import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import warnings

from PIL import Image, ImageFile, __version__ as pillow_version


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--fls", default="fls")
parser.add_argument("--icat", default="icat")
parser.add_argument("--djpeg", default="djpeg")
args = parser.parse_args()
fls = shutil.which(args.fls)
icat = shutil.which(args.icat)
djpeg = shutil.which(args.djpeg)
if not fls or not icat or not djpeg:
    parser.error("TSK fls/icat and libjpeg-turbo djpeg are required; provide their paths.")
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=False)

# This synthetic, deterministic image has no relationship to any user photo.
width, height = 768, 512
pixels = bytes(
    value
    for y in range(height)
    for x in range(width)
    for value in ((x * 7 + y * 3) % 256, (x ^ y) % 256, (x * 11 - y * 5) % 256)
)
photo = Image.frombytes("RGB", (width, height), pixels)
jpeg_buffer = io.BytesIO()
photo.save(jpeg_buffer, format="JPEG", quality=91, subsampling=0)
jpeg = jpeg_buffer.getvalue()
assert jpeg[:2] == b"\xff\xd8" and jpeg[-2:] == b"\xff\xd9"
original = out / "DSCF0001.JPG"
original.write_bytes(jpeg)
original_hash = hashlib.sha256(jpeg).hexdigest()

# A 16 MiB superfloppy/partition image: 512-byte sectors, 2 sectors/cluster,
# 2 FATs of 64 sectors each, 512 root entries, 1 reserved boot sector.
sector_size, sectors_per_cluster, total_sectors = 512, 2, 32768
fat_sectors, fat_count, root_entries, reserved_sectors = 64, 2, 512, 1
root_sectors = root_entries * 32 // sector_size
root_sector = reserved_sectors + fat_count * fat_sectors
data_sector = root_sector + root_sectors
cluster_bytes = sector_size * sectors_per_cluster
cluster_count = (total_sectors - data_sector) // sectors_per_cluster
assert 4085 <= cluster_count < 65525
assert (cluster_count + 2) * 2 <= fat_sectors * sector_size
image_data = bytearray(total_sectors * sector_size)
image_data[:3] = b"\xeb\x3c\x90"
image_data[3:11] = b"PCRTEST "
struct.pack_into("<H", image_data, 11, sector_size)
image_data[13] = sectors_per_cluster
struct.pack_into("<H", image_data, 14, reserved_sectors)
image_data[16] = fat_count
struct.pack_into("<H", image_data, 17, root_entries)
struct.pack_into("<H", image_data, 19, total_sectors)
image_data[21] = 0xF8
struct.pack_into("<H", image_data, 22, fat_sectors)
struct.pack_into("<HHII", image_data, 24, 32, 64, 0, 0)
image_data[36] = 0x80
image_data[38] = 0x29
struct.pack_into("<I", image_data, 39, 0x20260915)
image_data[43:54] = b"RECOVERY   "
image_data[54:62] = b"FAT16   "
image_data[510:512] = b"\x55\xaa"

needed = math.ceil(len(jpeg) / cluster_bytes)
assert 2 < needed < cluster_count
fat = bytearray(fat_sectors * sector_size)
struct.pack_into("<HH", fat, 0, 0xFFF8, 0xFFFF)
for cluster in range(2, 2 + needed):
    next_cluster = cluster + 1 if cluster < needed + 1 else 0xFFFF
    struct.pack_into("<H", fat, cluster * 2, next_cluster)
for copy in range(fat_count):
    offset = (reserved_sectors + copy * fat_sectors) * sector_size
    image_data[offset:offset + len(fat)] = fat

root_offset = root_sector * sector_size
entry = bytearray(32)
entry[:11] = b"DSCF0001JPG"
entry[11] = 0x20
fat_date = ((2026 - 1980) << 9) | (9 << 5) | 15
fat_time = (12 << 11) | (34 << 5) | (56 // 2)
struct.pack_into("<HHH", entry, 14, fat_time, fat_date, fat_date)
struct.pack_into("<HHHI", entry, 22, fat_time, fat_date, 2, len(jpeg))
image_data[root_offset:root_offset + 32] = entry
data_offset = data_sector * sector_size
image_data[data_offset:data_offset + len(jpeg)] = jpeg
before_image = out / "before-delete.img"
before_image.write_bytes(image_data)

# Simulate actual FAT deletion: name tombstone plus both FAT chains freed.
# Neither the original file length/start-cluster fields nor data are overwritten.
image_data[root_offset] = 0xE5
for copy in range(fat_count):
    offset = (reserved_sectors + copy * fat_sectors) * sector_size
    for cluster in range(2, 2 + needed):
        struct.pack_into("<H", image_data, offset + cluster * 2, 0)
deleted_image = out / "deleted-uncovered.img"
deleted_image.write_bytes(image_data)
deleted_image_hash = hashlib.sha256(image_data).hexdigest()
assert image_data[root_offset] == 0xE5
for copy in range(fat_count):
    offset = (reserved_sectors + copy * fat_sectors) * sector_size
    assert image_data[offset + 4:offset + (2 + needed) * 2] == bytes(needed * 2)
assert image_data[data_offset:data_offset + len(jpeg)] == jpeg

fls_command = [fls, "-f", "fat16", "-d", "-p", str(deleted_image)]
listing = subprocess.run(fls_command, check=True, capture_output=True, text=True)
(out / "fls.txt").write_text(listing.stdout, encoding="utf-8")
(out / "fls.stderr.txt").write_text(listing.stderr, encoding="utf-8")
matches = []
for line in listing.stdout.splitlines():
    match = re.match(r"^r/r\s+\*\s+([^:]+):\s+(.+)$", line)
    if match and match.group(2).endswith("SCF0001.JPG"):
        matches.append((match.group(1), match.group(2)))
assert len(matches) == 1, listing.stdout
metadata_address, recovered_name = matches[0]
recovered = out / "recovered-from-deleted.JPG"
icat_command = [icat, "-r", "-f", "fat16", str(deleted_image), metadata_address]
with recovered.open("xb") as target:
    extraction = subprocess.run(icat_command, stdout=target, stderr=subprocess.PIPE)
(out / "icat.stderr.txt").write_bytes(extraction.stderr)
assert extraction.returncode == 0, extraction.stderr.decode("utf-8", "replace")
assert not extraction.stderr, extraction.stderr
recovered_bytes = recovered.read_bytes()
assert len(recovered_bytes) == len(jpeg)
assert hashlib.sha256(recovered_bytes).hexdigest() == original_hash
assert hashlib.sha256(deleted_image.read_bytes()).hexdigest() == deleted_image_hash

ImageFile.LOAD_TRUNCATED_IMAGES = False
with warnings.catch_warnings():
    warnings.simplefilter("error")
    with Image.open(recovered) as im:
        im.verify()
    with Image.open(recovered) as im:
        im.load()
        assert im.size == (width, height)
        decoded_hash = hashlib.sha256(im.tobytes()).hexdigest()
    with Image.open(original) as im:
        im.load()
        assert hashlib.sha256(im.tobytes()).hexdigest() == decoded_hash

# A negative control demonstrates that validation does not silently accept EOF loss.
truncated = out / "negative-truncated.JPG"
truncated.write_bytes(recovered_bytes[:-1024])
truncation_rejected = False
try:
    with Image.open(truncated) as im:
        im.load()
except OSError as error:
    truncation_rejected = True
    truncation_error = str(error)
assert truncation_rejected
strict = subprocess.run([djpeg, "-strict", str(recovered)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
assert strict.returncode == 0 and not strict.stderr, strict.stderr
strict_negative = subprocess.run([djpeg, "-strict", str(truncated)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
assert strict_negative.returncode != 0

version = subprocess.run([fls, "-V"], check=True, capture_output=True, text=True)
result = {
    "result": "pass",
    "platform": platform.platform(),
    "python_version": sys.version,
    "pillow_version": pillow_version,
    "tsk_version": version.stdout.strip(),
    "fls_command": fls_command,
    "icat_command": icat_command,
    "image_kind": "FAT16 partition/superfloppy image; not a physical device",
    "image_size": len(image_data),
    "sector_size": sector_size,
    "cluster_size": cluster_bytes,
    "cluster_count": cluster_count,
    "jpeg_clusters": needed,
    "both_fat_chains_free": True,
    "directory_entry_deleted": True,
    "photo_bytes_not_overwritten": True,
    "metadata_address": metadata_address,
    "directory_name_after_delete": recovered_name,
    "original_name_recovery_claim": False,
    "file_size": len(jpeg),
    "original_sha256": original_hash,
    "recovered_sha256": hashlib.sha256(recovered_bytes).hexdigest(),
    "deleted_image_sha256_before_and_after": deleted_image_hash,
    "strict_full_pixel_decode": True,
    "djpeg_returncode": strict.returncode,
    "djpeg_negative_returncode": strict_negative.returncode,
    "decoded_size": [width, height],
    "decoded_pixel_sha256": decoded_hash,
    "negative_truncated_rejected": truncation_rejected,
    "negative_truncated_error": truncation_error,
}
(out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2))
