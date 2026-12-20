#!/bin/sh
# Hides the second launcher of Obsidian that the "Flatpak" application
# (Flatpak Runner) generates, if the user has it: that launcher would start
# Obsidian without the Sailfish adaptation. Flatpak Runner writes its
# launchers again every time it is opened, so this runs from a systemd path
# unit of the user (rpm/obsidian-sailfish-doublon.*) and at every start of
# Obsidian.
F="$HOME/.local/share/applications/flatpak-runner-autogen-md.obsidian.Obsidian.desktop"
# A few passes: the unit may start us while the launcher is still being
# written, and misses what happens while we run.
for passe in 1 2 3; do
    if [ -f "$F" ] && ! grep -q '^NoDisplay=true' "$F"; then
        sed -i '/^\[Desktop Entry\]/a NoDisplay=true' "$F"
    fi
    [ "$1" = --une-fois ] && break
    sleep 1
done
