#!/usr/bin/env python3
"""Pruebas de docassemble_webapp/docassemble/webapp/cronlock.py (candado del cron).

Parte 1 (siempre): cliente Redis simulado con la semántica de SET NX EX y reloj propio.
Parte 2 (opcional): Redis real en Docker y el módulo `redis`; se omite si falta alguno.

Uso, desde cualquier carpeta:

    python3 docs/pruebas/test_cronlock.py

Termina con código 0 si todos los casos pasan.
"""
import importlib.util
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "cronlock", ROOT / "docassemble_webapp/docassemble/webapp/cronlock.py")
cronlock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cronlock)
ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    print(("OK   " if cond else "FAIL ") + name + (" -> " + str(extra) if extra and not cond else ""))
    ok += bool(cond)
    fail += not cond


class FakeRedis:
    """SET con nx/ex y reloj manual; atómico igual que Redis (un hilo a la vez)."""

    def __init__(self):
        self.now = 1000.0
        self.data = {}
        self.lock = threading.Lock()

    def set(self, key, value, nx=False, ex=None):
        with self.lock:
            hit = self.data.get(key)
            if hit and hit[1] > self.now:
                if nx:
                    return None
            self.data[key] = (value, self.now + ex if ex else float("inf"))
            return True


class BrokenRedis:
    def set(self, *a, **k):
        raise ConnectionError("caído")


# --- Parte 1: simulado ---
r = FakeRedis()
check("la primera réplica obtiene el candado", cronlock.acquire("cron_hourly", 3000, r) is True)
check("la segunda no", cronlock.acquire("cron_hourly", 3000, r) is False)
check("la tercera no", cronlock.acquire("cron_hourly", 3000, r) is False)
check("otro nombre es independiente", cronlock.acquire("cron_daily", 3000, r) is True)
r.now += 2999
check("sigue tomado antes de expirar", cronlock.acquire("cron_hourly", 3000, r) is False)
r.now += 2
check("tras expirar se puede tomar de nuevo", cronlock.acquire("cron_hourly", 3000, r) is True)
val = r.data[cronlock.PREFIX + "cron_hourly"][0]
check("el valor guarda host y hora", ":" in val and val.rsplit(":", 1)[1].isdigit(), val)

r2 = FakeRedis()
wins = []
threads = [threading.Thread(target=lambda: wins.append(cronlock.acquire("x", 60, r2))) for _ in range(20)]
[t.start() for t in threads]
[t.join() for t in threads]
check("20 hilos simultáneos: exactamente uno gana", wins.count(True) == 1 and wins.count(False) == 19, wins)

try:
    cronlock.acquire("x", 60, BrokenRedis())
    check("Redis caído propaga la excepción (cron.py la captura y omite)", False)
except ConnectionError:
    check("Redis caído propaga la excepción (cron.py la captura y omite)", True)

check("TTL horario 50 min", cronlock.ttl_for("cron_hourly") == 3000)
check("TTL diario 20 h", cronlock.ttl_for("cron_daily") == 72000)
check("TTL semanal 6 d", cronlock.ttl_for("cron_weekly") == 6 * 86400)
check("TTL mensual 25 d", cronlock.ttl_for("cron_monthly") == 25 * 86400)
check("tipo propio usa el TTL por defecto", cronlock.ttl_for("cron_pruebalock") == cronlock.DEFAULT_TTL)
# sin Redis compartido cada contenedor tiene su propio Redis: cada uno obtiene su candado
check("Redis separados por contenedor: todos obtienen (comportamiento actual)",
      all(cronlock.acquire("cron_daily", 72000, FakeRedis()) for _ in range(3)))

# El candado debe tomarse antes de importar la aplicación, para que quien pierde no cargue memoria
cron_src = (ROOT / "docassemble_webapp/docassemble/webapp/cron.py").read_text(encoding="utf-8")
i_lock = cron_src.find("cronlock.acquire(")
i_server = cron_src.find("from docassemble.webapp.server import")
check("cron.py toma el candado antes de importar server", 0 < i_lock < i_server, (i_lock, i_server))
check("cron.py toma el candado una sola vez", cron_src.count("cronlock.acquire(") == 1)

# --- Parte 2: Redis real ---
try:
    import redis  # noqa: E402
except ImportError:
    redis = None
if redis is None or not shutil.which("docker"):
    print("OMIT Redis real (falta el módulo redis o docker)")
else:
    name = "cronlock-test-%d" % int(time.time())
    out = subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1::6379", "redis:7-alpine"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        print("OMIT Redis real (docker no pudo iniciar redis:7-alpine): " + out.stderr.strip()[:120])
    else:
        try:
            port = subprocess.run(["docker", "port", name, "6379/tcp"], capture_output=True, text=True,
                                  check=True).stdout.split(":")[-1].strip()
            for _ in range(50):
                try:
                    redis.StrictRedis(port=int(port)).ping()
                    break
                except Exception:  # pylint: disable=broad-except
                    time.sleep(0.2)
            clients = [redis.StrictRedis(port=int(port)) for _ in range(3)]
            res = []
            ths = [threading.Thread(target=lambda c=c: res.append(cronlock.acquire("real", 2, c))) for c in clients]
            [t.start() for t in ths]
            [t.join() for t in ths]
            check("Redis real: 3 clientes simultáneos, solo uno obtiene", res.count(True) == 1, res)
            check("Redis real: el TTL quedó fijado", 0 < clients[0].ttl(cronlock.PREFIX + "real") <= 2)
            time.sleep(2.2)
            check("Redis real: tras expirar se vuelve a obtener", cronlock.acquire("real", 2, clients[1]) is True)
        finally:
            subprocess.run(["docker", "stop", name], capture_output=True)

print("\n%d OK, %d fallas" % (ok, fail))
sys.exit(1 if fail else 0)
