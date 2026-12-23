# Own Linux for the Tektelic Kona Enterprise LoRaWAN gateway

For a gateway whose operating system was erased and now stops at the `U-Boot#` prompt. This builds a small
Linux with a packet forwarder and a settings menu over SSH, and boots it from the gateway's own flash.
Tektelic's boot loader stays as it is.

Unofficial: not made, supported or endorsed by Tektelic. **You may lose the gateway for good, and any warranty.**
It was developed on a single unit; others may differ.

## What works, on one unit (label T0007435, order code starting MOEN1L, 923 MHz)
| Part | State |
|---|---|
| Boot from flash, survives power cuts | works |
| Ethernet, DHCP with a fixed fallback address | works (fixed 100 Mbit link in the device tree) |
| LoRa receive, SX1301, 8 channels | works on AS923-4; other bands are in the menu, untested |
| LoRa transmit | works at the lowest power step; **output power never measured**; off until you turn it on |
| Cellular, Sierra EM7430 on USB | works; switches between cable and mobile data by itself (about 2 minutes to notice a dead cable) |
| Services restarted when they stop, hardware watchdog | works |
| GPS on UART4 (`/dev/ttyS4`, 9600 baud) | receiver answers; position and clock are set up but not yet seen with a real fix |
| Temperature sensor, SX1272, ID chip | not working or not tried |
| Clock | set from GPS; without a fix dates start at 2000-01-01 |

## Before you start
- **Never transmit without an antenna on the LoRa port**, and use only a band that is legal where you are.
- **Never run** `run eraseall`, `run erasequick`, `run updatebootnor` or `saveenv` in U-Boot. They touch the
  boot chain, the one thing that makes recovery possible. `dhcp` and `i2c dev 2` crash that U-Boot.
- Back up your boot chain first: `backup-nor.ps1` reads it over the serial console and checks it.
- Try the system from memory first. That writes nothing, and a power cycle undoes it.

## The hardware
- TI AM335x, 512 MB RAM, 1 GiB NAND (S34ML08G2, 2 KiB pages, BCH8 through the ELM), 16 MiB SPI NOR for booting.
- Serial console on the USB debug port: 115200 8N1. Press `Z` during autoboot to stop at the prompt.
- NAND: `192m(recovery),300m(backup),300m(rootfs),-(logs)`. Stock U-Boot loads `/boot/uImage` and
  `/boot/am335x-kona-micro-outdoor.dtb` from UBI volume `rootfs`, so its settings need no change.
- SX1301 on SPI1 chip select 0 (`/dev/spidev1.0`), behind a mux on GPIO 75/76/77. See `mux.sh`; never set all three high.
- The modem is on the second USB port: `ttyUSB2` takes AT commands, `cdc-wdm0` and `wwan0` carry data.
- `bootz` is broken in this U-Boot, so kernels are wrapped for `bootm`. The OMAP serial driver hangs here, so the
  device tree uses `ns16550a`. PRUSS has to stay off.

## Build (Linux or WSL; the `.ps1` scripts run in Windows PowerShell)
You need Python 3, `make flex bison bc m4 device-tree-compiler gcc-arm-linux-gnueabihf libc6-dev-armhf-cross`.
These are not included; check them against their publishers' checksums:

| Put here | What |
|---|---|
| `third_party/kernel/` | `linux-6.12.123.tar.xz` from kernel.org |
| `third_party/lora_gateway` | github.com/Lora-net/lora_gateway, tag v5.0.1 |
| `third_party/packet_forwarder` | github.com/Lora-net/packet_forwarder, tag v4.0.1 |
| `tftp-root/kona-test/initrd.gz` | Debian 13 armhf installer, netboot `initrd.gz` (BusyBox and libraries come from it) |
| `debs/ssh/` | Debian 13 armhf: `dropbear-bin libtomcrypt1 libtommath1 libgmp10` |
| `tftp-root/kona-test/libcrypt.so.1` | the library inside Debian 13 armhf `libcrypt1` |

Your public key, `~/.ssh/id_ed25519.pub` or the file named in `SSH_KEY`, is built in as the first login.

    bash build-lora.sh
    bash build-tools.sh
    bash build-kernel.sh
    python3 build_system.py
    bash build-system.sh
    python3 make_uimage.py
    python3 make_dtb.py bone-decompiled.dts kona.dts --bch --install --usb
    dtc -q -I dts -O dtb kona.dts -o tftp-root/kona-test/kona.dtb

`--install` makes only the `rootfs` partition writable. Without it nothing in NAND can be written.
Leave out `--usb` if the unit has no modem.

## Try it from memory
Connect the serial cable, and the gateway to the same network as your PC. For the first try build the device tree without `--install`.

    python tftp_server.py tftp-root <PC address>
    .\boot-test.ps1 -Port COM3 -GatewayIp <free address> -ServerIp <PC address> -Kernel uSystem -Dtb kona.dtb -NoInitrd -AsNand

Reset or power-cycle the gateway once it waits. When it prints its address: `ssh root@<address>`.

## Install to flash
**This replaces whatever is in the `rootfs` partition.** Boot from memory with the `--install` device tree. Then,
in the menu's shell (`s`), with `mkvol`, `uSystem` and `kona.dtb` copied over to `/tmp`:

    /tmp/mkvol /dev/ubi0
    mkdir -p /mnt && mount -t ubifs ubi0:rootfs /mnt && mkdir -p /mnt/boot
    cp /tmp/uSystem /mnt/boot/uImage
    cp /tmp/kona.dtb /mnt/boot/am335x-kona-micro-outdoor.dtb
    sync; echo 3 > /proc/sys/vm/drop_caches; sha256sum /mnt/boot/*    # compare with the originals
    umount /mnt; reboot -f

To update later, copy to `/data/boot/uImage.new`, compare its checksum, `mv` it over `uImage`, `sync` and reboot.
If it does not boot, stop at `Z` and boot from memory as above.

## Use
`ssh root@<address>` opens the menu: server, band, transmit, network, mobile data, GPS, status, log, keys, password.
With GPS on, the server is told where the gateway is. Turn it off with `g` if you do not want that.
Set the server address first, and turn transmit on once an antenna is connected. The gateway speaks Semtech UDP
(port 1700) and its ID is the MAC address with `FFFE` in the middle, as on the label.

If LTE refuses the modem, check its profile 1 (`AT+CGDCONT?`): an empty APN with type IPV4V6 worked, and the APN from
the menu is used for the data call.

**Set a strong password, or none.** SSH listens on every connection, mobile included.

## How it keeps going
| When | It does |
|---|---|
| A service stops | starts it again after 3 s (`kona-keep`) |
| DHCP does not answer | uses the fixed address and keeps asking |
| The cable stops reaching the server | switches to mobile data after three failed checks, and back after three good ones |
| Ping works but the server's answers do not arrive | tries mobile data for half an hour |
| Mobile data goes dead | reconnects; restarts the modem after 15 minutes |
| The server is silent for 5 minutes | restarts the forwarder, which also looks up its name again |
| No way out for 2 hours | restarts the gateway |
| The system hangs | the hardware watchdog restarts it (a minute for the kernel, six for the link service) |

## Licence
Code written for this project: MIT, see `LICENSE`. `bone-decompiled.dts` is the Linux kernel's BeagleBone device
tree as shipped by Debian, decompiled; it and the device trees made from it are GPL-2.0. Images you build contain
Linux, BusyBox, Dropbear, Semtech's code and others under their own licences. If you pass such images on, those apply.
