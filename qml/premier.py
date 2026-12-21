"""Screen of the RPM package (obsidian-sailfish.qml). At the first start it
offers to install Flatpak if it is missing (prerequis.sh, through a root
service of the package), then runs preparer.sh and lanceur.sh; when the
launcher has an update of Obsidian to offer (mise_a_jour.py), it runs
mettre_a_jour.sh once the user agrees. The output of the scripts is reported
to the screen."""
import json
import os
import shutil
import subprocess
import sys
import threading
import time

import pyotherside

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ICI)
LANCEUR = 'sh "$0/lanceur.sh" /usr/bin/obsidian-sailfish'


def offre():
    """The update to offer ({} at the first start): set by the launcher."""
    try:
        return json.loads(os.environ.get("OBSIDIAN_SAILFISH_OFFRE") or "{}")
    except ValueError:
        return {}


def _executer(commande, *arguments, apres=None):
    def travail():
        try:
            p = subprocess.Popen(["sh", "-c", commande, ICI] + list(arguments), stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, universal_newlines=True, errors="replace")
            for ligne in p.stdout:
                ligne = ligne.strip()
                if ligne:
                    pyotherside.send("ligne", ligne)
            code = p.wait()
            if code == 0 and apres:
                apres()
        except Exception as e:
            pyotherside.send("ligne", str(e))
            code = 1
        pyotherside.send("fin", code)
    threading.Thread(target=travail, daemon=True).start()
DEMANDE = "/run/obsidian-sailfish/demande"
JOURNAL = "/run/obsidian-sailfish-prerequis.log"


def prerequis():
    """True when Flatpak is installed."""
    return bool(shutil.which("flatpak"))


def installer_prerequis():
    """Asks the root service of the package (prerequis.sh) to install
    Flatpak, follows its log, then goes on with Obsidian."""
    def travail():
        code = 1
        try:
            debut = time.time()
            with open(DEMANDE, "w"):
                pass
            vues = 0
            while time.time() - debut < 1800:
                time.sleep(1)
                try:
                    if os.path.getmtime(JOURNAL) < debut - 2:
                        continue  # log of an earlier request
                    lignes = [l.strip() for l in open(JOURNAL, errors="replace") if l.strip()]
                except OSError:
                    continue
                for ligne in lignes[vues:]:
                    if not ligne.startswith("fin "):
                        pyotherside.send("ligne", ligne)
                vues = len(lignes)
                if lignes and lignes[-1].startswith("fin ") and not os.path.exists(DEMANDE):
                    code = 0 if lignes[-1] == "fin 0" and prerequis() else 1
                    break
        except Exception as e:
            pyotherside.send("ligne", str(e))
        if code == 0:
            lancer()
        else:
            pyotherside.send("fin", 2)
    threading.Thread(target=travail, daemon=True).start()


def lancer():
    # Obsidian and the drivers, then the launcher again: it gets Obsidian's icon
    _executer('sh "$0/preparer.sh" && ' + LANCEUR)


def mettre_a_jour(commit):
    import mise_a_jour
    _executer('sh "$0/mettre_a_jour.sh" "$1" && ' + LANCEUR, commit or "", apres=mise_a_jour.faite)


def reporter():
    import mise_a_jour
    mise_a_jour.reporter()
