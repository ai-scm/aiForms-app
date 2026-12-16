# 5. Repos de infra de los clientes

Se clonaron los repos de infra de la organización (menos los `-mgr`, que son legados) y se revisó, en **todas sus ramas remotas**, cómo configuran AIForms. Solo se leyeron nombres de archivos y claves, **nunca valores**. De los 24 repos, **10 tienen AIForms**; los otros 14 (`adr`, `adr-sharedResources`, `adrm`, `adq`, `blendbr`, `bnd-sgademo`, `cat`, `enc`, `fae`, `fae-`, `hdc`, `icf`, `men`, `ssm`) no.

## 5.1 Las cuatro generaciones de configuración

| Gen. | Cómo se configura | Cómo le afecta 1.3 |
|---|---|---|
| **A** | `config.yml` completo y fijo en infra, que el `Dockerfile` copia; sin `.env` en la imagen | No se rompe: el arranque solo genera la configuración si existe `/tmp/.env`. Pero no mejora: las credenciales siguen en texto plano en el repo y la imagen. |
| **B** | Copias propias de `build_config.py` y `config.template.yml` en infra, que el `Dockerfile` copia sobre las de la imagen | Si solo suben la versión y el `.env`, sus `COPY` pisan los archivos nuevos y el script viejo ignora los ARN. Hay que borrar las copias. |
| **C** | `.env` + `build_config.py` de la imagen (1.2.x estándar) | La guía aplica tal cual. |
| **D** | Ya con secretos (1.3) | Nada. |

## 5.2 Resultado por repo y rama

Ramas de ambiente (no de `feat/`, `fix/` ni `hotfix/`) con AIForms 1.2 o superior:

| Repo | Rama | Versión | Gen. | Cómo le afecta |
|---|---|---|---|---|
| `bnd` | `main` | 1.2.4 | C | La guía aplica. Su `Dockerfile` hace `cat config.yml` al construir: las credenciales están en los logs de CodeBuild, y el build fallaría si queda ese `cat`. |
| `prv` | `main` | 1.2.4 | C | Igual que `bnd` `main`. |
| `bnd` | `develop` | 1.3.0-dev.1 | D | Migrada y desplegada. |
| `cju` | `main` | 1.2.0 | C + parche | `configure_forms.py` edita `config.yml` durante el build para registrar su formulario en `dispatch`: el build falla (el archivo ya no existe en ese momento) y, aunque pasara, se perdería al regenerar. Se resuelve con el `config.yml` parcial de 1.3.1. |
| `aca` | `main` y `develop` | 1.2.1 | B | Ver 5.4. |
| `sed` | `main` | 1.2.1 | B | Copias propias. Además un servicio `config-fix` que hace un `sed` sobre `config.yml` en ejecución: debería seguir funcionando porque la plantilla no tiene el valor que reemplaza. |
| `dnp` | `pocs` y `test` | 1.2.0 | A | `config.yml` fijo con claves propias (`dispatch`, acceso anónimo, `auto login`, función lambda). No se rompe; si algún día migran al `.env`, esas claves se conservan con el `config.yml` parcial. |

Por debajo de 1.2 o con otra imagen (no aplica la guía de v1.3; primero la de v1.2):

| Repo | Rama | Versión | Gen. | Nota |
|---|---|---|---|---|
| `pon` | `master`, `feat/aiforms-justificacion-gescov` | 1.0.0 | B | Ajustes reales en su plantilla: `auto login`, `password login`, `session lifetime`, texto del botón de Keycloak. Su plantilla fija la base de datos con la base interna y valores por defecto. `buildspec.yml` propio que ejecuta `build_certification_packages.py`. |
| `pon` | `poc`, `test` | 1.0.0 | A | `config.yml` fijo. |
| `spd` | `main`, `fix/correcciones-subsidio-comunitario` | 1.0.0 | B | Instala formularios con `local3.10` (las imágenes 1.2+ usan `local3.12`). |
| `nuv` | `master`, `test` | 1.0.0 | A | `config.yml` fijo. |
| `bnd` | `demo` | 1.0.0 | A | `config.yml` fijo. |
| `sed` | `test` | 1.0.0 | A | `config.yml` fijo. |
| `cnjsa` | `main` | 0.0.2 | A | **Otra imagen** (`nuv-devs-aiforms-portal-ecr-repo`), con claves propias (`dispatch`, `client max body size`). No aplica. |
| `cju`, `dnp` | `fix/…`, `feat/login-dnp` | 1.2.0 | C + parche | Ramas de feature, fuera de alcance. `dnp` `feat/login-dnp` parchea el login con `configure_login.py`. |

## 5.3 Lo que se aplica a todos

- Todos usan **rol externo** (`<cliente>-<ambiente>-aiforms-task-role`), y a cada uno hay que darle el permiso de Secrets Manager.
- Ninguno usa `secretParams`.
- Todos menos `aca` `develop` tienen EFS: el cron de 1.2.x copió allí el `config.yml` en texto plano. 1.3 lo borra al arrancar.
- Todos usan `base-aiforms-ecr` para las estables, lo que contradice a la guía de instalación (4.2), que dice `base-aiforms-prod-ecr`. Sigue sin confirmarse dónde se publica la `1.3.1`.

## 5.4 El caso de `aca` (Alcaldía de Cali)

### Qué tiene

| | `main` (producción) | `develop` (pruebas) |
|---|---|---|
| Dominio | `forms.ia.cali.gov.co` | `aiforms.test.ia.cali.gov.co` |
| Versión / repositorio | 1.2.1 / `base-aiforms-ecr` | 1.2.1 / `base-aiforms-ecr` |
| Rol de la tarea | `aca-prod-aiforms-task-role` (externo) | `aca-test-aiforms-task-role` (externo) |
| Recursos | 4 vCPU, 8 GB, **EFS sí**, Redis no | 4 vCPU, 8 GB, **sin EFS**, Redis no |
| Archivos en `AIForms/AIForms/` | `.env`, `Dockerfile`, `build_config.py`, `config.template.yml`, `config.yml`, `buildspec.yml`, 4 zips de formularios, `version_config.json` | `.env`, `Dockerfile`, `build_config.py`, `config.template.yml`, `buildspec.yml`, 2 zips, `version_config.json` |
| `.env` | Los cinco valores sensibles, incluidos `DB_USER` y `DB_PASSWORD` | Sin `DB_USER` ni `DB_PASSWORD` (usa la base interna con los valores por defecto) |
| `buildspec.yml` | **Personalizado** | Estándar |

Detalle de lo específico:

1. **Copias propias de `build_config.py` y `config.template.yml`** en infra. Son distintas de las de la imagen 1.2.x, pero la única diferencia real son claves `db/ssl …` y `table prefix` en `null` (el resto son diferencias de sintaxis, sin valor por defecto). **No pierde ningún ajuste.**
2. **`Dockerfile`** con los tres pasos de generación (`COPY` de la plantilla, `COPY` del script y `RUN python3 build_config.py && cp …`) **mezclados con la instalación de sus formularios**: `COPY docassemble-*.zip` y `pip install` (4 en `main`; 2 más `pyarrow==21.0.0` en `develop`).
3. **`buildspec.yml` de `main`**: durante el build lee la contraseña de la base del secreto `aca-prod-aiforms-db-credentials` (campo `password`) y la **escribe en el `.env`**. Es un parche propio para que la contraseña no viva en git, pero como el `.env` se copia a la imagen, **la contraseña queda dentro de la imagen**.
4. **`config.yml` suelto en `main`**, que el `Dockerfile` no usa: tiene 13 claves de tipo credencial, 11 con valor. Puede contener los valores de ejemplo de docassemble o credenciales reales: hay que revisarlo y borrarlo.
5. **Base interna en `develop`**: sin `DB_USER` ni `DB_PASSWORD`, usa los valores por defecto de la plantilla.

### Qué problemas le daría 1.3

| # | Problema | Consecuencia |
|---|---|---|
| 1 | Sus `COPY` de `build_config.py` y la plantilla pisan los de la imagen nueva | El script viejo ignora los ARN y `CONFIG_OUTPUT`: el contenedor arrancaría con el `config.yml` horneado al construir, con valores por defecto si ya quitaron las credenciales (no se probó). |
| 2 | El `buildspec.yml` de `main` sigue escribiendo la contraseña en el `.env` | La contraseña seguiría dentro de la imagen y el `.env` de la imagen tendría un valor que el secreto debe sobrescribir. |
| 3 | Si reemplazan el `Dockerfile` entero (lo que decía mi primera guía) | Pierden la instalación de sus formularios. |
| 4 | `develop` no tiene `DB_USER` ni `DB_PASSWORD` | En 1.3 los cinco valores son obligatorios: el contenedor **no arranca** hasta crear el secreto `db`. |
| 5 | El `config.yml` suelto de `main` | Si es real, son credenciales en git; si queda en la carpeta con la función de 1.3.1 activa, el arranque lo rechaza. |

### Cómo se resuelve

**No se aplicó nada en el repo de `aca`** (solo un `git pull` para actualizar la copia local). La solución está en la guía de actualización de `HoundocDocs`, que cubre todos los puntos **salvo el `buildspec.yml` de `main`** (el paso 7): ese paso se quitó de la guía y se trata con el cliente. Para `aca` se traduce en:

**Ambas ramas**

1. Crear los tres secretos en su cuenta (`aca-<ambiente>-aiforms-db`, `-keycloak`, `-app`) con los valores actuales, con el script de la guía. Pueden reutilizar `aca-prod-aiforms-db-credentials` como secreto `db` **solo si** tiene las claves `username` y `password` (no se pudo verificar).
2. Dar a su rol de tarea el permiso `secretsmanager:GetSecretValue` sobre esos tres secretos.
3. En `AIForms/AIForms/`: `git rm build_config.py config.template.yml`.
4. En el `Dockerfile`: **quitar solo** `COPY config.template.yml`, `COPY build_config.py` y el `RUN python3 build_config.py …`. Conservan `COPY .env`, los zips y los `pip install`.
5. En el `.env`: quitar `DB_USER`, `DB_PASSWORD`, `KEYCLOAK_CLIENT_SECRET`, `SECRET_KEY` y `ADMIN_PASSWORD`, y agregar los tres ARN.
6. `version_config.json`: `ecrRepoTag` a `1.3.1`.

**Solo `main`**

7. Quitar del `buildspec.yml` los pasos que leen `aca-prod-aiforms-db-credentials` y escriben `DB_PASSWORD` en el `.env`.
8. Revisar y borrar el `config.yml` suelto.

**Solo `develop`**

9. Crear el secreto `db` aunque use la base interna: copia temporal del `.env` fuera del repo con `DB_USER=docassemble` y una contraseña nueva, y pasarla al script con `--env-file`. Se mantiene el usuario `docassemble` (el de la base interna).

**No necesita** el `config.yml` parcial: sus diferencias con la plantilla estándar son solo valores `null`.
