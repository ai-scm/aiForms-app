# AIForms

AIForms es el fork de [docassemble](https://docassemble.org) que usa Houndoc para formularios y documentos guiados, con inicio de sesión mediante Keycloak.

La documentación del cambio a secretos en AWS Secrets Manager (qué se hizo, por qué, pruebas y pendientes) está en [`docs/`](docs/README.md).

## Configuración y secretos

La configuración de la aplicación (`config.yml`) **se genera al arrancar el contenedor** y **la imagen Docker no contiene ningún secreto**. Los valores sensibles viven en AWS Secrets Manager y se leen en tiempo de ejecución con el rol IAM de la tarea.

```
 .env  (config no sensible + ARNs)  ──┐
                                      ├──►  build_config.py  ──►  config.yml (permisos 600)  ──►  aplicación
 Secrets Manager (valores sensibles) ─┘        │
                                     config.template.yml
```

- `config.template.yml`: plantilla con placeholders `{{VAR}}` o `{{VAR|valor_por_defecto}}`.
- `build_config.py`: lee el `.env`, pide los secretos a Secrets Manager, valida que no falte ninguno y escribe `config.yml` con permisos 600. Si falta un valor sensible termina con error y **no** escribe el archivo. No exporta nada al entorno del proceso.
- La imagen no incluye `.env` ni `docker-config/` (ver `.dockerignore`). Quien haga `docker pull` solo ve los ARN, que sin el rol IAM no sirven.

### Arranque del contenedor

El `CMD` de la imagen es `Docker/aiforms-start.sh`:

1. Si existe `/tmp/.env` (lo agrega el repositorio de infraestructura al construir su imagen derivada), ejecuta `build_config.py` con `CONFIG_OUTPUT=/usr/share/docassemble/config/config.yml` y `CONFIG_OWNER=www-data`. docassemble lee ese archivo como `www-data`, por eso no queda como `root`.
2. Borra `/usr/share/docassemble/backup/config.yml`. `initialize.sh` restaura ese respaldo al arrancar y pisaría el archivo recién generado.
3. Inicia `supervisord`.

Si falta un secreto o no hay permiso para leerlo, el script falla, **el contenedor no arranca** y el motivo queda en los logs. Sin `/tmp/.env` (ejecución local) arranca como la imagen original de docassemble.

El cron diario (`Docker/cron/docassemble-cron-daily.sh`) **ya no copia `config.yml` al volumen de respaldo**, para que las credenciales no se persistan en el EFS.

Variables opcionales de `build_config.py` (no contienen secretos): `CONFIG_OUTPUT` (ruta de salida) y `CONFIG_OWNER` (usuario dueño del archivo).

### Variables del `.env`

Ver `.env.example`. El `.env` **no debe contener credenciales**.

| Variable | Obligatoria | Para qué sirve |
|---|---|---|
| `AIFORMS_DB_SECRET_ARN` | sí* | ARN del secreto con las credenciales de la base de datos |
| `AIFORMS_KEYCLOAK_SECRET_ARN` | sí* | ARN del secreto con el client secret de Keycloak |
| `AIFORMS_APP_SECRET_ARN` | sí* | ARN del secreto con la clave interna y la contraseña del admin |
| `ADMIN_EMAIL` | no (`admin@example.com`) | Correo del administrador inicial |
| `URL_ROOT` | no (`https://localhost`) | URL pública base |
| `CROSS_SITE_DOMAINS` | no (`*`) | Dominios que pueden embeber o llamar a la app |
| `DB_HOST`, `DB_PORT`, `DB_NAME` | no | Ubicación y nombre de la base de datos PostgreSQL |
| `KEYCLOAK_CLIENT_ID` | no (`docassemble`) | Identificador del cliente en Keycloak |
| `KEYCLOAK_DOMAIN` | no (`auth.example.com`) | Dominio del servidor Keycloak |
| `KEYCLOAK_REALM` | no (`master`) | Realm de Keycloak |
| `REDIS_URL` | no (Redis local) | Redis compartido, por ejemplo ElastiCache: `rediss://<endpoint>:6379/0?ssl_cert_reqs=required`. Necesario para más de una réplica. Con Redis compartido, el cron corre en una sola réplica por periodo (candado `da:cronlock:*`) |

\* Cada ARN puede omitirse solo durante una migración: en ese caso los valores de ese secreto deben venir del `.env`. Los cinco valores sensibles siguen siendo obligatorios.

### Secretos en AWS Secrets Manager

Un secreto por concepto, **estático (sin rotación)**. En la cuenta `devs` se nombran `bnd-devs-aiforms-<concepto>`, como el resto de los secretos de esa cuenta; el nombre es libre porque el `.env` guarda el ARN. Cada secreto es un JSON:

| Secreto | Clave del JSON | Se usa como |
|---|---|---|
| `bnd-devs-aiforms-db` | `username`, `password` | `DB_USER`, `DB_PASSWORD` |
| `bnd-devs-aiforms-keycloak` | `client_secret` | `KEYCLOAK_CLIENT_SECRET` |
| `bnd-devs-aiforms-app` | `secret_key`, `admin_password` | `SECRET_KEY`, `ADMIN_PASSWORD` |

```json
{"username": "docassemble", "password": "<valor>"}
```

- `secret_key` se genera una sola vez por entorno (`openssl rand -hex 32`) y **no debe cambiar** cuando el entorno ya tiene datos: invalidaría sesiones y datos cifrados.
- `admin_password` solo se aplica al **crear** el administrador en el primer arranque.
- Se recomienda cifrar con una KMS CMK por entorno y etiquetar cada secreto (`product`, `env`, `concept`, `owner`).

### Requisitos de infraestructura

- El rol de la tarea de ECS necesita `secretsmanager:GetSecretValue` **solo sobre los 3 ARN** de los secretos (y `kms:Decrypt` sobre la clave si no se usa la de por defecto `aws/secretsmanager`). Con un rol externo, como `bnd-devs-aiforms-task-role`, esa política se agrega al rol: el CDK no la crea.
- El `Dockerfile` del repositorio de infraestructura debe limitarse a `FROM aiforms:<tag>` y `COPY .env /tmp/.env`. **No** debe ejecutar `build_config.py` al construir: eso dejaría `config.yml` con los valores dentro de la imagen. Versionar ese `.env` es correcto porque solo lleva configuración y ARN.
- **No** uses el bloque `secrets` de la definición de tarea de ECS: inyectaría los valores como variables de entorno del contenedor, que es justo lo que se quiere evitar.
- `config.yml` existe dentro del contenedor **en ejecución** (docassemble lo necesita), con permisos 600; no forma parte de la imagen. Restringe quién puede ejecutar comandos en las tareas.

### Configuración propia de cada despliegue (`config.yml` parcial)

Cada repositorio de infraestructura puede tener su propio `config.yml` con los ajustes de docassemble que **no** controlan las variables (`dispatch`, `auto login`, `password login`, `session lifetime`, `timezone`, textos de la página de login...). El archivo es **parcial**: solo lleva esos ajustes, sin las propiedades que ya se configuran con el `.env` o los secretos. Es opcional; sin él, el resultado es el mismo que sin esta función.

1. Crea `AIForms/AIForms/config.yml` en el repositorio de infraestructura, solo con tus ajustes:

   ```yaml
   dispatch:
     mi-formulario: docassemble.miformulario:data/questions/mi-formulario.yml
   auto login: keycloak
   password login: false
   session lifetime: 7200
   timezone: America/Bogota
   ```

2. Añade esta línea al `Dockerfile` de infraestructura, junto a `COPY .env /tmp/.env`:

   ```dockerfile
   COPY config.yml /tmp/config.overrides.yml
   ```

Se combina **encima** del `config.yml` generado: los diccionarios se fusionan, y las listas y los valores simples se reemplazan. Un valor `null` deja esa propiedad en `null`. El archivo resultante sigue siendo del usuario `www-data`, con permisos 600.

**Propiedades que no puede contener.** Las que ya controlan las variables o los secretos: son las que tienen un `{{...}}` en `config.template.yml` (`url root`, `cross site domains`, `secretkey`, `db.host`, `db.name`, `db.port`, `db.user`, `db.password`, `default admin account.email`, `default admin account.password` y las de `oauth.keycloak` salvo las que no son variables, como `display name` o `enable`). Si el archivo contiene alguna, el arranque falla, el contenedor no inicia y el log nombra la propiedad, nunca su valor. Así, un `config.yml` completo de una versión anterior se detecta de inmediato, y las credenciales no vuelven al repositorio.

Variable opcional de `build_config.py`: `CONFIG_OVERRIDES` (ruta del archivo; por defecto `config.overrides.yml` junto al script).

### Agregar una variable nueva

1. No sensible: añade el placeholder `{{NUEVA|default}}` en `config.template.yml` y la variable en el `.env` y en `.env.example`.
2. Sensible: añade la clave al secreto que corresponda, una entrada en `SECRET_SOURCES` (`build_config.py`) y el placeholder **sin** valor por defecto en la plantilla.

### Errores frecuentes

| Mensaje | Causa |
|---|---|
| `Faltan valores sensibles ...` | Falta un secreto, una clave dentro del secreto, o el ARN en el `.env`. |
| `No se pudo leer el secreto ...: AccessDeniedException` | El rol no tiene `GetSecretValue` o `kms:Decrypt` sobre ese secreto. |
| `No se pudo leer el secreto ...: ResourceNotFoundException` | ARN equivocado o de otra región. |
| `El config.yml generado no es YAML válido` | Algún valor del `.env` rompe el YAML (por ejemplo, comillas sin cerrar). |
| `[WARN] Variable 'X' no encontrada` | Un placeholder sin valor ni default; revisa el `.env`. |
| `config.overrides.yml contiene propiedades que ya se configuran con variables de entorno o secretos: ...` | El `config.yml` parcial trae propiedades que controlan las variables. Quítalas del archivo. |
| `config.overrides.yml no es YAML válido` / `debe ser un objeto YAML` | El archivo parcial tiene un error de sintaxis, o su nivel superior no es `clave: valor`. |

> El archivo `config.yml` de la **raíz** del repositorio es un job de CircleCI, no la configuración de la aplicación.

---

## Basado en docassemble

See the [docassemble web site] for a description of **docassemble**
and installation instructions.

To get help with using **docassemble**, join the [docassemble Slack
group].

[docassemble web site]: https://docassemble.org
[docassemble Slack group]: https://docassemble.org/docs/support.html
