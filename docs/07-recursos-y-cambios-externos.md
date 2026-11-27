# 7. Recursos y cambios fuera del repo

Inventario de lo que se creó, cambió y borró fuera de este repositorio, para poder auditarlo o deshacerlo.

## 7.1 AWS: cuenta de devs (perfil `BLEND-POCS`)

| Recurso | Acción | Estado |
|---|---|---|
| `bnd-devs-aiforms-db` (JSON: `username`, `password`) | Creado, con los valores del `.env` anterior de `bnd` `develop` | **Se conserva.** Sin rotación, clave KMS por defecto, tags `product`, `env`, `concept`, `owner` |
| `bnd-devs-aiforms-keycloak` (JSON: `client_secret`) | Creado, igual | **Se conserva** |
| `bnd-devs-aiforms-app` (JSON: `secret_key`, `admin_password`) | Creado, igual | **Se conserva** |
| Política inline `bnd-devs-aiforms-secrets-read` en el rol `bnd-devs-aiforms-task-role` | Creada: `secretsmanager:GetSecretValue` solo sobre los tres ARN | **Se conserva.** El rol ya tenía sus dos políticas originales (S3 del componente, EFS), sin tocar |
| `houndoc/aiforms/poc/db`, `/keycloak`, `/app` | Secretos de prueba con valores ficticios | **Borrados** (sin período de recuperación) |
| `zz-doctest-aiforms-db`, `-keycloak`, `-app` | Secretos de prueba para validar el script de la guía (dos rondas) | **Borrados** |

Los valores de los secretos reales se copiaron con un script que no imprime valores y comprueba que lo guardado coincide con el origen. Se leyeron del historial de git de `bnd-houndoc-infra` y no se guardaron en ningún otro lado; la copia temporal se borró.

La cuenta de devs es la misma a la que apunta el perfil `BLEND-POCS`, por eso los recursos de prueba se crearon allí y los reales también.

## 7.2 AWS: cuenta central de ECR (`874641912777`)

- Se usó el perfil de esa cuenta **solo** para descargar la imagen base `docassemble-os` (lo ejecutó el usuario; el `docker logout` se hizo después y se comprobó que no quedaba el token en `~/.docker/config.json`).
- Las consultas de solo lectura sobre ECR y CodeBuild de esa cuenta las ejecutó el usuario. El sistema de permisos de Claude Code bloqueó los intentos de hacerlo desde la sesión, y no se eludió.
- No se creó ni modificó nada en esa cuenta.

## 7.3 Repositorios

| Repo | Acción |
|---|---|
| 12 repos de infra | **Clonados** en `~/Documentos/projects` por SSH: `adrm`, `sed`, `dnp`, `blendbr`, `fae-`, `cju`, `spd`, `bnd-sgademo`, `hdc`, `men`, `fae`, `adq` (todos `*-houndoc-infra`). Los 12 que ya existían no se tocaron. |
| `aca-houndoc-infra`, `pon-houndoc-infra` | `git pull --ff-only` de la rama actual, a pedido del usuario. Sin cambios propios. |
| Demás repos de infra | `git fetch` (no modifica el árbol de trabajo). |
| `aiForms-app` | Sincronizado con `origin/main` tras un force-push del remoto: la rama local anterior quedó como `backup/old-main` (9 commits con la integración de SonarQube y un cambio de despliegue condicional, que el nuevo historial no contiene). |

## 7.4 Máquina local

- Imágenes Docker construidas (`aiforms:secrets-test`, dos veces) y descargadas (`docassemble-os`, `python:3.12-slim`, `busybox`): **las dos grandes se borraron** (28 GB). Quedan las pequeñas, que no se tocaron.
- `git flow init` en el `.git/config` de `aiForms-app` (ramas `main`/`develop`, tags sin prefijo). No es parte del repo.
- Entornos virtuales y scripts temporales en el directorio de trabajo de la sesión (no en el repo).

## 7.5 Documentos publicados

- Explicación visual como artifact privado: `https://claude.ai/artifact/6fGSypRcCw1632ZiHrtNBs`. Se compartió con personas de fuera de la organización; por eso el ID de la cuenta AWS se quitó de la página. Copia en [`html/`](html/).
