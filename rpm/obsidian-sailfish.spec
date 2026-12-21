# Built by .github/workflows/build-rpm.yml, which cross-compiles the two
# libraries of the graphics bridge first: this spec only installs files.
%global debug_package %{nil}
%global _build_id_links none
%global __os_install_post %{nil}
AutoReqProv: no

Name:       obsidian-sailfish
Summary:    Obsidian (official Flathub build) adapted to Sailfish OS
Version:    0.5.0
Release:    1
License:    MPL-2.0
URL:        https://github.com/solboki/obsidian-sailfish
Source0:    %{name}-%{version}.tar.gz
# flatpak is needed too, but comes from a repository that Sailfish does not
# know: required here, the package could not be installed at all without it.
# The first-start screen offers to install it (prerequis.sh). Flatpak Runner
# is not needed: its script for the graphics drivers is shipped (pilotes.sh).
Requires:   rsync
Requires:   python3-base
Requires:   python3-dbus
Requires:   python3-gobject
Requires:   pyotherside-qml-plugin-python3-qt5
Requires:   sailfishsilica-qt5
Requires:   libsailfishapp-launcher

%description
Runs the official Obsidian Flatpak on a Sailfish OS phone: phone interface,
touch, Sailfish keyboard with word suggestions, hardware graphics. Obsidian
itself is not in this package: it is fetched from Flathub, for the user, the
first time the app is started.
Independent project, not affiliated with Obsidian or Jolla.

%prep
%setup -q

%install
d=%{buildroot}/usr/share/%{name}
install -d $d/egl-pont $d/qml %{buildroot}/usr/bin
install -m 0755 obsidian-sailfish preparer.sh lanceur.sh prerequis.sh pilotes.sh masquer_doublon.sh mettre_a_jour.sh coffre appui $d/
install -m 0644 wl-relais.py maliit_pont.py veilleur.py selecteur.js liens.js starter.css \
    rafraichissement.py cdp.py symboliser.py mise_a_jour.py obsidian-valide $d/
install -m 0644 egl-pont/prepare.py egl-pont/adresses.py egl-pont/adresses.txt $d/egl-pont/
install -m 0755 egl-pont/libEGL.so.1 egl-pont/libxl-pont.so $d/egl-pont/
install -m 0644 qml/obsidian-sailfish.qml qml/premier.py $d/qml/
ln -s ../share/%{name}/obsidian-sailfish %{buildroot}/usr/bin/obsidian-sailfish
# Flatpak installed on request (prerequis.sh): the screen creates a file, a
# path unit starts the root service.
install -D -m 0644 rpm/obsidian-sailfish-prerequis.service %{buildroot}/usr/lib/systemd/system/obsidian-sailfish-prerequis.service
install -D -m 0644 rpm/obsidian-sailfish-prerequis.path %{buildroot}/usr/lib/systemd/system/obsidian-sailfish-prerequis.path
install -D -m 0644 rpm/obsidian-sailfish.tmpfiles %{buildroot}/usr/lib/tmpfiles.d/obsidian-sailfish.conf
# Second launcher made by Flatpak Runner, hidden as soon as it appears
# (masquer_doublon.sh): path unit of the user.
install -D -m 0644 rpm/obsidian-sailfish-doublon.service %{buildroot}/usr/lib/systemd/user/obsidian-sailfish-doublon.service
install -D -m 0644 rpm/obsidian-sailfish-doublon.path %{buildroot}/usr/lib/systemd/user/obsidian-sailfish-doublon.path
install -d %{buildroot}/usr/lib/systemd/user/user-session.target.wants
ln -s ../obsidian-sailfish-doublon.path %{buildroot}/usr/lib/systemd/user/user-session.target.wants/obsidian-sailfish-doublon.path
# Obsidian watches every folder of a vault: the Sailfish default is too low
install -d %{buildroot}/etc/sysctl.d
echo fs.inotify.max_user_watches=524288 > %{buildroot}/etc/sysctl.d/91-obsidian-sailfish.conf

# The app grid entry belongs to the package, so that Sailfish offers to
# uninstall the app from the grid, and package tools (Harpoon) show its name
# and icon. The icon shipped here is used until Obsidian is installed.
install -D -m 0644 rpm/obsidian-sailfish.desktop %{buildroot}/usr/share/applications/obsidian-sailfish.desktop
for t in 86 108 128 172 256; do
    install -D -m 0644 rpm/icones/$t.png %{buildroot}/usr/share/icons/hicolor/${t}x$t/apps/obsidian-sailfish.png
done

# The app grid entry and its icons are handed to the phone's user (uid
# 100000): once Obsidian is there, lanceur.sh replaces the icons shipped here
# by Obsidian's own, shaped on the phone.
%post
sysctl -p /etc/sysctl.d/91-obsidian-sailfish.conf >/dev/null 2>&1 || :
systemd-tmpfiles --create /usr/lib/tmpfiles.d/obsidian-sailfish.conf >/dev/null 2>&1 || :
systemctl daemon-reload >/dev/null 2>&1 || :
systemctl enable --now obsidian-sailfish-prerequis.path >/dev/null 2>&1 || :
u=$(getent passwd 100000 | cut -d: -f1)
if [ -n "$u" ]; then
    chown "$u" /usr/share/applications/obsidian-sailfish.desktop /usr/share/icons/hicolor/*/apps/obsidian-sailfish.png || :
    su "$u" -c "sh /usr/share/%{name}/lanceur.sh /usr/bin/obsidian-sailfish" >/dev/null 2>&1 || :
fi

# Uninstalling also removes Obsidian itself (the Flatpak) and what this
# package put in the user's folder. Obsidian's settings (among them the list
# of vaults) are kept: rm -rf ~/.var/app/md.obsidian.Obsidian erases them.
# The vaults themselves are never touched.
%preun
if [ "$1" = 0 ]; then
    systemctl disable --now obsidian-sailfish-prerequis.path >/dev/null 2>&1 || :
    u=$(getent passwd 100000 | cut -d: -f1)
    [ -z "$u" ] || su "$u" -c "XDG_RUNTIME_DIR=/run/user/100000 systemctl --user stop obsidian-sailfish-doublon.path" >/dev/null 2>&1 || :
    # A running Obsidian is stopped: left alone, it would survive the removal
    # of the Flatpak and keep the launcher's single-instance lock, and the
    # icon of a package installed again would only bring that old window back
    # instead of starting the installation.
    [ -z "$u" ] || su "$u" -c "flatpak kill md.obsidian.Obsidian" >/dev/null 2>&1 || :
fi

%postun
if [ "$1" = 0 ]; then
    systemctl daemon-reload >/dev/null 2>&1 || :
    u=$(getent passwd 100000 | cut -d: -f1)
    h=$(getent passwd 100000 | cut -d: -f6)
    if [ -n "$u" ] && [ -n "$h" ]; then
        su "$u" -c "flatpak mask --user --remove md.obsidian.Obsidian; flatpak uninstall --user -y --noninteractive md.obsidian.Obsidian; flatpak uninstall --user -y --noninteractive --unused" >/dev/null 2>&1 || :
        rm -f "$h/.local/share/applications/obsidian-sailfish.desktop" "$h/.local/share/icons/obsidian-sailfish.png"
        rm -rf "$h/.cache/obsidian-sailfish"
        # the icon tool, only if lanceur.sh downloaded it
        if [ -e "$h/.local/share/obsidian-sailfish/outil-icone" ]; then
            rm -f "$h/.local/bin/flatpak-runner-icon"
            rm -rf "$h/.local/share/obsidian-sailfish"
        fi
        su "$u" -c "update-desktop-database $h/.local/share/applications" >/dev/null 2>&1 || :
    fi
fi

%files
%config /etc/sysctl.d/91-obsidian-sailfish.conf
%license LICENSE LICENSE.flatpak-runner
%doc README.md README.fr.md
/usr/bin/obsidian-sailfish
/usr/share/%{name}
/usr/lib/systemd/system/obsidian-sailfish-prerequis.service
/usr/lib/systemd/system/obsidian-sailfish-prerequis.path
/usr/lib/tmpfiles.d/obsidian-sailfish.conf
/usr/lib/systemd/user/obsidian-sailfish-doublon.service
/usr/lib/systemd/user/obsidian-sailfish-doublon.path
/usr/lib/systemd/user/user-session.target.wants/obsidian-sailfish-doublon.path
/usr/share/applications/obsidian-sailfish.desktop
/usr/share/icons/hicolor/*/apps/obsidian-sailfish.png
