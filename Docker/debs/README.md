# Paquetes propios

Ubuntu solo publica estas correcciones con Ubuntu Pro. `build.sh` reconstruye el paquete de Ubuntu
(mismo `debian/`, mismo nombre) con la versión corregida del proyecto original, indicada en `sources.txt`.

- No se actualizan solos: ante un CVE nuevo, cambiar versión, URL y sha256 en `sources.txt` y reconstruir.
- SRT, Tesseract e ImageMagick no publican archivos firmados: el sha256 es el del tarball de la etiqueta al fijarlo.
- El build falla si desaparece un símbolo que algún programa de la imagen usa.
- `PARCHE RETIRADO` en el log: revisar que la versión nueva ya lo incluya o que no aplique a amd64.
  Hoy (además de los de documentación HTML de ImageMagick): `668.patch` de mbedtls (compilación en arquitecturas distintas de x86/ARM) y
  `FTBFS_with_CMake_4.patch` de srt (compila sin él).

## Por paquete
- `patches/<fuente>/*.patch`: parches de Ubuntu que cambian comportamiento, portados a la versión nueva.
  En ImageMagick: política de seguridad de Debian, sin aviso al usar `convert` y enlazado de módulos.
- `patches/<fuente>/prepare.sh`: ajustes del empaquetado. En ImageMagick: sin iconos, en paralelo y
  sin que la documentación bloquee el build.
- FFmpeg se verificó con la firma oficial al fijar el sha256 (clave `FCF986EA15E6E293A5644F10B4322F04D67658D8`).
- Al subir ImageMagick, comparar `identify -list policy` y `-list format` contra la imagen anterior.

## Desde Debian
`build-debian.sh` reconstruye en Ubuntu los paquetes fuente de `sources-debian.txt`, que ya traen la
corrección. Las firmas de los `.dsc` se comprobaron con `debian-keyring` al fijar su sha256.
- OpenEXR cambia de librería (3.1 a 3.4): ImageMagick se compila contra la nueva y la vieja se quita.
- pip: se pide `flit` en vez de `python3-flit`. hsqldb: se construye con documentación.
- aiohttp se queda en 3.14.3: la 3.14.5 pide un `yarl` más nuevo que el de Ubuntu. El `Dockerfile` importa `aiohttp.web` para detectarlo.
