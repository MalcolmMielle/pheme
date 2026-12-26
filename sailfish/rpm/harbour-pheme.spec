%define name harbour-pheme
%define version 0.1.0
%define release 1

Name: %{name}
Summary: Pheme client for Sailfish OS
Version: %{version}
Release: %{release}
Group: Applications/Internet
License: AGPL-3.0-only
URL: https://forge.mielle.dev/MielleLabs/pheme
Source0: %{name}-%{version}.tar.gz
Requires: sailfishsilica-qt5
Requires: qt5-qtpositioning
# Vector map engine + QML bindings (MapLibre Native backend), from the
# SailfishOS:Chum community repository. NOTE: this dependency is not on
# Jolla's harbour allowlist, so the RPM cannot pass harbour validation
# as-is; bundling the engine inside this RPM would be the harbour-compatible
# alternative (see harbour FAQ "Can I link against shared libraries which
# I ship with the app together in the same RPM?").
Requires: mapboxgl-qml

%description
Native Sailfish OS client for Pheme, the decentralised ActivityPub
review platform. Browse federated location reviews, read details and
publish your own reviews with a star rating and GPS position.

%prep
%setup -q

%build
qmake harbour-pheme.pro
make %{?_smp_mflags}

%install
rm -rf %{buildroot}
%qmake_install

%files
%defattr(-,root,root,-)
%{_bindir}/%{name}
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/*/apps/%{name}.png
%{_datadir}/%{name}/qml/

%changelog
* Thu Dec 10 2026 Pheme developers <noreply@mielle.dev> - 0.1.0-1
- Initial Sailfish OS packaging of the Pheme client
