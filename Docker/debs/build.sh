#!/bin/bash
# Reconstruye paquetes de Ubuntu con la versión corregida del proyecto original (mismo debian/, mismo nombre).
# Deja en /out solo los paquetes que la imagen ya tiene instalados. Uso: build.sh [paquete...]
set -euo pipefail
here=$(dirname "$(readlink -f "$0")")
export DEBIAN_FRONTEND=noninteractive DEB_BUILD_OPTIONS="nocheck parallel=$(nproc)" DEB_BUILD_PROFILES="nocheck"
# La compatibilidad se revisa abajo, solo en las librerías que la imagen instala.
export DPKG_GENSYMBOLS_CHECK_LEVEL=0
# símbolos exportados por las librerías .so de una lista de archivos
symbols() { grep -E '\.so(\.[0-9]+)*$' | while read -r f; do [ -L "$f" ] || [ ! -f "$f" ] || nm -D --defined-only "$f" | awk '{print $3}'; done | sort -u; }
sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/ubuntu.sources
apt-get update -q >/dev/null
apt-get install -y -q --no-install-recommends build-essential devscripts quilt asciidoctor libarchive-tools >/dev/null
mkdir -p /out
# qué importa cada programa y librería de la imagen ("archivo símbolo"): si algo de eso desaparece, se aborta
find /usr/bin /usr/sbin /usr/lib /usr/local/lib /usr/share/docassemble -type f \( -perm -u+x -o -name '*.so*' \) -print0 \
    | xargs -0 nm -A -D --undefined-only 2>/dev/null | awk '$(NF-1)=="U"{f=$0; sub(/:.*/,"",f); s=$NF; sub(/@.*/,"",s); print f, s}' > /tmp/imports || true  # nm falla en los que no son ELF
grep -v '^#' "$here/sources.txt" | while read -r src ver url sha; do
    [ $# -eq 0 ] || [[ " $* " == *" $src "* ]] || continue
    echo "=== $src $ver"
    installed=$(dpkg-query -W -f '${source:Package} ${Package}\n' | awk -v s="$src" '$1==s{print $2}')
    rm -rf "/build/$src" && mkdir -p "/build/$src" && cd "/build/$src"
    apt-get source -q --download-only "$src" >/dev/null
    # -B (solo arquitectura) salvo que haya instalado un paquete _all de esta fuente
    flag=-B arch=--arch-only; if dpkg-query -W -f '${Architecture}\n' $installed | grep -qx all; then flag=-b arch=; fi
    echo "modo $flag"
    apt-get build-dep $arch -y -q "$src" </dev/null >/dev/null
    curl -fsSL -o upstream.tar "$url"
    echo "$sha  upstream.tar" | sha256sum -c -
    # GNU tar puede fallar con ENOSYS/openat2 en el entorno de CodeBuild.
    mkdir new && bsdtar -xf upstream.tar -C new --strip-components=1
    bsdtar -xf ./*.debian.tar.* -C new
    cd new
    # Los parches de Ubuntu que ya trae la versión nueva no aplican: se retiran y quedan en el log.
    if [ -f debian/patches/series ]; then
        for p in $(grep -vE '^\s*(#|$)' debian/patches/series | awk '{print $1}'); do
            if patch -p1 --dry-run -f -s < "debian/patches/$p" >/dev/null; then patch -p1 -f -s < "debian/patches/$p"
            else echo "PARCHE RETIRADO $src: $p"; fi
        done
        : > debian/patches/series
    fi
    # parches propios: los de Ubuntu que cambian comportamiento, portados a la versión nueva
    for p in "$here/patches/$src"/*.patch; do [ -e "$p" ] && patch -p1 -f < "$p"; done || true
    for p in "$here/patches/$src"/*.patch; do [ ! -e "$p" ] || patch -p1 -R -f -s --dry-run < "$p" >/dev/null; done
    # ajustes propios del empaquetado, si la fuente los necesita
    [ ! -f "$here/patches/$src/prepare.sh" ] || . "$here/patches/$src/prepare.sh"
    epoch=$(dpkg-parsechangelog -S Version | grep -o '^[0-9]*:' || true)
    printf '%s (%s%s-0houndoc1) resolute; urgency=high\n\n  * Version %s del proyecto original para corregir vulnerabilidades.\n\n -- AIForms <noreply@houndoc.invalid>  %s\n\n%s\n' \
        "$src" "$epoch" "${ver//-/.}" "$ver" "$(date -R)" "$(cat debian/changelog)" > debian/changelog
    dpkg-buildpackage $flag -uc -us </dev/null > "../build.log" 2>&1 || { tail -40 ../build.log; exit 1; }
    for pkg in $installed; do
        deb=$(echo ../"${pkg}"_*.deb)
        rm -rf ../root && dpkg-deb -x "$deb" ../root
        gone=$(comm -23 <(dpkg -L "$pkg" | symbols) <(find ../root -type f | symbols))
        if [ -n "$gone" ]; then echo "simbolos retirados en $pkg: $(echo "$gone" | wc -l)"; fi
        # los archivos de los paquetes que se reemplazan a la vez no cuentan
        used=$(awk 'NR==FNR{own[$0]=1; next} !($1 in own){print $2}' <(dpkg -L $installed) /tmp/imports | sort -u)
        broken=$(comm -12 <(echo "$gone" | sed 's/@.*//' | sort -u) <(echo "$used"))
        if [ -n "$broken" ]; then echo "SIMBOLOS EN USO PERDIDOS en $pkg: $(echo "$broken" | c++filt)"; exit 1; fi
        cp "$deb" /out/
    done
    cd /build && rm -rf "/build/$src"  # los árboles compilados pesan varios GB
done
ls /out
