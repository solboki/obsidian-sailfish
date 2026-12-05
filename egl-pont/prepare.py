#!/usr/bin/env python3
"""Makes the copy of hybris's eglplatform_wayland.so that uses libxl-pont.so.

Usage: prepare.py <source eglplatform_wayland.so> <destination>
In the dynamic string table, the wl_* functions provided by libxl-pont.so are
renamed xl_* and the dependency on libwayland-client.so.0 becomes libxl-pont.so.
"""
import sys

FONCTIONS = """wl_display_connect wl_display_create_queue wl_display_disconnect wl_display_dispatch_queue
wl_display_dispatch_queue_pending wl_display_flush wl_display_get_error wl_display_roundtrip_queue
wl_event_queue_destroy wl_proxy_add_listener wl_proxy_create_wrapper wl_proxy_destroy wl_proxy_get_version
wl_proxy_marshal_flags wl_proxy_set_queue wl_proxy_wrapper_destroy""".split()


def main():
    d = open(sys.argv[1], "rb").read()
    for f in FONCTIONS:
        a = b"\0" + f.encode() + b"\0"
        if d.count(a) != 1:
            sys.exit("%s: found %d times" % (f, d.count(a)))
        d = d.replace(a, b"\0x" + f.encode()[1:] + b"\0")
    a = b"\0libwayland-client.so.0\0"
    if d.count(a) != 1:
        sys.exit("libwayland-client.so.0: found %d times" % d.count(a))
    b = b"\0libxl-pont.so"
    d = d.replace(a, b + b"\0" * (len(a) - len(b)))
    open(sys.argv[2], "wb").write(d)


if __name__ == "__main__":
    main()
