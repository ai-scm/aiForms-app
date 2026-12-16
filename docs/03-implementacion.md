# 3. Implementación

## 3.1 Cómo queda el flujo

```
.env (config no sensible + 3 ARN) ─┐
                                   ├─► build_config.py ─► config.yml (600, www-data) ─► aplicación
Secrets Manager (5 valores) ───────┤       (al arrancar el contenedor)
config.yml parcial (opcional) ─────┘       ▲
                                           │ config.template.yml (dentro de la imagen)
```

Arranque del contenedor (`CMD` = `Docker/aiforms-start.sh`):

1. Si existe `/tmp/.env`: ejecuta `build_config.py` con `CONFIG_OUTPUT=/usr/share/docassemble/config/config.yml` y `CONFIG_OWNER=www-data`. Si algo falla, `set -e` detiene el script y el contenedor no arranca.
2. Borra `/usr/share/docassemble/backup/config.yml` para que `initialize.sh` no restaure uno viejo.
3. Hace `exec supervisord`. Sin `/tmp/.env` (ejecución local) arranca como la imagen original.

## 3.2 `aiForms-app` (este repo)

### Versión 1.3.0 (feature `secrets-manager`)

| Archivo | Cambio |
|---|---|
| `build_config.py` | Lee los tres secretos (`SECRET_SOURCES`), ya no exporta el `.env` a `os.environ`, exige los cinco valores sensibles, inserta los sensibles con `json.dumps` (un escalar YAML seguro), valida el YAML, escribe con permisos 600 y dueño configurable. Variables opcionales: `CONFIG_OUTPUT`, `CONFIG_OWNER`. Los errores nombran el concepto y la clave, nunca el valor. |
| `config.template.yml` | Sin valores por defecto en los campos sensibles. El valor por defecto de `CROSS_SITE_DOMAINS` (`*`) pasó a ir entre comillas: sin ellas no era YAML válido (`- *` es un alias). |
| `Docker/aiforms-start.sh` | **Nuevo.** Genera el `config.yml` al arrancar (ver 3.1). |
| `Dockerfile` | `boto3==1.42.17` en el pip del sistema y `CMD` hacia `aiforms-start.sh`. |
| `Docker/cron/docassemble-cron-daily.sh` | Ya no copia `config.yml` al respaldo; conserva el `rm -f` del respaldo viejo. |
| `.dockerignore`, `.gitignore` | Excluyen `.env*` (salvo `.env.example`), `docker-config/`, `/config.yml` (el de CircleCI), `*.pem` y `*.key`. |
| `docker-config/config.yml` | **Eliminado.** Tenía un secreto real de Keycloak y nadie lo usaba. |
| `.env.example`, `README.md`, `CHANGELOG.md`, `version.txt` | Plantilla sin valores, documentación de la configuración, entrada de changelog en inglés poco técnico y versión. |

### Versión 1.3.1 (feature `config-overrides`)

| Archivo | Cambio |
|---|---|
| `build_config.py` | `CONFIG_OVERRIDES`, `managed_keys()`, `load_overrides()`, `check_overrides()`, `merge_overrides()`, `apply_overrides()`. Detalle en [06-config-yml-parcial.md](06-config-yml-parcial.md). |
| `README.md`, `.env.example`, `CHANGELOG.md`, `version.txt` | Documentación de la función y versión `1.3.1`. |

### Commits y tags

| Hash | Fecha | Qué |
|---|---|---|
| `71dfd7484` | 2026-11-26 | `feat: read sensitive config from AWS Secrets Manager at container startup` |
| `cd3bdbde4` | 2026-11-26 | Merge de la feature en `develop` |
| `016d0010f` | 2026-11-26 | `chore: release version 1.3.0` |
| `77bfab09b` | 2026-11-26 | Merge de `release/1.3.0` en `main`. **Tag `1.3.0`** |
| `41ffacfdf` | 2026-11-27 | `feat: allow a partial config.yml per deployment` |
| `da93642c4` | 2026-11-27 | `chore: release version 1.3.1` |
| `71049ed64` | 2026-11-27 | Merge de `release/1.3.1` en `main`. **Tag `1.3.1`** |
| `15ea1a0e5` | 2026-11-27 | Merge del tag `1.3.1` en `develop` |

`1.3.0` se publicó en el remoto el 2026-11-26 (`main`, `develop` y el tag). **`1.3.1` solo existe en local.** Se hizo con git flow (`feature start/finish`, `release start/finish`).

## 3.3 `bnd-houndoc-infra` (rama `develop` = ambiente `devs`)

Se trabajó en la rama `feature/aiforms-secrets-manager`, creada desde `origin/develop`. El usuario publicó los commits en `develop`.

| Commit | Cambio |
|---|---|
| `49e29aa` | `AIForms/AIForms/.env`: se quitan `DB_USER`, `DB_PASSWORD`, `KEYCLOAK_CLIENT_SECRET`, `SECRET_KEY`, `ADMIN_PASSWORD` y las dos sobrantes `KEYCLOAK_ID`/`KEYCLOAK_SECRET`; se agregan `AIFORMS_DB_SECRET_ARN`, `AIFORMS_KEYCLOAK_SECRET_ARN` y `AIFORMS_APP_SECRET_ARN`. `Dockerfile`: se quita el `RUN python3 build_config.py && cp …`. `version_config.json`: `1.3.0-dev.1`. |
| `6ac3aea` | `version_config.json`: `ecrRepoUri` pasa a `base-aiforms-dev-ecr` (donde se publican las `-dev.N`). |

No cambian `buildspec.yml`, `pipelinesConfig.json`, `appConfig.json` ni el CDK. Reglas de ese repo (`AGENTS.md`): cada push a una rama despliega su ambiente, así que nunca se hizo push desde aquí.

## 3.4 `HoundocDeploymentCDK` (componente de referencia)

`Components/AIForms/` es la carpeta que los clientes copian a su repo de infra. Se actualizó en **ambas** ramas, sin mezclarlas (están muy divergentes, 57 commits contra 4):

| Rama | Commits | `ecrRepoUri` / `ecrRepoTag` |
|---|---|---|
| `main` | `7395408`, `d647744` | `base-aiforms-ecr` / `1.3.0` |
| `develop` | `fc6e6c0`, `fad87bc` | `base-aiforms-dev-ecr` / `1.3.0-dev.1` |

Cambios: `.env` plantilla (tres ARN vacíos y las claves no sensibles), `Dockerfile` sin la generación del `config.yml` y con la línea opcional `# COPY config.yml /tmp/config.overrides.yml`, y un `config.yml` de ejemplo todo comentado. **Solo local.**

## 3.5 `HoundocDocs`

| Documento | Cambio |
|---|---|
| `docs-migration-manual/aiforms/aiforms-update-v1.3.md` | **Nuevo.** Guía de actualización (inglés, formato Change Control). |
| `docs-installation-guide/AIForms.mdx` | Secretos y permiso, `.env` solo con ARN, requisito de red, post-despliegue y troubleshooting. |
| `docs-configuration-guide/AIForms/custom-configuration.md` | **Nuevo.** Guía del `config.yml` parcial. |
| `docs-configuration-guide/AIForms/user-persistence.md` | Reescrita: describía el flujo de build anterior. |
| `docs-configuration-guide/00.intro.md`, `AIForms/intro.md` | Enlaces a la página nueva. |

Commits: `71bda8b` (guía de actualización) y `6f1d163` (resto). **Solo local.** El sitio compila (`npm run build`, exit 0, 214 páginas) y ningún aviso corresponde a estas páginas; los 10 avisos de anclas rotas son preexistentes.

### La guía de actualización cubre

- Aplicabilidad (1.2.0 a 1.2.x; por debajo, primero la guía de v1.2) y los casos de entornos personalizados.
- Pasos: reunir datos, confirmar la imagen, red hacia Secrets Manager, crear secretos (con script probado), permiso IAM, editar los archivos de infra, commit y push, monitoreo, verificación y rotación opcional.
- Rollback, tabla de errores con los mensajes exactos del log y notas operativas.
