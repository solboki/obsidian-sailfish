#!/bin/sh
# Updates Obsidian (Flathub) for the user: to the Flathub commit given as
# argument, or to the latest version without argument. Used by the update
# screen (qml/); run by hand without argument, it installs the latest
# version, tested or not (see obsidian-valide).
set -e
APP=md.obsidian.Obsidian
ICI="$(dirname "$(readlink -f "$0")")"
case "${LC_ALL:-${LC_MESSAGES:-$LANG}}" in fr*) FR=1 ;; *) FR= ;; esac
dire() { if [ -n "$FR" ]; then echo "$1"; else echo "$2"; fi; }

if flatpak ps --columns=application 2>/dev/null | grep -q "^$APP\$"; then
    dire "Obsidian est ouvert : fermez-le d'abord." "Obsidian is running: close it first." >&2
    exit 1
fi
# Obsidian is masked against plain "flatpak update" (mise_a_jour.py): the
# mask is lifted for this update only.
MASQUE=
[ -e "${XDG_CONFIG_HOME:-$HOME/.config}/obsidian-sailfish/mises-a-jour-libres" ] || MASQUE=1
flatpak mask --user --remove $APP >/dev/null 2>&1 || true
remasquer() { [ -z "$MASQUE" ] || flatpak mask --user $APP >/dev/null 2>&1 || true; }
trap remasquer EXIT

dire "== Mise à jour d'Obsidian (Flathub)" "== Updating Obsidian (Flathub)"
if [ -n "$1" ]; then
    flatpak update --user -y --noninteractive --commit="$1" $APP
else
    flatpak update --user -y --noninteractive $APP
fi

# a new Obsidian may come with a new runtime: the phone's graphics drivers
# are prepared again for it
dire "== Pilotes graphiques du téléphone (extension GL)" "== Phone graphics drivers (GL extension)"
sh "$ICI/pilotes.sh"
flatpak uninstall --user -y --noninteractive --unused >/dev/null 2>&1 || true
