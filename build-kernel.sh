# Build the Kona kernel. Under WSL, keep WORK on the Linux filesystem, for speed.
set -e
work=${WORK:-$HOME/kona}
proj=$(cd "$(dirname "$0")" && pwd)
mkdir -p $work && cd $work
[ -d linux-6.12.123 ] || tar xf $proj/third_party/kernel/linux-6.12.123.tar.xz
cd linux-6.12.123
export ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf-
make -s omap2plus_defconfig
# Everything the board needs is built in, so no modules have to be copied to the gateway.
for o in MTD MTD_OF_PARTS MTD_RAW_NAND MTD_NAND_OMAP2 MTD_NAND_OMAP_BCH MTD_UBI UBIFS_FS \
         SPI SPI_OMAP24XX SPI_SPIDEV I2C_CHARDEV I2C_OMAP GPIO_SYSFS TI_CPSW_SWITCHDEV TI_DAVINCI_MDIO \
         PHY_TI_GMII_SEL SMSC_PHY SERIAL_8250 SERIAL_8250_CONSOLE SERIAL_OF_PLATFORM OMAP_WATCHDOG \
         DEVTMPFS DEVTMPFS_MOUNT BLK_DEV_INITRD; do ./scripts/config -e $o; done
./scripts/config -d MODULES
# USB host, for the cellular modem: serial, QMI, MBIM, ECM, NCM and RNDIS flavours, plus PPP.
for o in USB_SUPPORT USB USB_MUSB_HDRC USB_MUSB_HOST USB_MUSB_DSPS MUSB_PIO_ONLY NOP_USB_XCEIV AM335X_PHY_USB \
         USB_SERIAL USB_SERIAL_OPTION USB_SERIAL_QUALCOMM USB_ACM USB_WDM NETDEVICES USB_NET_DRIVERS USB_USBNET USB_NET_CDCETHER \
         USB_NET_CDC_NCM USB_NET_CDC_MBIM USB_NET_QMI_WWAN USB_NET_RNDIS_HOST PPP PPP_ASYNC; do ./scripts/config -e $o; done
# Drop what the board does not have: keeps the image small for the slow bootloader transfer, and
# avoids the signed wireless database (it would need OpenSSL headers to build).
for o in WIRELESS WLAN CFG80211 BT DRM FB SOUND MEDIA_SUPPORT STAGING CAN NFC INPUT_TOUCHSCREEN \
         NETWORK_FILESYSTEMS SYSTEM_TRUSTED_KEYRING; do ./scripts/config -d $o; done
make -s olddefconfig
for o in MTD_NAND_OMAP2 MTD_NAND_OMAP_BCH MTD_UBI UBIFS_FS SPI_SPIDEV TI_CPSW_SWITCHDEV SMSC_PHY \
         PHY_TI_GMII_SEL SERIAL_OF_PLATFORM I2C_CHARDEV GPIO_SYSFS OMAP_WATCHDOG \
         USB_MUSB_DSPS AM335X_PHY_USB USB_SERIAL_OPTION USB_SERIAL_QUALCOMM USB_NET_QMI_WWAN USB_NET_CDC_MBIM USB_ACM PPP_ASYNC; do
  grep -q "^CONFIG_$o=y" .config || echo "NOT ENABLED: $o"
done
make -s -j$(nproc) zImage > $work/build.log 2>&1 || { grep -iE 'error' $work/build.log | head -20; exit 1; }
cp arch/arm/boot/zImage $proj/tftp-root/kona-test/zImage-kona
cp .config $proj/kona-kernel.config
ls -l $proj/tftp-root/kona-test/zImage-kona
