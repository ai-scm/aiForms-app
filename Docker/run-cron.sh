#! /bin/bash

export DA_ROOT="${DA_ROOT:-/usr/share/docassemble}"
export DA_DEFAULT_LOCAL="local3.14"

export DA_ACTIVATE="${DA_PYTHON:-${DA_ROOT}/${DA_DEFAULT_LOCAL}}/bin/activate"

source "${DA_ACTIVATE}"

export HOME=/var/www
export CRONTYPE=${1:-cron_daily}

export DA_CONFIG_FILE="${DA_CONFIG:-${DA_ROOT}/config/config.yml}"
source /dev/stdin < <(su -c "source \"$DA_ACTIVATE\" && python -m docassemble.base.read_config \"$DA_CONFIG_FILE\"" www-data)

set -- $LOCALE
export LANG=$1

export IN_CRON=true

# AIForms: con Redis compartido, el trabajo corre en una sola réplica por periodo.
# El candado se toma antes de cargar la aplicación; quien pierde (o sin Redis) sale.
su -c "source \"$DA_ACTIVATE\" && python -m docassemble.webapp.cronlock \"$DA_CONFIG_FILE\" $CRONTYPE" www-data || exit 0

exec nice -n 19 su -c "source \"$DA_ACTIVATE\" && flask --app docassemble.webapp.server cron run $CRONTYPE" www-data
