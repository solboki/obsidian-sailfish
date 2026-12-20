#!/bin/sh
# Installs what the package needs and Sailfish does not provide: Flatpak,
# from rinigus's repository, which is added to the phone's software sources
# if missing.
#
# Runs as root, as the service obsidian-sailfish-prerequis: the user agrees on
# the first-start screen (qml/), which then creates the file
# /run/obsidian-sailfish/demande; a systemd path unit starts this script. It
# takes no parameter from that file: it can do nothing else.
# The log is written where only root can create files: the request folder is
# open to every user.
exec >/run/obsidian-sailfish-prerequis.log 2>&1
trap 'rm -f /run/obsidian-sailfish/demande' EXIT
DEPOT=https://repo.sailfishos.org/obs/home:/rinigus:/flatpak/sailfish_latest_aarch64/

if command -v flatpak >/dev/null; then
    echo "fin 0"
    exit 0
fi
if ! ssu lr | grep -q "home:/rinigus:/flatpak"; then
    echo "== rinigus-flatpak"
    ssu ar rinigus-flatpak "$DEPOT"
fi
echo "== pkcon refresh"
pkcon refresh
echo "== flatpak"
pkcon install -y flatpak
if command -v flatpak >/dev/null; then
    echo "fin 0"
else
    echo "fin 1"
fi
