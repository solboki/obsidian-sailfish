# Built by .github/workflows/build-rpm.yml, which cross-compiles the two
# libraries of the graphics bridge first: this spec only installs files.
%global debug_package %{nil}
%global _build_id_links none
%global __os_install_post %{nil}
AutoReqProv: no

Name:       obsidian-sailfish
Summary:    Obsidian (official Flathub build) adapted to Sailfish OS
Version:    0.2.0
Release:    1
License:    MPL-2.0
URL:        https://github.com/solboki/obsidian-sailfish
Source0:    %{name}-%{version}.tar.gz
Requires:   flatpak
Requires:   flatpak-runner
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

%prep
%setup -q

%install
d=%{buildroot}/usr/share/%{name}
install -d $d/egl-pont $d/qml %{buildroot}/usr/bin
install -m 0755 obsidian-sailfish preparer.sh lanceur.sh coffre appui $d/
install -m 0644 wl-relais.py maliit_pont.py veilleur.py selecteur.js starter.css \
    rafraichissement.py cdp.py symboliser.py $d/
install -m 0644 egl-pont/prepare.py egl-pont/adresses.py egl-pont/adresses.txt $d/egl-pont/
install -m 0755 egl-pont/libEGL.so.1 egl-pont/libxl-pont.so $d/egl-pont/
install -m 0644 qml/obsidian-sailfish.qml qml/premier.py $d/qml/
ln -s ../share/%{name}/obsidian-sailfish %{buildroot}/usr/bin/obsidian-sailfish
# Obsidian watches every folder of a vault: the Sailfish default is too low
install -d %{buildroot}/etc/sysctl.d
echo fs.inotify.max_user_watches=524288 > %{buildroot}/etc/sysctl.d/91-obsidian-sailfish.conf

# The launcher is a file of the phone's user (uid 100000), not of the package:
# its icon is made on the phone from Obsidian's own, once Obsidian is there,
# and only a file of the user can point to it.
%post
sysctl -p /etc/sysctl.d/91-obsidian-sailfish.conf >/dev/null 2>&1 || :
u=$(getent passwd 100000 | cut -d: -f1)
[ -z "$u" ] || su "$u" -c "sh /usr/share/%{name}/lanceur.sh /usr/bin/obsidian-sailfish" >/dev/null 2>&1 || :

%postun
if [ "$1" = 0 ]; then
    h=$(getent passwd 100000 | cut -d: -f6)
    [ -z "$h" ] || rm -f "$h/.local/share/applications/obsidian-sailfish.desktop" "$h/.local/share/icons/obsidian-sailfish.png"
fi

%files
%config /etc/sysctl.d/91-obsidian-sailfish.conf
%license LICENSE
%doc README.md README.fr.md
/usr/bin/obsidian-sailfish
/usr/share/%{name}
