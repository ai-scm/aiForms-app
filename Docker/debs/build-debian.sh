#!/bin/bash
# Reconstruye en Ubuntu paquetes fuente de Debian que ya traen la corrección. Uso: build-debian.sh paquete...
set -euo pipefail
here=$(dirname "$(readlink -f "$0")")
export DEBIAN_FRONTEND=noninteractive DEB_BUILD_OPTIONS="nocheck nodoc parallel=$(nproc)" DEB_BUILD_PROFILES="nocheck nodoc"
apt-get update -q >/dev/null
apt-get install -y -q --no-install-recommends build-essential devscripts libarchive-tools >/dev/null
mkdir -p /out
# dpkg-source invoca "tar" al extraer; limitar el reemplazo a ese comando.
mkdir -p /tmp/bsdtar-bin
ln -sf /usr/bin/bsdtar /tmp/bsdtar-bin/tar
for src in "$@"; do
    read -r _ url sha bins < <(grep "^$src " "$here/sources-debian.txt")
    echo "=== $src ${url##*/}"
    installed=${bins:-$(dpkg-query -W -f '${source:Package} ${Package}\n' | awk -v s="$src" '$1==s{print $2}')}
    rm -rf "/build/$src" && mkdir -p "/build/$src" && cd "/build/$src"
    curl -fsSL -O "$url"
    echo "$sha  ${url##*/}" | sha256sum -c -
    dget -q -u -d "$url"    # el .dsc lista las sumas de sus archivos, y dpkg-source las comprueba
    PATH="/tmp/bsdtar-bin:$PATH" dpkg-source -x ./*.dsc new >/dev/null
    cd new
    # en resolute el backend de flit viene en el paquete "flit", no en "python3-flit"
    [ "$src" != python-pip ] || sed -i 's/\bpython3-flit\b/flit/' debian/control
    apt-get build-dep -y -q ./ </dev/null >/dev/null
    { printf '%s (%s+houndoc1) resolute; urgency=high\n\n  * Reconstruido desde Debian para corregir vulnerabilidades.\n\n -- AIForms <noreply@houndoc.invalid>  %s\n\n' \
        "$src" "$(dpkg-parsechangelog -S Version)" "$(date -R)"; cat debian/changelog; } > ../changelog && cp ../changelog debian/changelog
    # la receta de hsqldb falla sin documentación
    opts=$DEB_BUILD_OPTIONS prof=$DEB_BUILD_PROFILES
    [ "$src" != hsqldb1.8.0 ] || { opts=nocheck prof=nocheck; }
    DEB_BUILD_OPTIONS=$opts DEB_BUILD_PROFILES=$prof dpkg-buildpackage -b -uc -us </dev/null > ../build.log 2>&1 || { grep -B5 -E "error:|Error [0-9]" ../build.log | tail -40; exit 1; }
    for pkg in $installed; do cp ../"${pkg}"_*.deb /out/; done
    cd /build && rm -rf "/build/$src"
done
ls /out
