# Quark `/misc` and bootloader-message support

The official Quark device tree did not expose the `misc` partition to recovery.
TWRP uses that partition for the Android bootloader message (BCB), including the
normal cleanup of a pending `boot-recovery` command.  Without a `/misc` entry,
that cleanup path is unavailable and a stale command can cause repeated boots
into recovery.

`rootdir/etc/fstab.qcom` now declares the existing `misc` partition as an eMMC
recovery-only volume:

```text
/dev/block/platform/msm_sdcc.1/by-name/misc /misc emmc defaults recoveryonly
```

This change does not format, erase, initialize or otherwise overwrite the
partition.  It only makes the existing block device discoverable through the
normal TWRP volume table so the standard BCB implementation can operate.

## Experimental image

The repository release contains an experimental image produced from the
hash-verified official `twrp-3.7.0_9-0-quark.img`.  Its only ramdisk-content
change is the equivalent `/misc` declaration in `etc/recovery.fstab`.  The
kernel, DTB, second stage and command line remain unchanged.

The image is not an official TeamWin release.  Prefer temporary boot testing
and retain a known-good recovery image.  Never zero the whole `misc` partition
as a workaround; it can contain data outside the bootloader-message region.
