#!/bin/sh
# Construye dist/nexo-<versión>-1.fc<N>.<arquitectura>.rpm para Fedora.
#
# Igual que el .deb, trae el RDP nativo (aardwolf) en /usr/share/nexo/vendor compilado para el
# python3 de la distro, así que el paquete queda atado a esa versión de Fedora (python(abi)).
# Se construye dentro de un contenedor de esa Fedora: no hace falta tener rpmbuild aquí.
#
#   packaging/build-rpm.sh            # fedora:latest
#   FEDORA=44 packaging/build-rpm.sh  # otra versión
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FEDORA="${FEDORA:-latest}"
mkdir -p "$ROOT/dist"
VER="${VER:-$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/nexo/__init__.py")}"

if [ "${NEXO_IN_CONTAINER:-}" != 1 ]; then
    exec docker run --rm -e NEXO_IN_CONTAINER=1 -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
        -v "$ROOT:/src:ro" -v "$ROOT/dist:/out" "fedora:$FEDORA" sh /src/packaging/build-rpm.sh
fi

# --- dentro del contenedor ------------------------------------------------------------
# gcc y python3-devel: con un Python recién salido (3.15 en fc45) algunas dependencias no traen wheel
dnf -q -y install rpm-build python3 python3-pip python3-rpm-macros python3-devel gcc >/dev/null
PYV="$(python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
B="$(mktemp -d)"
S="$B/stage"
mkdir -p "$S/usr/bin" "$S/usr/share/nexo" "$S/usr/share/applications" \
         "$S/usr/share/icons/hicolor/scalable/apps" "$S/usr/share/licenses/nexo"
cp -r /src/nexo "$S/usr/share/nexo/"
echo rpm > "$S/usr/share/nexo/PACKAGE"       # updates.install_kind() → instrucciones con dnf
python3 -m pip install --quiet --no-cache-dir --no-compile --root-user-action=ignore \
    --target "$S/usr/share/nexo/vendor" aardwolf==0.2.17
rm -rf "$S/usr/share/nexo/vendor/bin"
# cffi y cryptography vienen del sistema (paramiko): dos copias mezcladas rompen la importación
rm -rf "$S/usr/share/nexo/vendor"/cffi* "$S/usr/share/nexo/vendor"/_cffi_backend* "$S/usr/share/nexo/vendor"/cryptography*
find "$S/usr/share/nexo" -name __pycache__ -prune -exec rm -rf {} +

cat > "$S/usr/bin/nexo" <<'EOS'
#!/usr/bin/python3 -I
import sys
sys.path.insert(0, "/usr/share/nexo")
from nexo.app import main
sys.exit(main())
EOS
chmod 755 "$S/usr/bin/nexo"
install -m 644 /src/nexo/nexo.svg "$S/usr/share/icons/hicolor/scalable/apps/com.seguricloud.Nexo.svg"
install -m 644 /src/LICENSE "$S/usr/share/licenses/nexo/LICENSE"
cat > "$S/usr/share/applications/com.seguricloud.Nexo.desktop" <<'EOS'
[Desktop Entry]
Type=Application
Name=Nexo
GenericName=SSH, SFTP y RDP
Comment=SSH, SFTP, túneles y RDP con bóveda cifrada
Exec=nexo
Icon=com.seguricloud.Nexo
Terminal=false
Categories=Network;RemoteAccess;
Keywords=ssh;sftp;rdp;terminal;tunnel;termius;enlace;
StartupWMClass=nexo
StartupNotify=true
EOS

mkdir -p "$B/rpm/SPECS"
cat > "$B/rpm/SPECS/nexo.spec" <<EOS
%global debug_package %{nil}
%global __brp_python_bytecompile %{nil}
%global __brp_mangle_shebangs %{nil}
# lo de vendor/ (aardwolf y sus dependencias) va dentro del paquete: no genera Requires/Provides
%global __requires_exclude_from ^/usr/share/nexo/vendor/.*\$
%global __provides_exclude_from ^/usr/share/nexo/vendor/.*\$

Name:           nexo
Version:        $VER
Release:        1%{?dist}
Summary:        Cliente SSH, SFTP, túneles y RDP con bóveda cifrada
License:        MIT
URL:            https://github.com/D4rksit3/nexo

Requires:       python(abi) = $PYV
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk3
Requires:       vte291
Requires:       python3-paramiko >= 2.9
Requires:       python3-cryptography
Requires:       openssh-clients
Requires:       (rsms-inter-vf-fonts or rsms-inter-fonts)
Requires:       jetbrains-mono-fonts
Recommends:     sshpass
Recommends:     gtksourceview4
Recommends:     freerdp
Recommends:     python3-psycopg2
Recommends:     python3-pymysql
Recommends:     python3-pymssql
Recommends:     python3-pymongo
Recommends:     python3-redis

%description
Nexo guarda hosts, contraseñas y llaves en una bóveda local cifrada
(AES-256-GCM + scrypt) y abre terminales SSH en pestañas y paneles
divididos, un explorador SFTP, túneles de puertos, escritorio remoto RDP
y un cliente de bases de datos.

%install
cp -a $S/. %{buildroot}/

%files
%license /usr/share/licenses/nexo/LICENSE
/usr/bin/nexo
/usr/share/nexo
/usr/share/applications/com.seguricloud.Nexo.desktop
/usr/share/icons/hicolor/scalable/apps/com.seguricloud.Nexo.svg
EOS

rpmbuild -bb --quiet --define "_topdir $B/rpm" "$B/rpm/SPECS/nexo.spec" >/dev/null
OUT="$(find "$B/rpm/RPMS" -name '*.rpm' | head -1)"
cp "$OUT" /out/
chown "$HOST_UID:$HOST_GID" "/out/$(basename "$OUT")"
echo "dist/$(basename "$OUT")"
