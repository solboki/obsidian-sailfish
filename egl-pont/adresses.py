#!/usr/bin/env python3
"""Builds egl-pont/adresses.txt: where Chromium's own (statically linked)
libwayland-client functions live inside the Obsidian binary.

Usage: adresses.py <electron.sym (breakpad)> <path of the obsidian binary>
The first line records the SHA-256 of the binary the table was made for; the
launcher refuses hardware graphics when the installed binary differs.
"""
import hashlib
import sys

VOULUES = """wl_display_connect wl_display_create_queue wl_display_disconnect
wl_display_dispatch_queue_timeout wl_display_dispatch_queue_pending wl_display_flush
wl_display_get_error wl_display_roundtrip_queue wl_event_queue_destroy wl_proxy_add_listener
wl_proxy_create_wrapper wl_proxy_destroy wl_proxy_marshal_flags wl_proxy_set_queue
wl_proxy_wrapper_destroy""".split()


def main():
    trouvees = {}
    with open(sys.argv[1], errors="replace") as f:
        for ligne in f:
            if ligne.startswith("FUNC ") and " wl_" in ligne:
                p = ligne.split()
                if p[-1] in VOULUES:
                    trouvees[p[-1]] = p[2] if p[1] == "m" else p[1]
    manque = [n for n in VOULUES if n not in trouvees]
    if manque:
        sys.exit("missing in the symbol file: " + " ".join(manque))
    h = hashlib.sha256()
    with open(sys.argv[2], "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    print("sha256", h.hexdigest())
    for n in VOULUES:
        print(n, trouvees[n])


if __name__ == "__main__":
    main()
