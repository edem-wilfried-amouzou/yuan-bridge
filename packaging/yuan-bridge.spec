Name:           yuan-bridge
Version:        1.1.0
Release:        1
Summary:        Passerelle de synchronisation locale entre un dossier Linux et SiYuan
License:        MIT
URL:            https://github.com/edem-wilfried-amouzou/yuan-bridge
BuildArch:      noarch
AutoReqProv:    no
Requires:       python3 >= 3.8
Requires:       python3-watchdog
Requires:       zenity

%global __os_install_post %{nil}
%global debug_package %{nil}

%description
Lie n'importe quel dossier local à un carnet SiYuan, importe son arborescence
(PDF inclus) et synchronise en temps réel les ajouts, modifications et
suppressions grâce à inotify.

%prep

%build

%install
cp -a %{pkgroot}/. %{buildroot}/

%files
/usr/bin/yuan-bridge
/usr/lib/yuan-bridge
/usr/lib/systemd/user/yuan-bridge.service
/usr/share/applications/yuan-bridge.desktop
/usr/share/doc/yuan-bridge
