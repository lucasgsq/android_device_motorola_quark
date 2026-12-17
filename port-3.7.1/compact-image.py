#!/usr/bin/env python3
"""Recompress an Android v0 recovery ramdisk using the Quark kernel's LZMA support."""
import gzip
import hashlib
import lzma
from pathlib import Path
import struct
import sys

source, target = map(Path, sys.argv[1:])
data = source.read_bytes()
if len(data) < 4096 or data[:8] != b"ANDROID!":
    raise SystemExit("Missing Android boot image header")
ks, _, rs, _, ss, _, _, page, version = struct.unpack_from("<9I", data, 8)
if page != 4096 or version or ss or not rs:
    raise SystemExit("Unexpected Quark recovery header")
def align(n):
    return (n+page-1)//page*page
start=page+align(ks)
if start+align(rs)!=len(data):
    raise SystemExit("Unexpected recovery image trailer or truncated ramdisk")
kernel=data[page:page+ks]
ramdisk=data[start:start+rs]
raw=(gzip.decompress(ramdisk) if ramdisk.startswith(b"\x1f\x8b")
     else lzma.decompress(ramdisk, format=lzma.FORMAT_ALONE))
if not raw.startswith((b"070701", b"070702")):
    raise SystemExit("Unrecognized recovery ramdisk")
compressed=lzma.compress(raw, format=lzma.FORMAT_ALONE,
                         filters=[{"id":lzma.FILTER_LZMA1,"preset":9,"dict_size":16*1024*1024}])
assert lzma.decompress(compressed,format=lzma.FORMAT_ALONE)==raw
size=page+align(len(kernel))+align(len(compressed))
print(f"Image size: {len(data)} bytes -> {size} bytes ({len(compressed)} byte LZMA ramdisk)")
if size>16*1024*1024:
    raise SystemExit("LZMA image still exceeds the Quark's recovery partition limit")

head=bytearray(data[:page])
struct.pack_into("<I",head,16,len(compressed))
digest=hashlib.sha1()
for part in (kernel,compressed,b""):
    digest.update(part)
    digest.update(struct.pack("<I",len(part)))
head[576:608]=digest.digest().ljust(32,b"\0")
target.write_bytes(bytes(head)+kernel.ljust(align(len(kernel)),b"\0")+
                   compressed.ljust(align(len(compressed)),b"\0"))
