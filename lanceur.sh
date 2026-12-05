#!/bin/sh
# Writes the user's launcher (app grid entry) for the command given as
# argument, with Obsidian's own icon put in the Sailfish shape. The icon is
# made on the phone from the one the Flatpak exports: it is not redistributed.
# Used by install.sh and by the RPM package (at installation, then again once
# Obsidian is there).
EXEC="${1:?usage: lanceur.sh <command>}"
APP=md.obsidian.Obsidian
# messages in French or English depending on the system language
case "${LC_ALL:-${LC_MESSAGES:-$LANG}}" in fr*) FR=1 ;; *) FR= ;; esac
dire() { if [ -n "$FR" ]; then echo "$1"; else echo "$2"; fi; }

mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
if [ ! -d "$HOME/.local/share/flatpak/app/$APP" ]; then
    # Obsidian is not installed yet (RPM package before its first start)
    ICONE=icon-launcher-default
else
    # flatpak-runner-icon (https://github.com/solboki/flatpak-runner) shapes
    # the icon. Any failure here falls back to the icon exported by Flatpak.
    ICONE="$HOME/.local/share/icons/obsidian-sailfish.png"
    OUTIL=$(PATH="$HOME/.local/bin:$PATH" command -v flatpak-runner-icon || true)
    if [ -z "$OUTIL" ] && [ "$(uname -m)" = aarch64 ]; then
        OUTIL_URL=https://github.com/solboki/flatpak-runner/releases/download/v0.9.2/flatpak-runner-icon-aarch64
        OUTIL_SHA=7e80444c1ab98f6d0e3a06b1a959c6c11252e77ecf82555bdbe84798ac469038
        TMP="$HOME/.local/bin/.flatpak-runner-icon.tmp"
        if curl -fsSL -o "$TMP" "$OUTIL_URL" && [ "$(sha256sum "$TMP" | cut -d' ' -f1)" = "$OUTIL_SHA" ]; then
            chmod +x "$TMP"
            mv -f "$TMP" "$HOME/.local/bin/flatpak-runner-icon"
            OUTIL="$HOME/.local/bin/flatpak-runner-icon"
            # remembered so that uninstalling only removes what was put here
            mkdir -p "$HOME/.local/share/obsidian-sailfish"
            : > "$HOME/.local/share/obsidian-sailfish/outil-icone"
        fi
        rm -f "$TMP"
    fi
    if [ -z "$OUTIL" ] || ! "$OUTIL" "$APP" "$ICONE" >/dev/null 2>&1 || [ ! -s "$ICONE" ]; then
        dire "Icône au style Sailfish indisponible : icône d'origine conservée." "Sailfish-style icon unavailable: keeping the original icon." >&2
        ICONE="$HOME/.local/share/flatpak/exports/share/icons/hicolor/512x512/apps/$APP.png"
    fi
fi
# written aside then moved: the app grid never reads a half-written file
cat > "$HOME/.local/share/applications/.obsidian-sailfish.tmp" <<FIN
[Desktop Entry]
Type=Application
Name=Obsidian
Icon=$ICONE
Exec=$EXEC
Categories=Office;
X-Flatpak=$APP

[X-Sailjail]
Sandboxing=Disabled
FIN
mv -f "$HOME/.local/share/applications/.obsidian-sailfish.tmp" "$HOME/.local/share/applications/obsidian-sailfish.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
