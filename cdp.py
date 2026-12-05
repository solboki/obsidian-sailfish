#!/usr/bin/env python3
"""Diagnostics: drives Obsidian through the Chrome DevTools protocol.

Start Obsidian with the launcher (DevTools port 9229, or CDP_PORT), then:
    cdp.py js '<expression>'     evaluates JavaScript in the main window
    cdp.py capture <file.png>    takes a screenshot of the window
    cdp.py pages                 lists the debuggable pages
"""
import base64
import json
import os
import socket
import struct
import sys
import urllib.request

PORT = int(os.environ.get("CDP_PORT", "9222"))


def pages():
    with urllib.request.urlopen("http://127.0.0.1:%d/json" % PORT, timeout=5) as r:
        return json.load(r)


class WS:
    """Minimal WebSocket client (no external module on the phone)."""

    def __init__(self, url):
        chemin = "/" + url.split("/", 3)[3]
        self.s = socket.create_connection(("127.0.0.1", PORT), timeout=30)
        cle = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(
            (
                "GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\n"
                "Connection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n"
                % (chemin, PORT, cle)
            ).encode()
        )
        tete = b""
        while b"\r\n\r\n" not in tete:
            tete += self.s.recv(1)
        if b" 101 " not in tete.split(b"\r\n")[0]:
            raise OSError(tete.decode(errors="replace"))
        self.n = 0

    def _lire(self, n):
        b = b""
        while len(b) < n:
            c = self.s.recv(n - len(b))
            if not c:
                raise OSError("connection closed")
            b += c
        return b

    def envoyer(self, texte):
        d = texte.encode()
        masque = os.urandom(4)
        n = len(d)
        tete = b"\x81" + (
            bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n)
        )
        self.s.sendall(tete + masque + bytes(c ^ masque[i % 4] for i, c in enumerate(d)))

    def recevoir(self):
        donnees = b""
        while True:
            a, b = self._lire(2)
            n = b & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._lire(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._lire(8))[0]
            donnees += self._lire(n)
            if a & 0x80:
                return donnees.decode(errors="replace")

    def appel(self, methode, **params):
        self.n += 1
        self.envoyer(json.dumps({"id": self.n, "method": methode, "params": params}))
        while True:
            r = json.loads(self.recevoir())
            if r.get("id") == self.n:
                return r.get("result", r)


def principale():
    p = [x for x in pages() if x.get("type") == "page"]
    if not p:
        sys.exit("no page")
    voulu = os.environ.get("CDP_PAGE")
    for x in p:
        if voulu and voulu in x.get("url", "") + x.get("title", ""):
            return x
    return p[0]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == "pages":
        for x in pages():
            print(x.get("type"), x.get("title"), x.get("url"))
        return
    ws = WS(principale()["webSocketDebuggerUrl"])
    if sys.argv[1] == "js":
        r = ws.appel("Runtime.evaluate", expression=sys.argv[2], returnByValue=True, awaitPromise=True)
        print(json.dumps(r.get("result", r).get("value", r), ensure_ascii=False, indent=1))
    elif sys.argv[1] == "capture":
        r = ws.appel("Page.captureScreenshot", format="png")
        open(sys.argv[2], "wb").write(base64.b64decode(r["data"]))
        print(sys.argv[2])


if __name__ == "__main__":
    main()
