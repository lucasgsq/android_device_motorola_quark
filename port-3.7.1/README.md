# Quark TWRP 3.7.1 prototype

This product targets a separate recovery partition on ARM32. It uses the validated
Quark F2FS recovery kernel with KernelSU disabled, an Android boot header v0 and
the recovery-only partition map from the Modem/EFS validation.

The GitHub workflow builds the Android 12.1 recovery userspace separately from
the LineageOS ROM. The workflow checks the prebuilt kernel hash and the final
Android image layout. The generated artifact is for temporary boot validation.

Validate display and touch, legacy USB ADB, USB-OTG, F2FS and ext4 mounts, BCB
handling through /misc, and backup and Restore discovery for Modem and EFS before
considering permanent installation. Encrypted /data support has not been ported
in this first build. The Android 12.1 crypto path needs a separate investigation
for Quark's legacy encrypted-footer layout.
