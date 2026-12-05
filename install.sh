#!/bin/sh
# Installs the Sailfish OS adaptation of Obsidian (official Flathub Flatpak).
# Everything is installed for the current user; nothing needs root, except
# installing Flatpak itself beforehand (see README.md).
set -e
ICI="$(dirname "$(readlink -f "$0")")"
APP=md.obsidian.Obsidian
# messages in French or English depending on the system language
case "${LC_ALL:-${LC_MESSAGES:-$LANG}}" in fr*) FR=1 ;; *) FR= ;; esac
dire() { if [ -n "$FR" ]; then echo "$1"; else echo "$2"; fi; }

[ "$(id -u)" -ne 0 ] || { dire "À lancer en utilisateur normal, pas en root." "Run as a normal user, not as root." >&2; exit 1; }

if [ "$1" = "--desinstaller" ]; then
    rm -f "$HOME/.local/bin/obsidian-sailfish" "$HOME/.local/share/applications/obsidian-sailfish.desktop"
    rm -rf "$HOME/.cache/obsidian-sailfish"
    update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
    dire "Adaptation retirée. Obsidian, ses réglages et vos coffres sont conservés (flatpak uninstall --user $APP pour retirer Obsidian)." "Adaptation removed. Obsidian, its settings and your vaults are kept (flatpak uninstall --user $APP to remove Obsidian)."
    exit 0
fi

command -v flatpak >/dev/null || { dire "Flatpak n'est pas installé : voir README.fr.md." "Flatpak is not installed: see README.md." >&2; exit 1; }
python3 -c "import dbus, gi" 2>/dev/null || {
    dire "Il manque python3-dbus ou python3-gobject (devel-su pkcon install python3-dbus python3-gobject)." "python3-dbus or python3-gobject is missing (devel-su pkcon install python3-dbus python3-gobject)." >&2; exit 1; }

echo "== Obsidian (Flathub)"
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y --noninteractive flathub $APP

dire "== Pilotes graphiques du téléphone (extension GL)" "== Phone graphics drivers (GL extension)"
ARCH=$(uname -m)
SYNC=/usr/share/flatpak-runner/scripts/flatpak-extension-hybris
[ "$ARCH" = aarch64 ] && SYNC="$SYNC-aarch64"
if [ -d "$HOME/.local/share/flatpak/extension/org.freedesktop.Platform.GL.host" ]; then
    dire "Extension déjà présente." "Extension already there."
elif [ -x "$SYNC" ]; then
    "$SYNC"
else
    dire "flatpak-runner est absent : pas d'extension GL, Obsidian utilisera le rendu logiciel (lent)." "flatpak-runner is missing: no GL extension, Obsidian will use software rendering (slow)." >&2
fi

dire "== Pont graphique (egl-pont)" "== Graphics bridge (egl-pont)"
if command -v gcc >/dev/null; then
    # built aside then moved: a running Obsidian keeps its own copy
    gcc -O1 -g -shared -fPIC -o "$ICI/egl-pont/libEGL.so.1.tmp" "$ICI/egl-pont/egl_pont.c" -ldl
    mv -f "$ICI/egl-pont/libEGL.so.1.tmp" "$ICI/egl-pont/libEGL.so.1"
    gcc -O1 -g -shared -fPIC -o "$ICI/egl-pont/libxl-pont.so.tmp" "$ICI/egl-pont/xl_pont.c"
    mv -f "$ICI/egl-pont/libxl-pont.so.tmp" "$ICI/egl-pont/libxl-pont.so"
    BINAIRE="$HOME/.local/share/flatpak/app/$APP/current/active/files/obsidian"
    if [ "$(sed -n 's/^sha256 //p' "$ICI/egl-pont/adresses.txt")" != "$(sha256sum "$BINAIRE" | cut -d' ' -f1)" ]; then
        dire "Attention : egl-pont/adresses.txt ne correspond pas à cette version d'Obsidian ; rendu logiciel (lent) tant qu'elle n'est pas régénérée (voir README.fr.md)." "Warning: egl-pont/adresses.txt does not match this Obsidian version; software rendering (slow) until it is regenerated (see README.md)." >&2
    fi
else
    dire "gcc est absent : le pont graphique n'est pas compilé, Obsidian utilisera le rendu logiciel (lent). Voir README.fr.md." "gcc is missing: the graphics bridge is not built, Obsidian will use software rendering (slow). See README.md." >&2
fi

dire "== Lanceur" "== Launcher"
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
ln -sf "$ICI/obsidian-sailfish" "$HOME/.local/bin/obsidian-sailfish"
cat > "$HOME/.local/share/applications/obsidian-sailfish.desktop" <<FIN
[Desktop Entry]
Type=Application
Name=Obsidian
Icon=$HOME/.local/share/flatpak/exports/share/icons/hicolor/512x512/apps/$APP.png
Exec=$HOME/.local/bin/obsidian-sailfish
Categories=Office;

[X-Sailjail]
Sandboxing=Disabled
FIN
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo
dire "Terminé : « Obsidian » apparaît dans la grille des applications." "Done: “Obsidian” now appears in the app grid."
dire "Indiquez d'abord votre coffre : $ICI/coffre <dossier>" "First tell it where your vault is: $ICI/coffre <folder>"
if [ "$(cat /proc/sys/fs/inotify/max_user_watches 2>/dev/null || echo 0)" -lt 200000 ]; then
    dire "Si Obsidian refuse d'ouvrir un coffre (ENOSPC), relevez la limite inotify : voir README.fr.md." "If Obsidian refuses to open a vault (ENOSPC), raise the inotify limit: see README.md."
fi
dire "Ne déplacez pas ce dossier ($ICI) : le lanceur y renvoie." "Do not move this folder ($ICI): the launcher points to it."
