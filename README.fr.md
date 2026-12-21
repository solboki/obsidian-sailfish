# Obsidian sur Sailfish OS (adaptation Flatpak)

*[English](README.md)*

Ce projet fait tourner **l'Obsidian officiel de Flathub, non modifié**, sur
Sailfish OS, avec l'interface téléphone d'Obsidian, le tactile, le clavier
Sailfish et l'accélération graphique. Il ne contient aucun code d'Obsidian :
seulement ce qu'il faut autour.

Projet indépendant, sans lien avec Obsidian (Dynalist Inc.) ni Jolla. Il
s'appuie sur [firefox-sailfish](https://github.com/solboki/firefox-sailfish),
dont il reprend le relais Wayland.

## Ce que ça apporte

- **Relais Wayland** (`wl-relais.py`) entre Obsidian et Lipstick : Obsidian
  démarre (Lipstick n'offre que `wl_compositor` v3), le tactile fonctionne sur
  tout l'écran, le clavier virtuel Sailfish (Maliit) fonctionne avec les
  suggestions de mots, les menus réagissent aux appuis.
- **Interface téléphone** : la disposition mobile d'Obsidian est activée (la
  version Flathub est l'application de bureau), les panneaux latéraux laissent
  la note visible comme sur Android, le choix du coffre tient à l'écran.
- **Accélération graphique** : Obsidian dessine avec les pilotes GLES Android
  (hybris) du téléphone, au rythme de l'écran. Sans elle, le rendu logiciel
  fonctionne mais il est poussif.

## Prérequis

- Sailfish OS sur aarch64 (développé sur Sailfish OS 5.2).
- `flatpak` (paquet de rinigus, dépôt OBS `home:rinigus:flatpak`). Sailfish
  ne le fournit pas : voir l'avertissement ci-dessous. Flatpak Runner n'est
  pas nécessaire.
- `python3-dbus`, `python3-gobject` (installés avec le paquet RPM).
- `gcc` pour compiler le petit pont graphique (facultatif : sans lui,
  l'installateur télécharge les bibliothèques précompilées de la dernière
  [Release](https://github.com/solboki/obsidian-sailfish/releases)).
- Une limite inotify plus haute que celle de Sailfish, sinon Obsidian refuse
  d'ouvrir un coffre (`ENOSPC`). En root (`devel-su`) :

  ```sh
  echo fs.inotify.max_user_watches=524288 > /etc/sysctl.d/91-inotify.conf
  sysctl -p /etc/sysctl.d/91-inotify.conf
  ```

Ce sont les seules étapes qui demandent root.

> **À lire avant d'installer : un dépôt de logiciels est ajouté à votre
> téléphone.** Obsidian fonctionne grâce à Flatpak, qui ne fait pas partie de
> Sailfish OS. Si Flatpak manque, le premier démarrage de l'application
> **demande votre accord**, puis ajoute le dépôt de rinigus
> (`https://repo.sailfishos.org/obs/home:/rinigus:/flatpak/`) aux sources de
> logiciels du téléphone et en installe le paquet `flatpak` et ses
> dépendances, en root. Rien n'est ajouté sans cet accord. Le dépôt et
> ces paquets **restent sur le téléphone**, et sont mis à jour par ce
> dépôt, même après la désinstallation d'Obsidian. Pour les retirer :
> `devel-su pkcon remove flatpak` et
> `devel-su ssu rr rinigus-flatpak`.

## Installation

### Paquet RPM

Le plus simple. Téléchargez sur le téléphone le dernier
`obsidian-sailfish-*.aarch64.rpm` des
[Releases](https://github.com/solboki/obsidian-sailfish/releases) et
installez-le :

```sh
devel-su pkcon install-local obsidian-sailfish-*.aarch64.rpm
```

Au premier démarrage, l'application propose d'installer Flatpak s'il manque
(voir l'avertissement ci-dessus). Pour le faire soi-même, avant le premier
démarrage :

```sh
devel-su ssu ar rinigus-flatpak https://repo.sailfishos.org/obs/home:/rinigus:/flatpak/sailfish_latest_aarch64/
devel-su pkcon refresh
devel-su pkcon install flatpak
```

Le paquet relève aussi la limite inotify.

Obsidian lui-même n'est pas dans le paquet : au premier appui sur l'icône
« Obsidian », un écran l'installe depuis Flathub pour votre utilisateur
(plusieurs centaines de mégaoctets, quelques minutes), puis Obsidian démarre.
Jusque-là l'icône est celle du paquet : celle d'Obsidian est fabriquée sur le
téléphone à partir du Flatpak, elle n'est pas redistribuée. Le paquet est
construit par GitHub Actions (`.github/workflows/build-rpm.yml`).

Pour désinstaller : appui long sur l'icône dans la grille des applications,
ou Harpoon, ou `devel-su pkcon remove obsidian-sailfish`. Obsidian lui-même
(le Flatpak) est retiré aussi. Vos coffres ne sont jamais touchés ; les
réglages d'Obsidian (dont la liste des coffres) sont conservés, et
`rm -rf ~/.var/app/md.obsidian.Obsidian` les efface.

[![Ajouter à Harpoon](add-to-harpoon.png)](https://github.com/JuhaniLehtimaeki/Harpoon)

Avec [Harpoon](https://github.com/JuhaniLehtimaeki/Harpoon), scannez ce code
(ou ajoutez `https://github.com/solboki/obsidian-sailfish`) pour installer le
paquet et suivre ses mises à jour.

### Depuis les sources

```sh
git clone https://github.com/solboki/obsidian-sailfish ~/src/obsidian-sailfish
cd ~/src/obsidian-sailfish
./install.sh
./coffre ~/Documents/MonCoffre
```

Le script installe Obsidian depuis Flathub pour l'utilisateur (`--user`),
prépare l'extension graphique du téléphone si besoin, compile le pont
graphique, puis crée le lanceur. `coffre <dossier>` indique à Obsidian quel
coffre (dossier de notes) ouvrir ; `coffre` seul liste les coffres connus. Le
dossier cloné doit rester en place. Mise à jour : `git pull`, `./install.sh`,
puis relancer Obsidian. Retrait : `./install.sh --desinstaller`
(Obsidian part aussi ; ses réglages et vos coffres sont conservés).

L'icône du lanceur est mise à la forme Sailfish par `flatpak-runner-icon`, de
[solboki/flatpak-runner](https://github.com/solboki/flatpak-runner) : le
script le télécharge dans `~/.local/bin` s'il n'est pas déjà installé
(aarch64), et garde l'icône d'origine d'Obsidian en cas d'échec.

## Fonctionnement

| Fichier | Rôle |
| --- | --- |
| `obsidian-sailfish` | lanceur : démarre le relais, le veilleur, puis Obsidian |
| `wl-relais.py`, `maliit_pont.py` | relais Wayland et pont vers le clavier Sailfish (copie de ceux de firefox-sailfish, modifiée pour Chromium) |
| `veilleur.py`, `starter.css` | pendant qu'Obsidian tourne : active l'interface téléphone, adapte le choix du coffre et les panneaux latéraux, relance un Obsidian gelé |
| `selecteur.js` | sélecteur dans la page pour choisir un dossier ou un fichier et pour en enregistrer un (export PDF et image, extensions), à la place du dialogue GTK que Lipstick affiche mal |
| `liens.js` | confie les liens destinés à d'autres applications (web, courriel, téléphone) au service d'ouverture de Sailfish, le portail Flatpak prévu pour cela n'existant pas sur Sailfish |
| `preparer.sh`, `pilotes.sh`, `lanceur.sh`, `qml/`, `rpm/` | préparation par utilisateur (Obsidian depuis Flathub, pilotes graphiques avec le script de Flatpak Runner), entrée de la grille des applications et son icône, écran de premier lancement et fabrication du paquet RPM |
| `prerequis.sh` | service root du paquet : installe Flatpak depuis le dépôt de rinigus quand l'utilisateur l'accepte sur l'écran de premier lancement |
| `masquer_doublon.sh` | masque le second lanceur d'Obsidian que crée l'application « Flatpak » (Flatpak Runner), si l'utilisateur l'a |
| `mise_a_jour.py`, `mettre_a_jour.sh`, `obsidian-valide` | mises à jour d'Obsidian lui-même : version essayée avec cette publication, proposée après une mise à jour du paquet |
| `coffre` | enregistre le coffre à ouvrir |
| `rafraichissement.py` | lit la fréquence de l'écran |
| `egl-pont/egl_pont.c` | `libEGL.so.1` placée devant le pilote du téléphone : répond à la demande d'affichage GBM de Chromium par l'affichage Wayland du pilote, cadence les images au rythme de l'écran |
| `egl-pont/xl_pont.c`, `egl-pont/prepare.py`, `egl-pont/adresses.txt` | font utiliser au greffon Wayland du pilote la libwayland de Chromium (liée en statique) au lieu d'une seconde copie sur la même connexion |
| `egl-pont/adresses.py` | régénère `adresses.txt` pour une autre version d'Obsidian |
| `cdp.py`, `appui`, `symboliser.py` | outils de diagnostic |

L'échelle d'affichage est calculée d'après la largeur de l'écran (fenêtre de
375 points de large) ; `OBSIDIAN_SAILFISH_ECHELLE=2.5` force une autre valeur.
`OBSIDIAN_SAILFISH_GPU=0` demande le rendu logiciel,
`OBSIDIAN_SAILFISH_MHZ=60000` garde les 60 Hz de Chromium,
`WL_RELAIS_PREDICTION=0` coupe les suggestions de mots, `WL_RELAIS_DEBUG=1`
rend le relais bavard. Le journal du dernier lancement est dans
`~/.cache/obsidian-sailfish/journal.log`. Les commentaires sont en anglais ;
les identifiants et les messages du journal sont en français.

### Mises à jour d'Obsidian lui-même

Rien ne met à jour un Flatpak tout seul sur Sailfish, et l'accélération
graphique ne marche qu'avec la version d'Obsidian pour laquelle ce projet a
été publié. Obsidian est donc mis à jour à travers ce paquet :

- chaque publication nomme, dans `obsidian-valide`, la version d'Obsidian
  avec laquelle elle a été essayée, et apporte le `egl-pont/adresses.txt`
  correspondant ;
- après une mise à jour du paquet (Harpoon, ou un RPM plus récent), le
  démarrage suivant propose d'amener Obsidian à cette version : « Mettre à
  jour » ou « Plus tard » ;
- Obsidian est masqué dans Flatpak, pour qu'un simple `flatpak update`
  n'amène pas une version non essayée ; à la première installation, c'est la
  version essayée qui est prise, même si Flathub est déjà plus loin.

La mise à jour interne d'Obsidian, dans l'application, ne renouvelle que le
code de son interface et continue de fonctionner comme d'habitude. Pour gérer
le Flatpak vous-même, créez le fichier vide
`~/.config/obsidian-sailfish/mises-a-jour-libres` et lancez
`flatpak mask --user --remove md.obsidian.Obsidian` ; `mettre_a_jour.sh`
installe la dernière version, essayée ou non. Pour le mainteneur, une tâche
GitHub quotidienne (`veille-obsidian.yml`) ouvre un ticket ici quand Flathub
a une version à essayer.

### Après une mise à jour d'Obsidian

`egl-pont/adresses.txt` contient des adresses dans un binaire précis
d'Obsidian (son SHA-256 est en première ligne ; actuellement Obsidian 1.15.1,
Electron 43.8.9, aarch64). Quand le binaire installé diffère, le lanceur
repasse en rendu logiciel jusqu'à ce que la table soit régénérée à partir des
symboles d'Electron (`electron-v<version>-linux-arm64-symbols.zip`, dans la
Release GitHub d'Electron) :

```sh
python3 egl-pont/adresses.py electron.sym \
    ~/.local/share/flatpak/app/md.obsidian.Obsidian/current/active/files/obsidian \
    > egl-pont/adresses.txt
```

## Limites connues

- Testé sur un seul modèle de téléphone (GPU Mali, écran 90 Hz) et un seul
  coffre.
- L'accélération graphique s'arrête après chaque mise à jour d'Obsidian, tant
  que `adresses.txt` n'est pas régénéré (voir ci-dessus).
- Pendant qu'il tourne, Obsidian écoute sur un port DevTools local (9229, ce
  téléphone uniquement) : le veilleur en a besoin, et tout programme du
  téléphone pourrait s'en servir pour piloter Obsidian.
- Les menus natifs d'Obsidian (comme les trois points à côté d'un coffre dans
  le gestionnaire de coffres) ne sont pas adaptés ; le choix des dossiers et
  des fichiers passe par le sélecteur dans la page, à la place du dialogue de
  bureau.
- Mode paysage non géré.
- Les fonctions propres aux vraies applications mobiles, absentes de la
  version de bureau, restent absentes.

## Comment c'est fait

Le code a été écrit avec l'aide d'un assistant IA (Claude Fable, d'Anthropic),
travaillant sur le téléphone lui-même sous la direction de l'auteur, et testé
par l'auteur. Relectures et corrections bienvenues.

## Licence

[Mozilla Public License 2.0](LICENSE). `pilotes.sh` vient de Flatpak Runner, de
rinigus, sous licence BSD 3 clauses (`LICENSE.flatpak-runner`).
