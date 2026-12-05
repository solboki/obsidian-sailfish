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
flatpak install --user -y --noninteractive flathub $APP

dire "== Pilotes graphiques du téléphone (extension GL)" "== Phone graphics drivers (GL extension)"
SYNC=/usr/share/flatpak-runner/scripts/flatpak-extension-hybris
[ "$(uname -m)" = aarch64 ] && SYNC="$SYNC-aarch64"
if [ -d "$HOME/.local/share/flatpak/extension/org.freedesktop.Platform.GL.host" ]; then
    dire "Extension déjà présente." "Extension already there."
elif [ -x "$SYNC" ]; then
    "$SYNC"
else
    dire "flatpak-runner est absent : pas d'extension GL, Obsidian utilisera le rendu logiciel (lent)." "flatpak-runner is missing: no GL extension, Obsidian will use software rendering (slow)." >&2
fi
