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
# Hardware graphics only work with the build this release was tested with
# (obsidian-valide): when Flathub is already ahead, that build is taken
# instead; the newer one comes with a later release of this package. Obsidian
# is then masked against a plain "flatpak update" (mise_a_jour.py).
ICI="$(dirname "$(readlink -f "$0")")"
VALIDE=$(sed -n 's/^commit=//p' "$ICI/obsidian-valide" 2>/dev/null)
ACTUEL=$(flatpak info --user --show-commit $APP 2>/dev/null)
if [ -n "$VALIDE" ] && [ -n "$ACTUEL" ] && [ "$VALIDE" != "$ACTUEL" ] &&
   [ ! -e "${XDG_CONFIG_HOME:-$HOME/.config}/obsidian-sailfish/mises-a-jour-libres" ] &&
   [ "$(python3 "$ICI/mise_a_jour.py" plus-recente 2>/dev/null)" = oui ]; then
    dire "== Version d'Obsidian essayée avec cette adaptation" "== Obsidian version tested with this adaptation"
    flatpak update --user -y --noninteractive --commit="$VALIDE" $APP ||
        dire "Version essayée indisponible : Obsidian utilisera le rendu logiciel (lent)." "Tested version unavailable: Obsidian will use software rendering (slow)." >&2
fi
[ -e "${XDG_CONFIG_HOME:-$HOME/.config}/obsidian-sailfish/mises-a-jour-libres" ] ||
    flatpak mask --user $APP >/dev/null 2>&1 || true

dire "== Pilotes graphiques du téléphone (extension GL)" "== Phone graphics drivers (GL extension)"
if [ -d "$HOME/.local/share/flatpak/extension/org.freedesktop.Platform.GL.host" ]; then
    dire "Extension déjà présente." "Extension already there."
else
    sh "$(dirname "$(readlink -f "$0")")/pilotes.sh"
fi
