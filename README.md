# Obsidian on Sailfish OS (Flatpak adaptation)

*[Français](README.fr.md)*

This project runs the **official, unmodified Obsidian from Flathub** on
Sailfish OS, with Obsidian's own phone interface, touch, the Sailfish keyboard
and hardware-accelerated graphics. It contains no Obsidian code: only what is
needed around it.

Independent project, not affiliated with Obsidian (Dynalist Inc.) or Jolla.
It builds on [firefox-sailfish](https://github.com/solboki/firefox-sailfish),
whose Wayland relay it reuses.

## What it brings

- **Wayland relay** (`wl-relais.py`) between Obsidian and Lipstick: Obsidian
  starts (Lipstick only offers `wl_compositor` v3), touch works on the whole
  screen, the Sailfish virtual keyboard (Maliit) works with word suggestions,
  menus react to taps.
- **Phone interface**: Obsidian's mobile layout is switched on (the Flathub
  build is the desktop application), side panels leave the note visible as on
  Android, the vault chooser fits the screen.
- **Hardware graphics**: Obsidian draws with the phone's Android (hybris)
  GLES drivers, at the screen's refresh rate. Without it, software rendering
  works but is sluggish.

## Requirements

- Sailfish OS on aarch64 (developed on Sailfish OS 5.2).
- `flatpak` (rinigus' package, OBS repository `home:rinigus:flatpak`).
  Sailfish does not provide it: see the notice below. Flatpak Runner is not
  needed.
- `python3-dbus`, `python3-gobject` (installed with the RPM package).
- `gcc` to build the small graphics bridge (optional: without it, the
  installer downloads the prebuilt libraries of the latest
  [Release](https://github.com/solboki/obsidian-sailfish/releases)).
- A higher inotify limit than the Sailfish default, or Obsidian refuses to
  open a vault (`ENOSPC`). As root (`devel-su`):

  ```sh
  echo fs.inotify.max_user_watches=524288 > /etc/sysctl.d/91-inotify.conf
  sysctl -p /etc/sysctl.d/91-inotify.conf
  ```

These are the only steps that need root.

> **Please read before installing: a software repository is added to your
> phone.** Obsidian runs through Flatpak, which is not part of Sailfish OS.
> If Flatpak is missing, the first start of the app **asks for your
> agreement**, then adds rinigus's repository
> (`https://repo.sailfishos.org/obs/home:/rinigus:/flatpak/`) to the phone's
> software sources and installs the package `flatpak` and its dependencies
> from it, as root. Nothing is added without that agreement. The repository
> and these packages **stay on the phone**, and are updated from that
> repository, even after Obsidian is uninstalled. To remove them:
> `devel-su pkcon remove flatpak` and
> `devel-su ssu rr rinigus-flatpak`.

## Installation

### RPM package

The simplest way. Download the latest `obsidian-sailfish-*.aarch64.rpm` from
the [Releases](https://github.com/solboki/obsidian-sailfish/releases) on the
phone and install it:

```sh
devel-su pkcon install-local obsidian-sailfish-*.aarch64.rpm
```

At the first start, the app offers to install Flatpak if it is missing (see
the notice above). To do it yourself instead, before the first start:

```sh
devel-su ssu ar rinigus-flatpak https://repo.sailfishos.org/obs/home:/rinigus:/flatpak/sailfish_latest_aarch64/
devel-su pkcon refresh
devel-su pkcon install flatpak
```

The package also raises the inotify limit.

Obsidian itself is not in the package: the first time you
touch the “Obsidian” icon, a screen installs it from Flathub for your user
(several hundred megabytes, a few minutes), then Obsidian starts. Until then
the icon is the package's own: Obsidian's is made on the phone from the
Flatpak, it is not redistributed. The package is built by GitHub Actions
(`.github/workflows/build-rpm.yml`).

To uninstall: long press on the icon in the app grid, or Harpoon, or
`devel-su pkcon remove obsidian-sailfish`. Obsidian itself (the Flatpak) is
removed too. Your vaults are never touched; Obsidian's settings (among them
the list of vaults) are kept, and `rm -rf ~/.var/app/md.obsidian.Obsidian`
erases them.

[![Add to Harpoon](add-to-harpoon.png)](https://github.com/JuhaniLehtimaeki/Harpoon)

With [Harpoon](https://github.com/JuhaniLehtimaeki/Harpoon), scan this code
(or add `https://github.com/solboki/obsidian-sailfish`) to install the package
and follow its updates.

### From the sources

```sh
git clone https://github.com/solboki/obsidian-sailfish ~/src/obsidian-sailfish
cd ~/src/obsidian-sailfish
./install.sh
./coffre ~/Documents/MyVault
```

The script installs Obsidian from Flathub for the user (`--user`), prepares
the phone's graphics extension if needed, builds the graphics bridge, then
creates the launcher. `coffre <folder>` tells Obsidian which vault (folder of
notes) to open; `coffre` alone lists the known vaults. The cloned folder must
stay in place. Update: `git pull`, `./install.sh`, then restart Obsidian.
Removal: `./install.sh --desinstaller` (Obsidian goes too; its settings and
your vaults are kept).

The launcher icon is given the Sailfish shape by `flatpak-runner-icon`, from
[solboki/flatpak-runner](https://github.com/solboki/flatpak-runner): the
script downloads it to `~/.local/bin` when it is not installed yet (aarch64),
and keeps the original Obsidian icon when that fails.

## How it works

| File | Role |
| --- | --- |
| `obsidian-sailfish` | launcher: starts the relay, the watcher, then Obsidian |
| `wl-relais.py`, `maliit_pont.py` | Wayland relay and bridge to the Sailfish keyboard (copy of the firefox-sailfish ones, with changes for Chromium) |
| `veilleur.py`, `starter.css` | while Obsidian runs: switches the phone interface on, adapts the vault chooser and the side panels, restarts a frozen Obsidian |
| `selecteur.js` | in-page chooser to pick a folder or a file and to save one (PDF and image export, plugins), in place of the GTK dialog that Lipstick cannot show properly |
| `liens.js` | hands links meant for other applications (web, mail, phone) to Sailfish's opening service, as the Flatpak portal for them does not exist on Sailfish |
| `preparer.sh`, `pilotes.sh`, `lanceur.sh`, `qml/`, `rpm/` | per-user setup (Obsidian from Flathub, graphics drivers with Flatpak Runner's script), the app grid entry and its icon, the first-start screen and the RPM packaging |
| `prerequis.sh` | root service of the package: installs Flatpak from rinigus's repository when the user agrees on the first-start screen |
| `masquer_doublon.sh` | hides the second launcher of Obsidian that the "Flatpak" application (Flatpak Runner) makes, if the user has it |
| `mise_a_jour.py`, `mettre_a_jour.sh`, `obsidian-valide` | updates of Obsidian itself: the version this release was tested with, offered after an update of the package |
| `coffre` | registers the vault to open |
| `rafraichissement.py` | reads the screen's refresh rate |
| `egl-pont/egl_pont.c` | `libEGL.so.1` placed in front of the phone's driver: answers Chromium's request for a GBM display with the driver's Wayland display, paces frames at the screen's rate |
| `egl-pont/xl_pont.c`, `egl-pont/prepare.py`, `egl-pont/adresses.txt` | make the driver's Wayland plugin use Chromium's own (statically linked) libwayland instead of a second copy on the same connection |
| `egl-pont/adresses.py` | rebuilds `adresses.txt` for another Obsidian version |
| `cdp.py`, `appui`, `symboliser.py` | diagnostic tools |

The display scale is computed from the screen width (375-point wide window);
`OBSIDIAN_SAILFISH_ECHELLE=2.5` forces another value.
`OBSIDIAN_SAILFISH_GPU=0` asks for software rendering,
`OBSIDIAN_SAILFISH_MHZ=60000` keeps Chromium's own 60 Hz,
`WL_RELAIS_PREDICTION=0` turns word suggestions off, `WL_RELAIS_DEBUG=1` makes
the relay verbose. The log of the last run is in
`~/.cache/obsidian-sailfish/journal.log`. Comments are in English; identifiers
and log messages are in French.

### Updates of Obsidian itself

Nothing updates a Flatpak by itself on Sailfish, and hardware graphics only
work with the Obsidian build this project was released for. So Obsidian is
updated through this package:

- each release names, in `obsidian-valide`, the Obsidian build it was tested
  with, and brings the matching `egl-pont/adresses.txt`;
- after an update of the package (Harpoon, or a newer RPM), the next start
  offers to bring Obsidian to that build: “Update” or “Later”;
- Obsidian is masked in Flatpak, so that a plain `flatpak update` does not
  bring an untested build; at the first installation, the tested build is
  taken even when Flathub is already ahead.

Obsidian's own updater, inside the app, only renews its interface code and
keeps working as usual. To manage the Flatpak yourself instead, create the
empty file `~/.config/obsidian-sailfish/mises-a-jour-libres` and run
`flatpak mask --user --remove md.obsidian.Obsidian`; `mettre_a_jour.sh`
installs the latest version, tested or not. For the maintainer, a daily
GitHub workflow (`veille-obsidian.yml`) opens an issue here when Flathub has
a version to test.

### After an Obsidian update

`egl-pont/adresses.txt` holds addresses inside one precise Obsidian binary
(its SHA-256 is on the first line; currently Obsidian 1.15.1, Electron 43.8.9,
aarch64). When the installed binary differs, the launcher falls back to
software rendering until the table is rebuilt from Electron's symbols
(`electron-v<version>-linux-arm64-symbols.zip`, from Electron's GitHub
release):

```sh
python3 egl-pont/adresses.py electron.sym \
    ~/.local/share/flatpak/app/md.obsidian.Obsidian/current/active/files/obsidian \
    > egl-pont/adresses.txt
```

## Known limits

- Tested on a single phone model (Mali GPU, 90 Hz screen) and one vault.
- Hardware graphics stop after each Obsidian update until `adresses.txt` is
  rebuilt (see above).
- While it runs, Obsidian listens on a local DevTools port (9229, this phone
  only): the watcher needs it, and any program running on the phone could use
  it to drive Obsidian.
- Obsidian's native menus (such as the three dots next to a vault in the
  vault manager) are not adapted; choosing folders and files goes through
  the in-page chooser instead of the desktop dialog.
- Landscape mode not handled.
- Features of the real mobile apps that the desktop build lacks stay absent.

## How it was made

The code was written with the help of an AI assistant (Claude Fable, by
Anthropic), working on the phone itself under the author's direction, and
tested by the author. Reviews and corrections are welcome.

## Licence

[Mozilla Public License 2.0](LICENSE). `pilotes.sh` comes from Flatpak Runner by
rinigus, under the BSD 3-clause licence (`LICENSE.flatpak-runner`).
