#!/usr/bin/env python3
"""Diagnostics: names the Chromium frames of a freeze log.

Usage: symboliser.py <electron.sym (breakpad)> <log>
Replaces every "/app/obsidian+0x<offset>" printed by egl-pont with the
function that contains it. The .sym file comes from Electron's
electron-v<version>-linux-arm64-symbols.zip (GitHub release).
"""
import bisect
import re
import sys


def main():
    debuts, noms = [], []
    with open(sys.argv[1], errors="replace") as f:
        for ligne in f:
            if ligne.startswith("FUNC "):
                p = ligne.split(" ", 4)
                if p[1] == "m":
                    p = ligne.split(" ", 5)[1:]
                debuts.append(int(p[1], 16))
                noms.append((int(p[2], 16), p[4].strip()))
    ordre = sorted(range(len(debuts)), key=debuts.__getitem__)
    debuts = [debuts[i] for i in ordre]
    noms = [noms[i] for i in ordre]

    def nom(m):
        a = int(m.group(1), 16)
        i = bisect.bisect_right(debuts, a) - 1
        if i >= 0 and a < debuts[i] + noms[i][0]:
            return "obsidian!" + noms[i][1][:150]
        return m.group(0)

    for ligne in open(sys.argv[2], errors="replace"):
        if "[egl-pont]" in ligne or "[veilleur]" in ligne:
            sys.stdout.write(re.sub(r"/app/obsidian\+0x([0-9a-f]+)", nom, ligne))


if __name__ == "__main__":
    main()
