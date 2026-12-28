# Paquetes propios

Ubuntu solo publica estas correcciones con Ubuntu Pro. `build.sh` reconstruye el paquete de Ubuntu
(mismo `debian/`, mismo nombre) con la versión corregida del proyecto original, indicada en `sources.txt`.

- No se actualizan solos: ante un CVE nuevo, cambiar versión, URL y sha256 en `sources.txt` y reconstruir.
- SRT y Tesseract no publican archivos firmados: el sha256 es el del tarball de la etiqueta al fijarlo.
- El build falla si desaparece un símbolo que algún programa de la imagen usa.
- `PARCHE RETIRADO` en el log: revisar que la versión nueva ya lo incluya o que no aplique a amd64.
  Hoy: `668.patch` de mbedtls (compilación en arquitecturas distintas de x86/ARM) y
  `FTBFS_with_CMake_4.patch` de srt (compila sin él).
