# syntax=docker/dockerfile:1
# AIForms: paquetes de Ubuntu reconstruidos con la versión corregida (ver Docker/debs).
FROM ubuntu:24.04 AS tar_compat
RUN apt-get -q update && DEBIAN_FRONTEND=noninteractive apt-get -q -y --only-upgrade install tar

FROM jhpyle/docassemble-os:1.0.36 AS debs
USER root
# GNU tar de Noble conserva la compatibilidad cuando openat2 devuelve ENOSYS.
COPY --from=tar_compat /usr/bin/tar /usr/local/bin/tar
ENV PATH="/usr/local/bin:${PATH}"
RUN set -eu; \
    test "$(command -v tar)" = /usr/local/bin/tar; \
    ! ldd /usr/local/bin/tar | grep -q 'not found'; \
    mkdir -p /tmp/tar-smoke/pkg/DEBIAN /tmp/tar-smoke/pkg/usr/share/tar-smoke /tmp/tar-smoke/extract; \
    printf 'ok\n' > /tmp/tar-smoke/pkg/usr/share/tar-smoke/nested; \
    tar -cf /tmp/tar-smoke/test.tar -C /tmp/tar-smoke/pkg .; \
    tar -xf /tmp/tar-smoke/test.tar -C /tmp/tar-smoke/extract; \
    test -f /tmp/tar-smoke/extract/usr/share/tar-smoke/nested; \
    printf 'Package: tar-smoke\nVersion: 1.0\nArchitecture: all\nMaintainer: AIForms <noreply@houndoc.invalid>\nDescription: tar build smoke test\n' > /tmp/tar-smoke/pkg/DEBIAN/control; \
    dpkg-deb --root-owner-group --build /tmp/tar-smoke/pkg /tmp/tar-smoke/test.deb; \
    dpkg-deb --contents /tmp/tar-smoke/test.deb | grep -q 'usr/share/tar-smoke/nested'; \
    rm -rf /tmp/tar-smoke
# ImageMagick va en su propia capa: tarda más que todo lo demás junto.
COPY Docker/debs/build.sh Docker/debs/sources.txt /debs/
RUN /debs/build.sh mbedtls srt libass game-music-emu libyaml tesseract ffmpeg
# OpenEXR antes que ImageMagick, que se compila contra él.
COPY Docker/debs/build-debian.sh Docker/debs/sources-debian.txt /debs/
RUN /debs/build-debian.sh openexr && apt-get -q -y install /out/libopenexr*.deb
COPY Docker/debs/patches /debs/patches
RUN /debs/build.sh imagemagick
RUN /debs/build-debian.sh redis python-aiohttp python-pip hsqldb1.8.0

FROM jhpyle/docassemble-os:1.0.36 AS app
USER root
# AIForms: parches de seguridad de la base, antes de configurar los servicios.
RUN apt-get -q -y update \
 && DEBIAN_FRONTEND=noninteractive apt-get -q -y -o Dpkg::Options::=--force-confold upgrade
# AIForms: reemplazan a los de Ubuntu. Solo OpenEXR cambia de nombre (3-1 por 3-4).
COPY --from=debs /out /tmp/debs
RUN DEBIAN_FRONTEND=noninteractive apt-get -q -y --no-remove -o Dpkg::Options::=--force-confold install /tmp/debs/*.deb \
 && apt-get -q -y remove libopenexr-3-1-30 && rm -rf /tmp/debs \
 # apt no detecta incompatibilidades entre librerías de Python: se importa lo reconstruido.
 && /usr/bin/python3 -I -c "from aiohttp import web"
# AIForms: Inspector toma la versión de Chrome del puppeteer de mermaid-cli, y ningún 25.x declara
# uno parchado. mermaid-cli pide puppeteer ^25: al subirlo, probar los diagramas.
# Al quitar la copia anidada, Node resuelve la global.
RUN PUPPETEER_SKIP_DOWNLOAD=true npm install -g puppeteer@26.3.0 \
 && rm -rf /usr/lib/node_modules/@mermaid-js/mermaid-cli/node_modules/puppeteer \
           /usr/lib/node_modules/@mermaid-js/mermaid-cli/node_modules/puppeteer-core \
           /root/.cache/puppeteer /var/www/.cache/puppeteer
# AIForms: pebble (Go) viene en la imagen de Ubuntu y no se usa; los servicios los lleva supervisord.
RUN rm -f /usr/bin/pebble
RUN --mount=type=bind,source=.,target=/tmp/docassemble \
DEBIAN_FRONTEND=noninteractive TERM=xterm LC_CTYPE=C.UTF-8 LANG=C.UTF-8 \
bash -c \
"cp /tmp/docassemble/docassemble_webapp/docassemble.wsgi /usr/share/docassemble/webapp/ \
&& cp /tmp/docassemble/Docker/*.sh /usr/share/docassemble/webapp/ \
&& cp /tmp/docassemble/Docker/VERSION /usr/share/docassemble/webapp/ \
&& cp /tmp/docassemble/Docker/config/* /usr/share/docassemble/config/ \
&& cp /tmp/docassemble/Docker/cgi-bin/index.sh /usr/lib/cgi-bin/ \
&& cp /tmp/docassemble/Docker/syslog-ng.conf /usr/share/docassemble/webapp/syslog-ng.conf \
&& cp /tmp/docassemble/Docker/syslog-ng-docker.conf /usr/share/docassemble/webapp/syslog-ng-docker.conf \
&& cp /tmp/docassemble/Docker/smart-multi-line.fsm /usr/share/syslog-ng/smart-multi-line.fsm \
&& cp /tmp/docassemble/Docker/docassemble-syslog-ng.conf /usr/share/docassemble/webapp/docassemble-syslog-ng.conf \
&& cp /tmp/docassemble/Docker/apache.logrotate /etc/logrotate.d/apache2 \
&& cp /tmp/docassemble/Docker/nginx.logrotate /etc/logrotate.d/nginx \
&& cp /tmp/docassemble/Docker/docassemble.logrotate /etc/logrotate.d/docassemble \
&& cp /tmp/docassemble/Docker/cron/docassemble-cron-monthly.sh /etc/cron.monthly/docassemble \
&& cp /tmp/docassemble/Docker/cron/docassemble-cron-weekly.sh /etc/cron.weekly/docassemble \
&& cp /tmp/docassemble/Docker/cron/docassemble-cron-daily.sh /etc/cron.daily/docassemble \
&& cp /tmp/docassemble/Docker/cron/docassemble-cron-hourly.sh /etc/cron.hourly/docassemble \
&& cp /tmp/docassemble/Docker/cron/syslogng-cron-daily.sh /etc/cron.daily/logrotatepost \
&& cp /tmp/docassemble/Docker/cron/donothing /usr/share/docassemble/cron/donothing \
&& cp /tmp/docassemble/Docker/docassemble.conf /etc/apache2/conf-available/ \
&& cp /tmp/docassemble/Docker/docassemble-behindlb.conf /etc/apache2/conf-available/ \
&& cp /tmp/docassemble/Docker/docassemble-supervisor.conf /etc/supervisor/conf.d/docassemble.conf \
&& cp /tmp/docassemble/Docker/ssl/* /usr/share/docassemble/certs/ \
&& cp -r /tmp/docassemble/Docker/ssl /usr/share/docassemble/config/defaultcerts \
&& chmod og-rwx /usr/share/docassemble/certs/* \
&& chmod og-rwx /usr/share/docassemble/config/defaultcerts/* \
&& cp /tmp/docassemble/Docker/rabbitmq.config /etc/rabbitmq/ \
&& cp /tmp/docassemble/Docker/config/exim4-router /etc/exim4/conf.d/router/101_docassemble \
&& cp /tmp/docassemble/Docker/config/exim4-filter /etc/exim4/docassemble-filter \
&& cp /tmp/docassemble/Docker/config/exim4-main /etc/exim4/conf.d/main/01_docassemble \
&& cp /tmp/docassemble/Docker/config/exim4-acl /etc/exim4/conf.d/acl/29_docassemble \
&& cp /tmp/docassemble/Docker/config/exim4-update /etc/exim4/update-exim4.conf.conf \
&& cp /tmp/docassemble/Docker/config/nascent.conf /usr/share/docassemble/config/nascent.conf \
&& cp /tmp/docassemble/Docker/nascent.html /var/www/nascent/index.html \
&& update-exim4.conf \
&& chown -R www-data:www-data \
   /usr/share/docassemble/log \
   /usr/share/docassemble/files \
&& chmod ogu+r /usr/share/docassemble/config/config.yml.dist \
&& source /usr/share/docassemble/local3.14/bin/activate \
&& cp -r /tmp/docassemble/docassemble_base /tmp/build_base \
&& cp -r /tmp/docassemble/docassemble_demo /tmp/build_demo \
&& cp -r /tmp/docassemble/docassemble_webapp /tmp/build_webapp \
&& pip install --no-cache-dir \
   /tmp/build_base \
   /tmp/build_demo \
   /tmp/build_webapp \
&& rm -rf /tmp/build_base /tmp/build_demo /tmp/build_webapp \
&& pip cache purge \
&& mv /etc/crontab /usr/share/docassemble/cron/crontab \
&& ln -s /usr/share/docassemble/cron/crontab /etc/crontab \
&& mv /etc/cron.daily/apache2 /usr/share/docassemble/cron/apache2 \
&& ln -s /usr/share/docassemble/cron/apache2 /etc/cron.daily/apache2 \
&& mv /etc/cron.daily/exim4-base /usr/share/docassemble/cron/exim4-base \
&& ln -s /usr/share/docassemble/cron/exim4-base /etc/cron.daily/exim4-base \
&& mv /etc/syslog-ng/syslog-ng.conf /usr/share/docassemble/syslogng/syslog-ng.conf \
&& ln -s /usr/share/docassemble/syslogng/syslog-ng.conf /etc/syslog-ng/syslog-ng.conf"

# AIForms: nltk >= 3.10 rechaza datos que otra cuenta pueda escribir; la base trae wordnet con 775.
RUN chmod -R go-w /var/www/nltk_data

EXPOSE 80 443 9001 514 25 465 8080 8081 8082 5432 6379 4369 5671 5672 25672
ENV \
CONTAINERROLE="all" \
LOCALE="en_US.UTF-8 UTF-8" \
TIMEZONE="America/New_York" \
SUPERVISORLOGLEVEL="info" \
EC2="" \
S3ENABLE="" \
S3BUCKET="" \
S3ACCESSKEY="" \
S3SECRETACCESSKEY="" \
S3REGION="" \
DAHOSTNAME="" \
USEHTTPS="" \
USELETSENCRYPT="" \
LETSENCRYPTEMAIL="" \
BEHINDHTTPSLOADBALANCER="" \
DBHOST="" \
LOGSERVER="" \
REDIS="" \
RABBITMQ="" \
DASUPERVISORUSERNAME="" \
DASUPERVISORPASSWORD=""

CMD ["/bin/bash", "/usr/share/docassemble/webapp/aiforms-start.sh"]
COPY config.template.yml /tmp/config.template.yml
COPY build_config.py /tmp/build_config.py
