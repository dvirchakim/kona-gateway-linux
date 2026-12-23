"""Wrap the kernel and initrd in U-Boot's legacy image format (same layout mkimage writes)."""
import os
import struct
import zlib

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tftp-root", "kona-test")
LINUX, ARM, KERNEL, RAMDISK = 5, 2, 2, 3


def wrap(source, target, image_type, load, name):
    data = open(os.path.join(FOLDER, source), "rb").read()
    header = struct.pack(">7I4B32s", 0x27051956, 0, 0, len(data), load, load, zlib.crc32(data),
                         LINUX, ARM, image_type, 0, name.encode())
    header = header[:4] + struct.pack(">I", zlib.crc32(header)) + header[8:]
    open(os.path.join(FOLDER, target), "wb").write(header + data)
    print(target, len(header) + len(data))


if os.path.exists(os.path.join(FOLDER, "vmlinuz")):  # Debian test kernel, only for the survey
    wrap("vmlinuz", "uImage", KERNEL, 0x80008000, "kona-test kernel")
if os.path.exists(os.path.join(FOLDER, "mini.gz")):
    wrap("mini.gz", "uMini", RAMDISK, 0, "kona-survey")
if os.path.exists(os.path.join(FOLDER, "zImage-kona")):  # our own kernel, from build-kernel.sh
    wrap("zImage-kona", "uKona", KERNEL, 0x80008000, "kona kernel")
if os.path.exists(os.path.join(FOLDER, "zImage-system")):  # kernel with the whole system, from build-system.sh
    wrap("zImage-system", "uSystem", KERNEL, 0x80008000, "kona system")
