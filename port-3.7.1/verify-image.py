#!/usr/bin/env python3
"""Validate the Quark's legacy boot image layout before uploading a candidate."""
from pathlib import Path
import gzip
import lzma
import struct
import sys

image, expected_kernel = map(Path, sys.argv[1:])
data, kernel = image.read_bytes(), expected_kernel.read_bytes()
if len(data) < 4096 or data[:8] != b"ANDROID!":
    raise SystemExit("Missing Android boot image header")
kernel_size, _, ramdisk_size, _, second_size, _, _, page, version = struct.unpack_from("<9I", data, 8)
if page != 4096 or version != 0 or second_size or not ramdisk_size:
    raise SystemExit("Expected a 4 KiB legacy v0 image, without a second stage")
if len(data)>16*1024*1024:
    raise SystemExit("Image exceeds the Quark's 16 MiB recovery validation limit")
if data[page:page+kernel_size] != kernel:
    raise SystemExit("Recovery image does not contain the pinned Quark kernel")
def align(size, block):
    return (size + block - 1) // block * block
offset=page+align(kernel_size,page)
if offset+align(ramdisk_size,page) != len(data):
    raise SystemExit("Recovery ramdisk length or image trailer is unexpected")
payload=data[offset:offset+ramdisk_size]
ramdisk=(gzip.decompress(payload) if payload.startswith(b"\x1f\x8b")
         else lzma.decompress(payload, format=lzma.FORMAT_ALONE))
fstab=None
offset=0
while offset+110<=len(ramdisk):
    header=ramdisk[offset:offset+110]
    if header[:6] not in (b"070701", b"070702"):
        raise SystemExit("Invalid newc recovery ramdisk")
    size,namesize=(int(header[i:i+8],16) for i in (54,94))
    rawname=ramdisk[offset+110:offset+110+namesize]
    if not namesize or not rawname.endswith(b"\0"):
        raise SystemExit("Invalid ramdisk file name")
    name=rawname[:-1].removeprefix(b"./")
    start=align(offset+110+namesize,4)
    if start+size>len(ramdisk):
        raise SystemExit("Truncated ramdisk file")
    if name in (b"etc/recovery.fstab", b"system/etc/recovery.fstab"):
        fstab=ramdisk[start:start+size]
    if name==b"TRAILER!!!":
        break
    offset=align(start+size,4)
if fstab is None:
    raise SystemExit("TWRP's recovery.fstab was not packaged")
lines={entry.split()[0]: entry.split()[1:] for entry in fstab.splitlines()
       if entry.strip() and not entry.lstrip().startswith(b"#")}
for path,part in ((b"/modem_image",b"modem"),(b"/radio_efs1",b"mdm1m9kefs1"),
                  (b"/radio_efs2",b"mdm1m9kefs2"),(b"/radio_efs3",b"mdm1m9kefs3"),
                  (b"/misc",b"misc")):
    entry=lines.get(path,[])
    if entry[:2]!=[b"emmc",b"/dev/block/platform/msm_sdcc.1/by-name/"+part]:
        raise SystemExit(f"Invalid Quark recovery mapping for {path.decode()}")
if lines.get(b"/data",[None])[0]!=b"f2fs":
    raise SystemExit("Quark's F2FS data mapping was not packaged")
print("Quark recovery package layout and partition mapping verified.")
