"""Candado en Redis para que un trabajo programado corra en una sola réplica.

Con varias réplicas que comparten el Redis (REDIS_URL), cada contenedor ejecuta su
propio cron a la misma hora. Antes de empezar, cada uno intenta tomar el candado
``da:cronlock:<nombre>`` con ``SET NX EX``; solo uno lo consigue y los demás omiten el
trabajo. El candado no se libera: expira solo al terminar su TTL.

Si Redis no es compartido (cada contenedor usa el suyo, el caso por defecto) todos
obtienen su propio candado y el comportamiento no cambia.

Uso como programa (códigos de salida: 0 obtenido, 1 ya tomado, 2 error de Redis):

    python -m docassemble.webapp.cronlock <config.yml> <nombre> [ttl_segundos]
    python -m docassemble.webapp.cronlock <config.yml> --external   # 0 si Redis es externo
"""
import socket
import sys
import time

if __name__ == "__main__":
    import docassemble.base.config
    docassemble.base.config.load(arguments=sys.argv)

PREFIX = 'da:cronlock:'
DEFAULT_TTL = 3600
TTL_BY_CRON_TYPE = {
    'cron_hourly': 50 * 60,
    'cron_daily': 20 * 3600,
    'cron_weekly': 6 * 86400,
    'cron_monthly': 25 * 86400,
}


def ttl_for(cron_type):
    """TTL del candado para un tipo de cron (los tipos propios usan DEFAULT_TTL)."""
    return TTL_BY_CRON_TYPE.get(cron_type, DEFAULT_TTL)


def acquire(name, ttl, client=None):
    """Devuelve True si este proceso obtuvo el candado. Lanza la excepción de Redis si falla."""
    if client is None:
        from docassemble.webapp.daredis import r as client
    value = socket.gethostname() + ':' + str(int(time.time()))
    return bool(client.set(PREFIX + name, value, nx=True, ex=int(ttl)))


def redis_is_external():
    """True si el Redis configurado no es el local del contenedor."""
    from docassemble.base.config import parse_redis_uri
    host = parse_redis_uri()[0]
    return host not in ('localhost', '127.0.0.1', '::1')


def main(argv):
    args = [a for a in argv[1:] if not a.startswith('--') and not a.endswith('.yml')]
    if '--external' in argv:
        return 0 if redis_is_external() else 1
    if len(args) not in (1, 2):
        sys.stderr.write(__doc__)
        return 2
    try:
        got = acquire(args[0], int(args[1]) if len(args) == 2 else ttl_for(args[0]))
    except Exception as err:  # pylint: disable=broad-except
        sys.stderr.write('cronlock: Redis no disponible: ' + str(err) + '\n')
        return 2
    return 0 if got else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
