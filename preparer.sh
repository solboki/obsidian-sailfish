#!/bin/sh
# Per-user part of the installation: Obsidian from Flathub and the phone's
# graphics drivers as a Flatpak GL extension. Used by install.sh and, for the
# RPM package, by the first-start screen (qml/). Nothing here needs root.
set -e
APP=md.obsidian.Obsidian
# messages in French or English depending on the system language
case "${LC_ALL:-${LC_MESSAGES:-$LANG}}" in fr*) FR=1 ;; *) FR= ;; esac
dire() { if [ -n "$FR" ]; then echo "$1"; else echo "$2"; fi; }

command -v flatpak >/dev/null || { dire "Flatpak n'est pas installé : voir README.fr.md." "Flatpak is not installed: see README.md." >&2; exit 1; }

echo "== Obsidian (Flathub)"
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
# (already there when only Flatpak itself had gone missing)
flatpak info --user $APP >/dev/null 2>&1 || flatpak install --user -y --noninteractive flathub $APP

dire "== Pilotes graphiques du téléphone (extension GL)" "== Phone graphics drivers (GL extension)"
if [ -d "$HOME/.local/share/flatpak/extension/org.freedesktop.Platform.GL.host" ]; then
    dire "Extension déjà présente." "Extension already there."
else
    sh "$(dirname "$(readlink -f "$0")")/pilotes.sh"
fi
