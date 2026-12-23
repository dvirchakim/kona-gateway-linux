"""List or read files inside a .deb (ar archive holding data.tar.xz) without installing it."""
import io
import sys
import tarfile


def open_data(path):
    raw = open(path, "rb").read()
    assert raw[:8] == b"!<arch>\n", "not a .deb"
    pos = 8
    while pos < len(raw):
        name = raw[pos:pos + 16].decode().strip()
        size = int(raw[pos + 48:pos + 58])
        if name.startswith("data.tar"):
            return tarfile.open(fileobj=io.BytesIO(raw[pos + 60:pos + 60 + size]), mode="r:*")
        pos += 60 + size + (size & 1)
    raise ValueError("no data.tar in " + path)


if __name__ == "__main__":
    for member in open_data(sys.argv[1]):
        print(member.name)
