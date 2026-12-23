# Rebuild the Kona kernel with system.cpio inside it (run build-kernel.sh and build_system.py first).
set -e
work=${WORK:-$HOME/kona}
proj=$(cd "$(dirname "$0")" && pwd)
cd $work/linux-6.12.123
export ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf-
cp $proj/tftp-root/kona-test/system.cpio $work/system.cpio
./scripts/config --set-str INITRAMFS_SOURCE $work/system.cpio -e INITRAMFS_COMPRESSION_XZ -e RD_XZ
# The kernel carries its own command line, so U-Boot's stored settings never need changing.
./scripts/config --set-str CMDLINE "console=ttyS0,115200n8 earlycon=uart8250,mmio32,0x44e09000 panic=10 ubi.mtd=rootfs,2048" \
    -d CMDLINE_FROM_BOOTLOADER -e CMDLINE_FORCE
make -s olddefconfig
grep -E '^CONFIG_(CMDLINE|INITRAMFS)' .config
make -s -j$(nproc) zImage > $work/build.log 2>&1 || { grep -iE 'error' $work/build.log | head -20; exit 1; }
cp arch/arm/boot/zImage $proj/tftp-root/kona-test/zImage-system
cp .config $proj/kona-system.config
ls -l $proj/tftp-root/kona-test/zImage-system
