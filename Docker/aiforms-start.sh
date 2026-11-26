#!/bin/bash
# Arranque de AIForms: genera config.yml con los secretos de AWS Secrets Manager y
# luego inicia supervisord. Si falta algún secreto, build_config.py termina con error,
# `set -e` detiene el script y el contenedor no arranca (falla cerrado).
set -e

DA_CONFIG_FILE="${DA_CONFIG:-/usr/share/docassemble/config/config.yml}"

# /tmp/.env solo contiene configuración no sensible y los ARN de los secretos.
# Sin ese archivo (ej. ejecución local) se arranca igual que la imagen original.
if [ -f /tmp/.env ]; then
    echo "aiforms-start: generating ${DA_CONFIG_FILE} from /tmp/.env and Secrets Manager" >&2
    CONFIG_OUTPUT="${DA_CONFIG_FILE}" CONFIG_OWNER=www-data python3 /tmp/build_config.py

    # initialize.sh restauraría un config.yml viejo desde el respaldo (volumen EFS) y
    # pisaría el recién generado. Ese respaldo ya no se recrea (ver cron diario).
    rm -f /usr/share/docassemble/backup/config.yml
fi

exec /usr/bin/supervisord -n -c /etc/supervisor/supervisord.conf
