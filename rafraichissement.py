#!/usr/bin/env python3
"""Prints the screen's refresh rate in millihertz, as Lipstick announces it
(wl_output.mode), e.g. 90000. Prints nothing if it cannot be read."""
import socket
import struct
import sys


def chaine(x):
    b = x.encode() + b"\0"
    return struct.pack("<I", len(b)) + b.ljust((len(b) + 3) & ~3, b"\0")


def lire(s, jusqua):
    """Reads events until wl_callback `jusqua` is done; yields (object, opcode, body)."""
    tampon = b""
    while True:
        d = s.recv(65536)
        if not d:
            return
        tampon += d
        while len(tampon) >= 8:
            oid, op, taille = struct.unpack_from("<IHH", tampon)
            if len(tampon) < taille:
                break
            yield oid, op, tampon[8:taille]
            tampon = tampon[taille:]
            if oid == jusqua:
                return


def main():
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(2)
    s.connect(sys.argv[1] if len(sys.argv) > 1 else "/run/display/wayland-0")
    # wl_display.get_registry(2), wl_display.sync(3)
    s.sendall(struct.pack("<IHHI", 1, 1, 12, 2) + struct.pack("<IHHI", 1, 0, 12, 3))
    sortie = None
    for oid, op, corps in lire(s, 3):
        if oid == 2 and op == 0:
            nom, lg = struct.unpack_from("<II", corps)
            if corps[8 : 8 + lg - 1] == b"wl_output" and sortie is None:
                sortie = nom
    if sortie is None:
        return
    m = struct.pack("<I", sortie) + chaine("wl_output") + struct.pack("<II", 1, 4)
    s.sendall(struct.pack("<IHH", 2, 0, 8 + len(m)) + m + struct.pack("<IHHI", 1, 0, 12, 5))
    for oid, op, corps in lire(s, 5):
        if oid == 4 and op == 1:  # mode(flags, width, height, refresh)
            drapeaux, _, _, mhz = struct.unpack_from("<Iiii", corps)
            if drapeaux & 1 and mhz > 0:  # current mode
                print(mhz)
                return


if __name__ == "__main__":
    try:
        main()
    except OSError:
        pass
