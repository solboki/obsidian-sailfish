#!/usr/bin/env python3
"""Updates of Obsidian itself (the Flathub Flatpak).

Nothing updates a Flatpak by itself on Sailfish, and hardware graphics only
work with the Obsidian build that egl-pont/adresses.txt was made for: any
other build falls back to software rendering (slow). So the updates follow
the package: each release of this project names, in the file
"obsidian-valide", the Obsidian build it was tested with, and brings the
matching adresses.txt. After an update of the package, the launcher offers
to bring Obsidian to that build.
Obsidian is also masked in Flatpak, so that a plain "flatpak update" run for
another application does not bring an untested build.
(Obsidian's own updater, inside the app, only renews its interface code: it
does not touch the Flatpak and needs nothing here.)

  mise_a_jour.py proposition   prints the update to offer; exit status 0
                               when there is one
  mise_a_jour.py plus-recente  prints "oui" when the installed version is
                               newer than the tested one (preparer.sh)
The offer itself is the screen in qml/, shown by the launcher;
mettre_a_jour.sh installs the update.

An empty file ~/.config/obsidian-sailfish/mises-a-jour-libres turns all this
off (no offer, no mask).
"""
import json
import os
import subprocess
import sys
import time

APP = "md.obsidian.Obsidian"
ICI = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "obsidian-sailfish")
ETAT = os.path.join(CONFIG, "mise-a-jour.json")
LIBRES = os.path.join(CONFIG, "mises-a-jour-libres")
JOUR = 86400


def numero(version):
    """'1.15.1' -> (1, 15, 1)"""
    morceaux = []
    for m in str(version).split("."):
        chiffres = ""
        for c in m:
            if not c.isdigit():
                break
            chiffres += c
        morceaux.append(int(chiffres or 0))
    return tuple(morceaux)


def validee():
    v = {}
    try:
        for ligne in open(os.path.join(ICI, "obsidian-valide")):
            if "=" in ligne and not ligne.startswith("#"):
                cle, valeur = ligne.strip().split("=", 1)
                v[cle] = valeur
    except OSError:
        pass
    return v


def installee():
    """(version, commit) of the installed Obsidian, ('', '') if unknown."""
    try:
        sortie = subprocess.run(["flatpak", "info", "--user", APP], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return "", ""
    infos = {}
    for ligne in sortie.splitlines():
        cle, _, valeur = ligne.partition(":")
        infos[cle.strip()] = valeur.strip()
    return infos.get("Version", ""), infos.get("Commit", "")


def lire():
    try:
        with open(ETAT) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def ecrire(etat):
    os.makedirs(CONFIG, exist_ok=True)
    with open(ETAT + ".tmp", "w") as f:
        json.dump(etat, f)
    os.replace(ETAT + ".tmp", ETAT)


def masquer():
    try:
        subprocess.run(["flatpak", "mask", "--user", APP], capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


def choisir(version, commit, valide):
    """What to offer: {} or {"version", "commit"}: the build the package was
    tested with, when it is newer than the installed one."""
    if not (version and valide.get("version") and valide.get("commit")):
        return {}
    if valide["commit"] == commit or numero(valide["version"]) <= numero(version):
        return {}
    return {"version": valide["version"], "commit": valide["commit"]}


def offre():
    """The update to offer now, or {}."""
    if os.path.exists(LIBRES):
        return {}
    version, commit = installee()
    if not version:
        return {}
    etat = lire()
    if not etat.get("masque"):
        # once: an Obsidian installed before this version of the package
        masquer()
        etat["masque"] = True
        ecrire(etat)
    o = choisir(version, commit, validee())
    if not o or time.time() - etat.get("reportee", 0) < JOUR:
        return {}
    return dict(o, installee=version)


def reporter():
    etat = lire()
    etat["reportee"] = int(time.time())
    ecrire(etat)


def faite():
    etat = lire()
    etat.pop("reportee", None)
    ecrire(etat)


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "proposition":
        o = offre()
        if o:
            print(json.dumps(o))
        sys.exit(0 if o else 1)
    elif action == "plus-recente":
        print("oui" if numero(installee()[0]) > numero(validee().get("version") or "9999") else "non")
    else:
        print(__doc__)
        sys.exit(2)
