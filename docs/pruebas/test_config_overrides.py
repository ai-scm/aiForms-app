#!/usr/bin/env python3
"""Pruebas de build_config.py (config.yml parcial), sin AWS.

Usa valores ficticios (test.env) y compara contra la salida de la versión 1.3.0, que
se obtiene del tag `1.3.0` del propio repositorio.

Requisitos: Python 3, PyYAML y git (con el tag 1.3.0 disponible).
Uso, desde cualquier carpeta:

    python3 docs/pruebas/test_config_overrides.py

Termina con código 0 si todos los casos pasan.
"""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PY = sys.executable
WORK = Path(tempfile.mkdtemp(prefix="aiforms-test-"))
OUT = WORK / "out.yml"
ok = fail = 0


def git_show(ref_path: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), "show", ref_path],
                          capture_output=True, text=True, check=True).stdout


def prepare(dest: Path, script: str, template: str) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "build_config.py").write_text(script, encoding="utf-8")
    (dest / "config.template.yml").write_text(template, encoding="utf-8")
    shutil.copy(HERE / "test.env", dest / ".env")


def run(cwd: Path, out: Path, overrides=None, env_extra=None):
    for p in (out, out.with_name(out.name + ".tmp"), cwd / "config.overrides.yml"):
        if p.exists():
            p.unlink()
    if overrides is not None:
        (cwd / "config.overrides.yml").write_text(overrides, encoding="utf-8")
    env = {**os.environ, "CONFIG_OUTPUT": str(out), **(env_extra or {})}
    r = subprocess.run([PY, "build_config.py"], cwd=cwd, env=env, capture_output=True, text=True)
    return r, (out.read_text(encoding="utf-8") if out.exists() else None)


def check(name, cond, extra=""):
    global ok, fail
    print(("OK   " if cond else "FAIL ") + name + (" -> " + extra if extra and not cond else ""))
    ok += bool(cond)
    fail += not cond


# Línea base: el script y la plantilla de 1.3.0
BASE_DIR = WORK / "base130"
prepare(BASE_DIR, git_show("1.3.0:build_config.py"), git_show("1.3.0:config.template.yml"))
r, base = run(BASE_DIR, WORK / "baseline.yml")
assert r.returncode == 0, r.stderr

# Código actual
CUR = WORK / "current"
prepare(CUR, (ROOT / "build_config.py").read_text(encoding="utf-8"),
        (ROOT / "config.template.yml").read_text(encoding="utf-8"))
sys.path.insert(0, str(CUR))
import importlib  # noqa: E402
bc = importlib.import_module("build_config")

# 1. Sin archivo = idéntico a 1.3.0
r, out = run(CUR, OUT)
check("sin archivo: salida idéntica a 1.3.0 (byte a byte)", r.returncode == 0 and out == base)
check('sin archivo: log "sin config.overrides.yml"', "sin config.overrides.yml" in r.stdout)
for name, txt in (("archivo vacío", ""), ("solo comentarios", "# nada por ahora\n")):
    r, out = run(CUR, OUT, txt)
    check(f"{name}: válido y salida idéntica", r.returncode == 0 and out == base, r.stderr)

# 2. Claves gestionadas deducidas de la plantilla
managed = {"/".join(p) for p in bc.managed_keys((CUR / "config.template.yml").read_text(encoding="utf-8"))}
expected = {"cross site domains", "redis", "db/host", "db/name", "db/password", "db/port", "db/user",
            "default admin account/email", "default admin account/password", "secretkey", "url root"}
expected |= {"oauth/keycloak/" + k for k in (
    "authorization url", "authorization_url", "client id", "client secret", "client_id",
    "client_secret", "domain", "id", "key", "realm", "secret", "token url", "token_url",
    "userinfo url", "userinfo_url")}
check(f"claves gestionadas = las 26 esperadas ({len(managed)})", managed == expected, str(sorted(managed ^ expected)))

# 3. Archivo parcial válido
parcial = """dispatch:
  cambio-fabricantes: docassemble.cambiofabricantes:data/questions/cambio-fabricantes.yml
auto login: keycloak
password login: false
session lifetime: 7200
timezone: America/Bogota
oauth:
  keycloak:
    display name: "Iniciar sesión con Keycloak"
"""
r, out = run(CUR, OUT, parcial)
c = yaml.safe_load(out) if out else {}
b = yaml.safe_load(base)
check("parcial: se ejecuta sin error", r.returncode == 0, r.stderr)
check("parcial: propiedades nuevas aplicadas",
      c.get("dispatch") == {"cambio-fabricantes": "docassemble.cambiofabricantes:data/questions/cambio-fabricantes.yml"}
      and c.get("auto login") == "keycloak" and c.get("password login") is False and c.get("session lifetime") == 7200)
check("parcial: valor existente reemplazado (timezone)", c.get("timezone") == "America/Bogota" and b.get("timezone") != "America/Bogota")
check("parcial: fusión recursiva (keycloak conserva el resto)",
      c["oauth"]["keycloak"]["display name"] == "Iniciar sesión con Keycloak"
      and c["oauth"]["keycloak"]["enable"] is True
      and c["oauth"]["keycloak"]["domain"] == b["oauth"]["keycloak"]["domain"])
check("parcial: variables y secretos intactos",
      all(c[k] == b[k] for k in ("secretkey", "url root", "cross site domains", "db", "default admin account")))
check("parcial: nada más cambió",
      all(c[k] == b[k] for k in b if k not in ("dispatch", "auto login", "password login", "session lifetime", "timezone", "oauth")))
check("parcial: permisos 600", stat.S_IMODE(OUT.stat().st_mode) == 0o600)
check("parcial: log con nombres y sin valores",
      "overrides: 6 propiedades" in r.stdout and "cambio-fabricantes" not in r.stdout
      and "Bogota" not in r.stdout and "test-secret-key" not in r.stdout)


# 4. Errores
def espera_error(name, txt, debe, no_debe=()):
    r, out = run(CUR, OUT, txt)
    good = (r.returncode == 1 and out is None and all(d in r.stderr for d in debe)
            and not any(n in r.stderr + r.stdout for n in no_debe))
    check(name, good, f"rc={r.returncode} salida={out is not None} stderr={r.stderr.strip()[:160]}")


sens = ("test-secret-key", "test-kc", "test-db", "pa:ss")
espera_error("rechaza db.password", "db:\n  password: x\n", ["db/password"], sens + ("x\n",))
espera_error("rechaza secretkey", "secretkey: abc\n", ["secretkey"])
espera_error("rechaza oauth.keycloak.secret", "oauth:\n  keycloak:\n    secret: s3cr3t\n", ["oauth/keycloak/secret"], ("s3cr3t",))
espera_error("rechaza url root", "url root: https://otra\n", ["url root"])
espera_error("rechaza cross site domains (lista)", "cross site domains:\n  - https://x\n", ["cross site domains"])
espera_error("rechaza padre reemplazado (db: null)", "db: null\n", ["db (reemplaza propiedades gestionadas)"])
espera_error("rechaza padre reemplazado por escalar (oauth: x)", "oauth: x\n", ["oauth"])
espera_error("rechaza un config.yml completo heredado", base, ["db/host", "secretkey", "db/password"], sens)
espera_error("YAML inválido", "a: [1, 2\n", ["no es YAML válido"])
espera_error("raíz que no es objeto (lista)", "- a\n- b\n", ["debe ser un objeto"])
espera_error("raíz que no es objeto (texto)", "solo texto\n", ["debe ser un objeto"])

# 5. Casos límite
r, out = run(CUR, OUT, "words:\n  - mi-lista.yml\n")
c = yaml.safe_load(out) if out else {}
check("las listas se reemplazan (words)", r.returncode == 0 and c.get("words") == ["mi-lista.yml"])
r, out = run(CUR, OUT, "exitpage: null\n")
c = yaml.safe_load(out) if out else {}
check("un valor null pone la propiedad en null", r.returncode == 0 and "exitpage" in c and c["exitpage"] is None)
raro = ("title note: \"dos puntos: sí, # no es comentario, 'comillas' y \\\"dobles\\\" — ñ é 日本\"\n"
        "login page pre: |\n  <div class=\"x\">\n    Hola: mundo # fin\n  </div>\n")
r, out = run(CUR, OUT, raro)
c = yaml.safe_load(out) if out else {}
check("caracteres especiales, Unicode y bloque literal",
      r.returncode == 0 and "日本" in c["title note"] and "'comillas'" in c["title note"]
      and c["login page pre"] == '<div class="x">\n  Hola: mundo # fin\n</div>\n', str(c.get("login page pre")))
r, out = run(CUR, OUT, "nueva clave: 1\n", {"CONFIG_OVERRIDES": str(CUR / "otro.yml")})
check("CONFIG_OVERRIDES apunta a otra ruta (ignora el archivo por defecto)", r.returncode == 0 and out == base)
(CUR / "otro.yml").write_text("nueva clave: 1\n", encoding="utf-8")
r, out = run(CUR, OUT, None, {"CONFIG_OVERRIDES": str(CUR / "otro.yml")})
c = yaml.safe_load(out) if out else {}
check("CONFIG_OVERRIDES con ruta propia se aplica", r.returncode == 0 and c.get("nueva clave") == 1)

# 6. REDIS_URL (1.3.2): Redis compartido
REDIS_URL = "rediss://master.ejemplo.cache.amazonaws.com:6379/0?ssl_cert_reqs=required"
env_file = CUR / ".env"
env_original = env_file.read_text(encoding="utf-8")
env_file.write_text(env_original + f"\nREDIS_URL={REDIS_URL}\n", encoding="utf-8")
r, out = run(CUR, OUT)
c = yaml.safe_load(out) if out else {}
check("REDIS_URL: se escribe en redis (con ? = : sin comillas)", r.returncode == 0 and c.get("redis") == REDIS_URL, str(c.get("redis")))
check("REDIS_URL: el resto del archivo no cambia",
      r.returncode == 0 and out.replace(REDIS_URL, "null") == base)
r, out = run(CUR, OUT, "redis: redis://otro:6379\n")
check("REDIS_URL: redis en config.yml parcial se rechaza", r.returncode != 0 and "redis" in (r.stdout + r.stderr))
env_file.write_text(env_original, encoding="utf-8")
r, out = run(CUR, OUT)
c = yaml.safe_load(out) if out else {}
check("sin REDIS_URL: redis queda null", r.returncode == 0 and c.get("redis") is None and out == base)

shutil.rmtree(WORK, ignore_errors=True)
print(f"\n{ok} OK, {fail} FALLOS")
sys.exit(1 if fail else 0)
