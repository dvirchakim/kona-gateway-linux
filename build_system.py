"""Pack the Kona system (busybox, SSH server, forwarder, menu) into system.cpio, to be built into the kernel."""
import glob
import gzip
import os

import deb_extract
import mini_initrd

HERE = os.path.dirname(os.path.abspath(__file__))
LIBDIR = "usr/lib/arm-linux-gnueabihf/"


def add_file(out, name, body, mode=0o100755):
    parts = name.split("/")
    for i in range(1, len(parts)):
        out.setdefault("/".join(parts[:i]), (0o040755, 0, 0, b""))
    out[name] = (mode, 0, 0, body)


def text(path):
    return open(path, "rb").read().replace(b"\r\n", b"\n")


def main():
    base = mini_initrd.read_cpio(os.path.join(mini_initrd.FOLDER, "initrd.gz"))
    out = {}
    wanted = ["usr/bin/busybox", "usr/lib/arm-linux-gnueabihf/ld-linux-armhf.so.3"]
    wanted += [LIBDIR + n for n in ("libc.so.6", "libnss_files.so.2", "libnss_dns.so.2")]
    wanted += ["usr/lib/" + n for n in ("libcrypt.so.1", "libcrypt.so.1.1.0", "libz.so.1", "libz.so.1.3.1")]
    wanted += [n for n, e in base.items() if e[0] & 0o170000 == 0o120000 and n.count("/") <= 3]
    for name in wanted:
        if name in base:
            mode, major, minor, body = base[name]
            add_file(out, name, body, mode)
    # A link to a program we did not take (kmod, say) is harmless; make sure the usual ones exist.
    for name in wanted[:7]:
        assert name in out, "missing from the installer image: " + name

    for pattern, keep in (("dropbear-bin_*.deb", ("usr/sbin/dropbear", "usr/bin/dropbearkey")),
                          ("libtomcrypt1_*.deb", ("libtomcrypt.so",)),
                          ("libtommath1_*.deb", ("libtommath.so",)),
                          ("libgmp10_*.deb", ("libgmp.so",))):
        path = glob.glob(os.path.join(HERE, "debs", "ssh", pattern))[0]
        tar = deb_extract.open_data(path)
        found = 0
        for m in tar.getmembers():
            name = m.name.removeprefix("./")
            if not any(name == k or name.rsplit("/", 1)[-1].startswith(k) for k in keep):
                continue
            if m.issym():
                add_file(out, name, m.linkname.encode(), 0o120777)
            elif m.isfile():
                add_file(out, name, tar.extractfile(m).read())
            found += 1
        assert found, "nothing taken from " + path

    s = os.path.join(HERE, "system")
    for name, source in (("init", "init"), ("usr/lib/kona.sh", "kona.sh"), ("usr/bin/kona-apply", "kona-apply"),
                         ("usr/bin/kona-run", "kona-run"), ("usr/bin/kona-net", "kona-net"),
                         ("usr/bin/kona-menu", "kona-menu"),
                         ("usr/bin/kona-link", "kona-link"),
                         ("usr/bin/kona-modem", "kona-modem"), ("usr/bin/kona-keep", "kona-keep"), ("etc/udhcpc.kona", "udhcpc.kona")):
        add_file(out, name, text(os.path.join(s, source)))
    add_file(out, "mux.sh", text(os.path.join(HERE, "mux.sh")), 0o100644)
    for name, source in (("usr/bin/pktfwd", "pktfwd"), ("usr/bin/spit", "spit"), ("usr/bin/nandpeek", "nandpeek"),
                         ("usr/bin/kona-passwd", "kona-passwd"), ("usr/bin/kona-qmi", "kona-qmi"), ("usr/bin/kona-watch", "kona-watch")):
        add_file(out, name, open(os.path.join(mini_initrd.FOLDER, source), "rb").read())

    key = open(os.path.expanduser(os.environ.get("SSH_KEY", "~/.ssh/id_ed25519.pub")), "rb").read().replace(b"\r\n", b"\n")
    for name, body in (
            ("etc/passwd", b"root:x:0:0:root:/root:/bin/sh\n"),
            ("etc/group", b"root:x:0:\n"),
            ("etc/shells", b"/bin/sh\n"),
            ("etc/nsswitch.conf", b"passwd: files\ngroup: files\nshadow: files\nhosts: files dns\n"),
            ("etc/profile", b'export PATH=/usr/sbin:/usr/bin\n[ -n "$SSH_CONNECTION" ] && [ -t 0 ] && kona-menu && exit\n'),
            ("etc/kona/authorized_keys", key),
            ("etc/resolv.conf", b"")):
        add_file(out, name, body, 0o100644)
    for folder in ("proc", "sys", "dev", "tmp", "data", "root"):
        out.setdefault(folder, (0o040755, 0, 0, b""))
    add_file(out, "etc/shadow", b"/data/shadow", 0o120777)  # kept with the other settings
    out["root"] = (0o040700, 0, 0, b"")
    out["dev/console"] = (0o020600, 5, 1, b"")

    ordered = {name: out[name] for name in sorted(out)}  # parents sort before children
    packed = os.path.join(mini_initrd.FOLDER, "system.cpio.gz")
    mini_initrd.write_cpio(packed, ordered)
    raw = gzip.open(packed, "rb").read()
    open(os.path.join(mini_initrd.FOLDER, "system.cpio"), "wb").write(raw)
    print(len(ordered), "entries,", len(raw), "bytes,", os.path.getsize(packed), "packed")


if __name__ == "__main__":
    main()
