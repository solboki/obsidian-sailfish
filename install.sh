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
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
ln -sf "$ICI/obsidian-sailfish" "$HOME/.local/bin/obsidian-sailfish"

# Launcher icon in the Sailfish shape, made by flatpak-runner-icon
# (https://github.com/solboki/flatpak-runner). Any failure here falls back
# to the icon exported by Flatpak.
ICONE="$HOME/.local/share/icons/obsidian-sailfish.png"
OUTIL=$(PATH="$HOME/.local/bin:$PATH" command -v flatpak-runner-icon || true)
if [ -z "$OUTIL" ] && [ "$ARCH" = aarch64 ]; then
    OUTIL_URL=https://github.com/solboki/flatpak-runner/releases/download/v0.9.2/flatpak-runner-icon-aarch64
    OUTIL_SHA=7e80444c1ab98f6d0e3a06b1a959c6c11252e77ecf82555bdbe84798ac469038
    TMP="$HOME/.local/bin/.flatpak-runner-icon.tmp"
    if curl -fsSL -o "$TMP" "$OUTIL_URL" && [ "$(sha256sum "$TMP" | cut -d' ' -f1)" = "$OUTIL_SHA" ]; then
        chmod +x "$TMP"
        mv -f "$TMP" "$HOME/.local/bin/flatpak-runner-icon"
        OUTIL="$HOME/.local/bin/flatpak-runner-icon"
        # remembered so that --desinstaller only removes what was put here
        mkdir -p "$HOME/.local/share/obsidian-sailfish"
        : > "$HOME/.local/share/obsidian-sailfish/outil-icone"
    fi
    rm -f "$TMP"
fi
if [ -z "$OUTIL" ] || ! "$OUTIL" "$APP" "$ICONE" >/dev/null 2>&1 || [ ! -s "$ICONE" ]; then
    dire "Icône au style Sailfish indisponible : icône d'origine conservée." "Sailfish-style icon unavailable: keeping the original icon." >&2
    ICONE="$HOME/.local/share/flatpak/exports/share/icons/hicolor/512x512/apps/$APP.png"
fi
cat > "$HOME/.local/share/applications/obsidian-sailfish.desktop" <<FIN
[Desktop Entry]
Type=Application
Name=Obsidian
Icon=$ICONE
Exec=$HOME/.local/bin/obsidian-sailfish
Categories=Office;
X-Flatpak=$APP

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
