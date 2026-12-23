"""Minimal read-only TFTP server (octet mode, blksize/tsize/timeout options).

usage: python tftp_server.py FOLDER [BIND_IP] [PORT]
Stop with Ctrl+C. Serves only files inside FOLDER and only to the local subnet of BIND_IP.
"""
import ipaddress
import os
import socket
import struct
import sys
import threading


def error(sock, addr, code, msg):
    sock.sendto(struct.pack("!HH", 5, code) + msg.encode() + b"\0", addr)


def serve(root, bind_ip, addr, packet):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((bind_ip, 0))
    try:
        fields = packet[2:].split(b"\0")
        name, mode = fields[0].decode(), fields[1].decode().lower()
        opts = {fields[i].decode().lower(): fields[i + 1].decode()
                for i in range(2, len(fields) - 1, 2) if fields[i]}
        path = os.path.realpath(os.path.join(root, name.lstrip("/\\")))
        if os.path.commonpath([path, root]) != root or not os.path.isfile(path):
            print("not found:", name, flush=True)
            return error(sock, addr, 1, "file not found")
        if mode != "octet":
            return error(sock, addr, 0, "octet mode only")

        size, blksize, timeout, ack = os.path.getsize(path), 512, 2, {}
        if "blksize" in opts:
            blksize = max(8, min(int(opts["blksize"]), 1468))
            ack["blksize"] = blksize
        if "timeout" in opts:
            timeout = max(1, min(int(opts["timeout"]), 30))
            ack["timeout"] = timeout
        if "tsize" in opts:
            ack["tsize"] = size
        sock.settimeout(timeout)

        def send(payload, block):
            for _ in range(8):
                sock.sendto(payload, addr)
                try:
                    while True:
                        reply, src = sock.recvfrom(1500)
                        if src != addr or len(reply) < 4:
                            continue
                        op, num = struct.unpack("!HH", reply[:4])
                        if op == 5:
                            raise ConnectionAbortedError(reply[4:-1].decode(errors="replace"))
                        if op == 4 and num == block:
                            return
                except socket.timeout:
                    pass
            raise TimeoutError("no ACK for block %d" % block)

        print("sending", name, size, "bytes to", addr[0], flush=True)
        if ack:
            body = b"".join(f"{k}\0{v}\0".encode() for k, v in ack.items())
            send(struct.pack("!H", 6) + body, 0)
        with open(path, "rb") as f:
            block = 1
            while True:
                data = f.read(blksize)
                send(struct.pack("!HH", 3, block & 0xFFFF) + data, block & 0xFFFF)
                if len(data) < blksize:
                    break
                block += 1
        print("done", name, flush=True)
    except Exception as exc:
        print("transfer failed:", exc, flush=True)
    finally:
        sock.close()


def main():
    root = os.path.realpath(sys.argv[1])
    bind_ip = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
    port = int(sys.argv[3]) if len(sys.argv) > 3 else 69
    subnet = ipaddress.ip_network(bind_ip + "/24", strict=False)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((bind_ip, port))
    print(f"TFTP serving {root} on {bind_ip}:{port}", flush=True)
    sock.settimeout(1)
    while True:
        try:
            packet, addr = sock.recvfrom(1500)
        except socket.timeout:
            continue
        except ConnectionResetError:
            continue
        if ipaddress.ip_address(addr[0]) in subnet and packet[:2] == b"\0\x01":
            threading.Thread(target=serve, args=(root, bind_ip, addr, packet), daemon=True).start()


if __name__ == "__main__":
    main()
