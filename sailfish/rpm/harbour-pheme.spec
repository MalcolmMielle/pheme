%define name harbour-pheme
%define version 0.1.0
%define release 2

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
# Vector map engine + QML bindings (MapLibre Native backend) are BUNDLED in
# this RPM (vendored from the SailfishOS:Chum packages mapboxgl-qml and
# qmaplibregl, see vendor/README.md) instead of required as system packages:
# mapboxgl-qml is not on Jolla's harbour allowlist. The QML module installs
# to /usr/share/harbour-pheme/MapboxMap (libsailfishapp adds
# /usr/share/harbour-pheme to the QML import path) and the engine library to
# /usr/share/harbour-pheme/lib
# (resolved through the binary's DT_RPATH, set by libsailfishapp, which is
# transitive for the dlopened plugin — neither vendored .so has its own
# RPATH/RUNPATH).

# >> macros
# Bundled private libraries must not generate Provides, and the self-provided
# engine soname must not become a Requires (harbour FAQ, "Provides/Requires
# not allowed" entries). All other auto-generated requires (libcurl, libcrypto,
# Qt5*, libz, ...) are on the harbour allowed-libraries list and stay in effect.
%define __provides_exclude_from ^%{_datadir}/.*$
%define __requires_exclude ^libQMapLibre[.]so.*$
# << macros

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

# Vendored MapLibre engine + QML plugin + their licenses (vendor/README.md).
mkdir -p %{buildroot}%{_datadir}/%{name}/MapboxMap \
         %{buildroot}%{_datadir}/%{name}/lib \
         %{buildroot}%{_datadir}/%{name}/licenses
cp -a vendor/i486/MapboxMap/. %{buildroot}%{_datadir}/%{name}/MapboxMap/
cp -a vendor/i486/lib/. %{buildroot}%{_datadir}/%{name}/lib/
cp -a vendor/licenses/. %{buildroot}%{_datadir}/%{name}/licenses/
# Normalize modes regardless of the build umask (rpmlint non-standard-perm).
chmod 755 %{buildroot}%{_datadir}/%{name}/MapboxMap \
         %{buildroot}%{_datadir}/%{name}/lib \
         %{buildroot}%{_datadir}/%{name}/licenses \
         %{buildroot}%{_datadir}/%{name}/MapboxMap/libqmlmapboxglplugin.so \
         %{buildroot}%{_datadir}/%{name}/lib/libQMapLibre.so.3.0.0
chmod 644 %{buildroot}%{_datadir}/%{name}/MapboxMap/qmldir \
         %{buildroot}%{_datadir}/%{name}/MapboxMap/MapboxMapGestureArea.qml \
         %{buildroot}%{_datadir}/%{name}/licenses/*

%files
%defattr(-,root,root,-)
%{_bindir}/%{name}
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/*/apps/%{name}.png
%{_datadir}/%{name}/qml/
%{_datadir}/%{name}/MapboxMap/
%{_datadir}/%{name}/lib/
%{_datadir}/%{name}/licenses/

%changelog
* Sun Dec 27 2026 Pheme developers <noreply@mielle.dev> - 0.1.0-2
- Bundle the MapLibre engine + MapboxMap QML plugin inside the RPM
  (vendored from Chum mapboxgl-qml/qmaplibregl, see vendor/README.md)
  instead of Requires: mapboxgl-qml, so the RPM passes harbour validation.
- Import QtPositioning 5.2 in MapPage.qml and the vendored gesture area
  (5.3 is not in the harbour allowed_qmlimports.conf).
* Thu Dec 10 2026 Pheme developers <noreply@mielle.dev> - 0.1.0-1
- Initial Sailfish OS packaging of the Pheme client
