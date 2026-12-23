"""Read Debian's installer initrd (gzip'd newc cpio) and build a small one for hardware surveying."""
import gzip
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(HERE, "tftp-root", "kona-test")


def read_cpio(path):
    data = gzip.open(path, "rb").read()
    pos, entries = 0, {}
    while data[pos:pos + 6] == b"070701":
        f = [int(data[pos + 6 + i * 8:pos + 14 + i * 8], 16) for i in range(13)]
        mode, size, namesize = f[1], f[6], f[11]
        name = data[pos + 110:pos + 110 + namesize - 1].decode()
        start = (pos + 110 + namesize + 3) & ~3
        if name == "TRAILER!!!":
            break
        entries[name] = (mode, f[9], f[10], data[start:start + size])  # mode, rdevmajor, rdevminor, body
        pos = (start + size + 3) & ~3
    return entries


if __name__ == "__main__" and sys.argv[1:] == ["list"]:
    for name, e in read_cpio(os.path.join(FOLDER, "initrd.gz")).items():
        print(f"{e[0]:o} {len(e[3])} {name}")


def write_cpio(path, entries):
    out = bytearray()
    def add(name, mode, body=b"", major=0, minor=0, ino=[0]):
        ino[0] += 1
        raw = name.encode() + b"\0"
        fields = [ino[0], mode, 0, 0, 1, 0, len(body), 0, 0, major, minor, len(raw), 0]
        out.extend(b"070701" + b"".join(b"%08x" % v for v in fields) + raw)
        out.extend(bytes(-len(out) % 4))
        out.extend(body)
        out.extend(bytes(-len(out) % 4))
    for name, (mode, major, minor, body) in entries.items():
        add(name, mode, body, major, minor)
    add("TRAILER!!!", 0)
    with gzip.open(path, "wb", compresslevel=9) as f:
        f.write(out)


def add_extras(out):
    """Tools and drivers from the Debian packages in debs/, plus our own probe script."""
    import glob
    import lzma
    import deb_extract

    def deb(pattern):
        return deb_extract.open_data(glob.glob(os.path.join(HERE, "debs", pattern))[0])

    for pattern, wanted in (("i2c-tools_*.deb", ("usr/sbin/i2cdetect", "usr/sbin/i2cdump", "usr/sbin/i2cget")),
                            ("libi2c0_*.deb", ("usr/lib/arm-linux-gnueabihf/libi2c.so.0",
                                               "usr/lib/arm-linux-gnueabihf/libi2c.so.0.1.1"))):
        for m in deb(pattern):
            name = m.name.removeprefix("./")
            if name in wanted:
                if m.issym():
                    out[name] = (0o120777, 0, 0, m.linkname.encode())
                else:
                    out[name] = (0o100755, 0, 0, deb(pattern).extractfile(m.name).read())
    out["extra"] = (0o040755, 0, 0, b"")
    kernel = deb("linux-image-*.deb")
    for m in kernel:
        base = m.name.rsplit("/", 1)[-1]
        if base in ("i2c-dev.ko.xz", "spi-omap2-mcspi.ko.xz", "ofpart.ko.xz", "omap2_nand.ko.xz"):
            body = lzma.decompress(kernel.extractfile(m).read())
            out["extra/" + base[:-3]] = (0o100644, 0, 0, body)
            print(base, [x for x in body.split(b"\0") if x.startswith(b"depends=")])
    for name, source, mode in (("usr/bin/spix", "spix", 0o100755), ("probe.sh", "probe.sh", 0o100644),
                               ("usr/bin/spit", "tftp-root/kona-test/spit", 0o100755),
                               ("mux.sh", "mux.sh", 0o100644),
                               ("usr/bin/nandpeek", "tftp-root/kona-test/nandpeek", 0o100755)):
        body = open(os.path.join(HERE, source), "rb").read()
        out[name] = (mode, 0, 0, body.replace(b"\r\n", b"\n") if source.endswith(".sh") else body)


def build():
    import re
    full = read_cpio(os.path.join(FOLDER, "initrd.gz"))
    keep = {"usr/bin/busybox", "usr/bin/kmod", "usr/lib/arm-linux-gnueabihf/ld-linux-armhf.so.3"}
    by_base = {n.rsplit("/", 1)[-1]: n for n in full if ".so" in n}
    queue = list(keep)
    while queue:  # pull in every shared library named inside what we keep, following symlinks
        name = queue.pop()
        mode, _, _, body = full[name]
        if mode & 0o170000 == 0o120000:
            wanted = [body.decode().rsplit("/", 1)[-1]]
        else:
            wanted = [m.decode() for m in re.findall(rb"lib[\w+-]+\.so(?:\.\d+)*", body)]
        for base in wanted:
            found = by_base.get(base)
            if found and found not in keep:
                keep.add(found)
                queue.append(found)
    for name, (mode, _, _, body) in full.items():
        kind = mode & 0o170000
        if kind == 0o120000 and name.count("/") <= 3:  # sh, modprobe, bin -> usr/bin and so on
            keep.add(name)
        if "/modules/" in name and re.search(r"modules\.[\w.]+$|/drivers/net/(ethernet/ti|phy|mdio)/|/drivers/phy/ti/phy-gmii-sel", name):
            keep.add(name)
    # every parent folder must come before its children
    for name in list(keep):
        parts = name.split("/")
        keep.update("/".join(parts[:i]) for i in range(1, len(parts)))
    for folder in ("proc", "sys", "dev", "tmp"):
        keep.add(folder)
    out = {}
    for name in sorted(keep):
        out[name] = full.get(name, (0o040755, 0, 0, b""))
    out["dev/console"] = (0o020600, 5, 1, b"")
    init = open(os.path.join(HERE, "survey-init.sh"), "rb").read().replace(b"\r\n", b"\n")
    out["init"] = (0o100755, 0, 0, init)
    add_extras(out)
    write_cpio(os.path.join(FOLDER, "mini.gz"), out)
    print(len(out), "entries,", os.path.getsize(os.path.join(FOLDER, "mini.gz")), "bytes")


if __name__ == "__main__" and not sys.argv[1:]:
    build()
