#!/usr/bin/env python3
"""
build_config.py

Genera config.yml a partir de config.template.yml.

- Los valores NO sensibles se leen del archivo .env.
- Los valores sensibles se leen de AWS Secrets Manager (un secreto por
  concepto, ver SECRET_SOURCES). El .env solo contiene el ARN de cada secreto.
- Nada de lo leido se exporta a las variables de entorno del proceso.

Variables de entorno opcionales (no contienen secretos):
- CONFIG_OUTPUT: ruta del config.yml a generar (por defecto, junto a este script).
- CONFIG_OWNER:  usuario dueño del archivo generado (ej. www-data). El archivo se
                 escribe siempre con permisos 600; docassemble lo lee como www-data,
                 así que en el contenedor debe ser de ese usuario.
- CONFIG_OVERRIDES: ruta de un config.yml PARCIAL, opcional, con ajustes propios de
                 cada despliegue (dispatch, auto login, session lifetime, timezone...).
                 Se combina encima del config.yml generado. No puede contener
                 propiedades que ya controlan las variables o los secretos (las que
                 tienen un {{...}} en la plantilla): en ese caso el script termina con
                 error. Por defecto: config.overrides.yml junto a este script.

Los placeholders de la plantilla tienen la forma {{ VAR_NAME }} o
{{ VAR_NAME | valor_por_defecto }}. Los valores sensibles NO admiten
valor por defecto: si falta alguno, el script termina con error y no
escribe config.yml.
"""

from __future__ import annotations

import json
import os
import pwd
import re
import sys
from pathlib import Path

# Directorio base (donde está este script)
BASE_DIR = Path(__file__).resolve().parent

ENV_FILE = BASE_DIR / ".env"
CONFIG_TEMPLATE = BASE_DIR / "config.template.yml"
CONFIG_OUTPUT = Path(os.environ.get("CONFIG_OUTPUT") or BASE_DIR / "config.yml")
CONFIG_OWNER = os.environ.get("CONFIG_OWNER") or None
CONFIG_OVERRIDES = Path(os.environ.get("CONFIG_OVERRIDES") or BASE_DIR / "config.overrides.yml")

# variable del .env con el ARN -> {clave JSON del secreto: placeholder de la plantilla}
# Para agregar un concepto nuevo basta una entrada aquí y su placeholder en la plantilla.
SECRET_SOURCES = {
    "AIFORMS_DB_SECRET_ARN": {
        "username": "DB_USER",
        "password": "DB_PASSWORD",
    },
    "AIFORMS_KEYCLOAK_SECRET_ARN": {
        "client_secret": "KEYCLOAK_CLIENT_SECRET",
    },
    "AIFORMS_APP_SECRET_ARN": {
        "secret_key": "SECRET_KEY",
        "admin_password": "ADMIN_PASSWORD",
    },
}

# Placeholders que nunca pueden quedar vacíos ni tener valor por defecto.
SENSITIVE_KEYS = {key for mapping in SECRET_SOURCES.values() for key in mapping.values()}

# Patrón para {{ VAR_NAME }} o {{ VAR_NAME | default_value }}.
PLACEHOLDER = re.compile(r"\{\{\s*(\w+)(?:\s*\|\s*([^}]*?))?\s*\}\}")


class ConfigError(Exception):
    """Error de configuración. El mensaje nunca incluye valores de secretos."""


def load_env(env_path: Path) -> dict[str, str]:
    """Parsea un archivo .env y retorna un diccionario con las variables."""
    env_vars: dict[str, str] = {}
    if not env_path.exists():
        raise ConfigError(f"No se encontró el archivo: {env_path}")

    with env_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, _, value = line.partition("=")
                env_vars[key.strip()] = value.strip()
    return env_vars


def region_from_arn(arn: str) -> str | None:
    """arn:aws:secretsmanager:<region>:<cuenta>:secret:<nombre> -> <region>."""
    parts = arn.split(":")
    if len(parts) >= 6 and parts[0] == "arn" and parts[3]:
        return parts[3]
    return None


def load_secret(arn: str, clients: dict) -> dict:
    """Lee un secreto JSON de Secrets Manager con las credenciales estándar de boto3
    (rol de la tarea en ECS, perfil o variables AWS en desarrollo)."""
    try:
        import boto3
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError as exc:
        raise ConfigError("boto3 no está instalado; es necesario para leer Secrets Manager") from exc

    region = region_from_arn(arn) or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    if not region:
        raise ConfigError(f"No se pudo determinar la región del ARN: {arn}")
    if region not in clients:
        clients[region] = boto3.client("secretsmanager", region_name=region)

    try:
        response = clients[region].get_secret_value(SecretId=arn)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "ClientError")
        raise ConfigError(f"No se pudo leer el secreto {arn}: {code}") from None
    except BotoCoreError as exc:
        raise ConfigError(f"No se pudo leer el secreto {arn}: {type(exc).__name__}") from None

    raw = response.get("SecretString")
    if raw is None:
        raise ConfigError(f"El secreto {arn} no tiene SecretString (¿es binario?)")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise ConfigError(f"El secreto {arn} no es un JSON válido") from None
    if not isinstance(data, dict):
        raise ConfigError(f"El secreto {arn} debe ser un objeto JSON")
    return data


def load_secrets(env_vars: dict[str, str]) -> dict[str, str]:
    """Resuelve todos los secretos configurados y los devuelve como {placeholder: valor}."""
    resolved: dict[str, str] = {}
    clients: dict = {}
    for arn_var, key_map in SECRET_SOURCES.items():
        arn = env_vars.get(arn_var) or os.environ.get(arn_var)
        concept = arn_var.removeprefix("AIFORMS_").removesuffix("_SECRET_ARN").lower()
        if not arn:
            print(f"[INFO] {concept}: {arn_var} no definido, se omite Secrets Manager para este concepto")
            continue

        data = load_secret(arn, clients)
        for json_key, placeholder in key_map.items():
            value = data.get(json_key)
            if not isinstance(value, str) or value == "":
                raise ConfigError(
                    f"El secreto '{concept}' no tiene la clave '{json_key}' (o está vacía o no es texto)"
                )
            resolved[placeholder] = value
        print(f"[INFO] {concept}: {len(key_map)} claves cargadas desde Secrets Manager")
    return resolved


def render_config(template_path: Path, env_vars: dict[str, str]) -> str:
    """Reemplaza los placeholders de la plantilla y devuelve el YAML resultante."""
    if not template_path.exists():
        raise ConfigError(f"No se encontró el template: {template_path}")

    content = template_path.read_text(encoding="utf-8")

    def replacer(match: re.Match) -> str:
        var_name = match.group(1)
        default_value = match.group(2).strip() if match.group(2) is not None else None
        if var_name in env_vars:
            value = env_vars[var_name]
            if var_name in SENSITIVE_KEYS:
                # json.dumps produce un escalar YAML válido entre comillas dobles,
                # así que :, #, comillas y saltos de línea no rompen el archivo.
                return json.dumps(value)
            return value
        if default_value is not None:
            return default_value
        # Sin variable y sin default: dejar el placeholder como advertencia
        print(f"[WARN] Variable '{var_name}' no encontrada y sin valor por defecto")
        return match.group(0)

    return PLACEHOLDER.sub(replacer, content)


def validate_yaml(rendered: str) -> None:
    """Comprueba que el resultado sea YAML válido (si PyYAML está disponible)."""
    try:
        import yaml
    except ImportError:
        print("[WARN] PyYAML no está instalado, se omite la validación del YAML")
        return
    try:
        yaml.safe_load(rendered)
    except yaml.YAMLError as exc:
        # No se muestra el contenido: podría incluir valores sensibles.
        mark = getattr(exc, "problem_mark", None)
        where = f" (línea {mark.line + 1})" if mark else ""
        raise ConfigError(f"El config.yml generado no es YAML válido{where}") from None


def managed_keys(template_text: str) -> set[tuple[str, ...]]:
    """Rutas de las propiedades que controlan las variables: las que llevan un {{...}}
    en la plantilla. Un elemento de lista cuenta para la propiedad que lo contiene."""
    managed: set[tuple[str, ...]] = set()
    stack: list[tuple[int, str]] = []  # (indentación, clave)
    for raw in template_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- "):
            if "{{" in line and stack:
                managed.add(tuple(key for _, key in stack))
            continue
        if ":" not in line:
            continue
        indent = len(raw) - len(raw.lstrip())
        key, _, value = line.partition(":")
        key = key.strip().strip('"').strip("'")
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack.append((indent, key))
        if "{{" in value:
            managed.add(tuple(k for _, k in stack))
    return managed


def load_overrides(path: Path) -> dict | None:
    """Lee el config.yml parcial. Devuelve None si no existe."""
    if not path.exists():
        return None
    try:
        import yaml
    except ImportError:
        raise ConfigError("PyYAML no está instalado; es necesario para usar " + path.name) from None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (línea {mark.line + 1})" if mark else ""
        raise ConfigError(f"{path.name} no es YAML válido{where}") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name} debe ser un objeto YAML (clave: valor) en el nivel superior")
    return data


def check_overrides(overrides: dict, managed: set[tuple[str, ...]], name: str) -> None:
    """Rechaza el archivo si toca propiedades que ya controlan las variables o los secretos.
    El mensaje nombra las propiedades, nunca sus valores."""
    conflicts = set()
    for path in managed:
        node = overrides
        for depth, part in enumerate(path):
            if not isinstance(node, dict) or part not in node:
                break
            node = node[part]
            if depth == len(path) - 1:
                conflicts.add("/".join(path))
            elif not isinstance(node, dict):
                conflicts.add("/".join(path[: depth + 1]) + " (reemplaza propiedades gestionadas)")
                break
    if conflicts:
        raise ConfigError(
            f"{name} contiene propiedades que ya se configuran con variables de entorno o "
            "secretos: " + ", ".join(sorted(conflicts)) + ". Quítalas del archivo."
        )


def merge_overrides(base: dict, extra: dict) -> dict:
    """Fusión recursiva: los diccionarios se combinan; listas y valores simples se reemplazan."""
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            merge_overrides(base[key], value)
        else:
            base[key] = value
    return base


def apply_overrides(rendered: str, overrides: dict) -> str:
    """Combina el config.yml parcial con el generado y devuelve el YAML resultante."""
    import yaml

    try:
        base = yaml.safe_load(rendered)
    except yaml.YAMLError:
        raise ConfigError("El config.yml generado no es YAML válido") from None
    merge_overrides(base, overrides)
    return yaml.safe_dump(base, allow_unicode=True, sort_keys=False, width=1000)


def resolve_owner(name: str | None) -> tuple[int, int] | None:
    """Devuelve (uid, gid) del usuario indicado en CONFIG_OWNER, o None si no se pidió."""
    if not name:
        return None
    try:
        entry = pwd.getpwnam(name)
    except KeyError:
        raise ConfigError(f"CONFIG_OWNER: el usuario '{name}' no existe") from None
    if os.geteuid() != 0 and os.geteuid() != entry.pw_uid:
        raise ConfigError(f"CONFIG_OWNER: se necesita ser root para asignar el archivo a '{name}'")
    return entry.pw_uid, entry.pw_gid


def write_private(path: Path, content: str, owner: tuple[int, int] | None = None) -> None:
    """Escribe el archivo con permisos 600 desde el momento de su creación.
    Si se indica owner, el archivo cambia de dueño antes de quedar en su ruta final."""
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.chmod(tmp, 0o600)
        if owner is not None:
            os.chown(tmp, owner[0], owner[1])
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def main() -> None:
    print("=== build_config: generación de config.yml ===")

    # Falla pronto, antes de llamar a AWS, si el dueño pedido no es válido.
    owner = resolve_owner(CONFIG_OWNER)

    # 1. Valores no sensibles (y ARNs) desde .env. No se exportan al entorno.
    env_vars = load_env(ENV_FILE)
    print(f"[INFO] Variables cargadas desde .env: {sorted(env_vars.keys())}")

    # 2. Valores sensibles desde Secrets Manager.
    secrets = load_secrets(env_vars)
    for key in sorted(SENSITIVE_KEYS & env_vars.keys() & secrets.keys()):
        print(f"[WARN] '{key}' está en el .env y en Secrets Manager: se usa Secrets Manager")
    merged = {**env_vars, **secrets}

    # 3. Los valores sensibles son obligatorios.
    missing = sorted(k for k in SENSITIVE_KEYS if not merged.get(k))
    if missing:
        raise ConfigError(
            "Faltan valores sensibles (ni en Secrets Manager ni en .env): " + ", ".join(missing)
        )

    # 4. Renderizar, validar y escribir.
    rendered = render_config(CONFIG_TEMPLATE, merged)

    # 4b. config.yml parcial del despliegue (opcional), combinado encima del generado.
    overrides = load_overrides(CONFIG_OVERRIDES)
    if overrides:
        check_overrides(
            overrides, managed_keys(CONFIG_TEMPLATE.read_text(encoding="utf-8")), CONFIG_OVERRIDES.name
        )
        rendered = apply_overrides(rendered, overrides)
        print(
            f"[INFO] overrides: {len(overrides)} propiedades de nivel superior desde "
            f"{CONFIG_OVERRIDES.name}: {sorted(overrides)}"
        )
    elif overrides is None:
        print(f"[INFO] overrides: sin {CONFIG_OVERRIDES.name}")
    validate_yaml(rendered)
    write_private(CONFIG_OUTPUT, rendered, owner)
    print(f"[OK] config.yml generado en: {CONFIG_OUTPUT}" + (f" (dueño: {CONFIG_OWNER})" if owner else ""))
    print("=== Listo ===")


if __name__ == "__main__":
    try:
        main()
    except ConfigError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
