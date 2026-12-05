"""First start of the RPM package: runs preparer.sh and lanceur.sh, and reports its output
to the progress screen (obsidian-sailfish.qml)."""
import os
import subprocess
import threading

import pyotherside

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def lancer():
    def travail():
        try:
            # Obsidian and the drivers, then the launcher again: it gets Obsidian's icon
            commande = 'sh "$0/preparer.sh" && sh "$0/lanceur.sh" /usr/bin/obsidian-sailfish'
            p = subprocess.Popen(["sh", "-c", commande, ICI], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, universal_newlines=True, errors="replace")
            for ligne in p.stdout:
                ligne = ligne.strip()
                if ligne:
                    pyotherside.send("ligne", ligne)
            code = p.wait()
        except OSError as e:
            pyotherside.send("ligne", str(e))
            code = 1
        pyotherside.send("fin", code)
    threading.Thread(target=travail, daemon=True).start()
