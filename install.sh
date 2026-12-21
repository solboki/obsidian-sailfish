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
    rm -f "$HOME/.local/bin/obsidian-sailfish" "$HOME/.local/share/applications/obsidian-sailfish.desktop" "$HOME/.local/share/icons/obsidian-sailfish.png"
    # the icon tool only if this script downloaded it (other adaptations may use it)
    if [ -e "$HOME/.local/share/obsidian-sailfish/outil-icone" ]; then
        rm -f "$HOME/.local/bin/flatpak-runner-icon"
        rm -rf "$HOME/.local/share/obsidian-sailfish"
    fi
    rm -rf "$HOME/.cache/obsidian-sailfish"
    update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
    # Obsidian itself goes too; its settings and the vaults are kept
    flatpak mask --user --remove $APP >/dev/null 2>&1 || true
    flatpak uninstall --user -y --noninteractive $APP 2>/dev/null || true
    flatpak uninstall --user -y --noninteractive --unused 2>/dev/null || true
    dire "Adaptation et Obsidian retirés. Vos coffres ne sont pas touchés ; les réglages d'Obsidian (dont la liste des coffres) sont conservés : rm -rf ~/.var/app/$APP pour les effacer." "Adaptation and Obsidian removed. Your vaults are not touched; Obsidian's settings (among them the list of vaults) are kept: rm -rf ~/.var/app/$APP erases them."
    exit 0
fi

python3 -c "import dbus, gi" 2>/dev/null || {
    dire "Il manque python3-dbus ou python3-gobject (devel-su pkcon install python3-dbus python3-gobject)." "python3-dbus or python3-gobject is missing (devel-su pkcon install python3-dbus python3-gobject)." >&2; exit 1; }

# Obsidian itself and the phone's graphics drivers
"$ICI/preparer.sh"
ARCH=$(uname -m)

dire "== Pont graphique (egl-pont)" "== Graphics bridge (egl-pont)"
# --precompile: use the prebuilt libraries even where gcc is installed
if [ "$1" != "--precompile" ] && command -v gcc >/dev/null; then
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
    # no compiler: the prebuilt libraries of the latest GitHub Release
    dire "Téléchargement du pont graphique précompilé." "Downloading the prebuilt graphics bridge."
    URL=https://github.com/solboki/obsidian-sailfish/releases/latest/download
    TMP="$ICI/egl-pont/.telechargement"
    rm -rf "$TMP"; mkdir -p "$TMP"
    if (cd "$TMP" && for f in libEGL.so.1 libxl-pont.so SHA256SUMS; do curl -fsSL -o "$f" "$URL/$f" || exit 1; done && sha256sum -c SHA256SUMS >/dev/null); then
        chmod +x "$TMP/libEGL.so.1" "$TMP/libxl-pont.so"
        mv -f "$TMP/libEGL.so.1" "$TMP/libxl-pont.so" "$ICI/egl-pont/"
    else
        dire "Téléchargement impossible : Obsidian utilisera le rendu logiciel (lent). Voir README.fr.md." "Download failed: Obsidian will use software rendering (slow). See README.md." >&2
    fi
    rm -rf "$TMP"
fi

dire "== Lanceur" "== Launcher"
mkdir -p "$HOME/.local/bin"
ln -sf "$ICI/obsidian-sailfish" "$HOME/.local/bin/obsidian-sailfish"
"$ICI/lanceur.sh" "$HOME/.local/bin/obsidian-sailfish"

echo
dire "Terminé : « Obsidian » apparaît dans la grille des applications." "Done: “Obsidian” now appears in the app grid."
dire "Indiquez d'abord votre coffre : $ICI/coffre <dossier>" "First tell it where your vault is: $ICI/coffre <folder>"
if [ "$(cat /proc/sys/fs/inotify/max_user_watches 2>/dev/null || echo 0)" -lt 200000 ]; then
    dire "Si Obsidian refuse d'ouvrir un coffre (ENOSPC), relevez la limite inotify : voir README.fr.md." "If Obsidian refuses to open a vault (ENOSPC), raise the inotify limit: see README.md."
fi
dire "Ne déplacez pas ce dossier ($ICI) : le lanceur y renvoie." "Do not move this folder ($ICI): the launcher points to it."
