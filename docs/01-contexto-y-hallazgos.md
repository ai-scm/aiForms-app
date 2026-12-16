# 1. Contexto y hallazgos

## 1.1 Qué se pidió

1. Que el `.env` del repo de infra **ya no tenga credenciales ni valores delicados**, sino que estén en un secreto de AWS Secrets Manager.
2. Que esas variables **no estén en el contenedor**: quien descargue la imagen no debe tener las variables de entorno ni las credenciales.
3. Que los secretos estén **separados por concepto**, estáticos y **sin rotación**.
4. Documentar y publicar una guía de actualización para quien no tiene acceso a este repo.

## 1.2 Cómo funcionaba antes (AIForms 1.2.x)

AIForms es un fork de **docassemble**. La configuración pasaba por tres capas que usan nombres de variable distintos:

| Capa | Quién la procesa | Variables |
|---|---|---|
| 1. `.env` + `config.template.yml` | `build_config.py` | `DB_HOST`, `SECRET_KEY`, `KEYCLOAK_CLIENT_SECRET`… |
| 2. Arranque del contenedor | `Docker/initialize.sh`, `read_config.py` | `DBHOST`, `DAHOSTNAME`, `S3ENABLE`… |
| 3. Aplicación Python | `docassemble/base/config.py` | Lee `config.yml` y algunas variables |

La capa 1 la agregó el equipo (commit `a0e684f30`, abril de 2026). El `config.yml` de docassemble es su archivo de configuración propio (base de datos, URL, login, correo, almacenamiento, idioma).

El flujo completo hasta producción:

```
GitHub (aiForms-app) → CodeBuild → imagen base en ECR (base-aiforms-ecr / base-aiforms-dev-ecr)
                                         │
repo de infra  (AIForms/AIForms/)        ▼
  .env, Dockerfile, version_config  → CodeBuild de infra → imagen derivada → ECS Fargate
                                         (FROM aiforms:latest;
                                          COPY .env;
                                          RUN python3 build_config.py   ← aquí se horneaba el config.yml)
```

## 1.3 Hallazgos

### H1. La fuga real estaba en el `Dockerfile` del repo de infra
`AIForms/AIForms/Dockerfile` copiaba el `.env` (con credenciales), ejecutaba `build_config.py` **al construir** y dejaba `config.yml` con todo en `/usr/share/docassemble/config/`. La imagen desplegada contenía las credenciales. Solo se ve revisando el repo de infra, no este.

### H2. El repo completo quedaba dentro de una capa de la imagen base
`COPY . /tmp/docassemble/` seguido de `rm -rf /tmp/docassemble` no borra nada: la capa del `COPY` sigue en la imagen. Ahí iba `docker-config/config.yml`, que contenía un secreto real de Keycloak.

### H3. El `config.yml` se respaldaba cada día en el EFS y se restauraba al arrancar
El cron diario (`Docker/cron/docassemble-cron-daily.sh`) copiaba `config.yml` a `/usr/share/docassemble/backup/`, que en ECS es un volumen EFS, y `initialize.sh` lo restauraba al iniciar. Consecuencias: credenciales en texto plano en el EFS, y un `config.yml` nuevo habría sido pisado por el viejo.

### H4. `build_config.py` exportaba todo el `.env` a las variables de entorno y caía en silencio a valores por defecto
Las credenciales quedaban en el entorno del proceso. Si faltaba una, la plantilla usaba `changeme`, `change-me-in-production` o `docassemble` y la aplicación arrancaba igual.

### H5. Un error mío en la primera versión: el dueño del archivo
La primera implementación dejaba `config.yml` como `root` con permisos 600. docassemble lo lee como `www-data` (`read_config` se ejecuta con `su ... www-data`, y `uwsgi`/`celery` corren como ese usuario). Se detectó al revisar el flujo, antes de llegar a ECS, y se corrigió con `CONFIG_OWNER`.

### H6. El CDK ya sabe pasar secretos, pero como variables de entorno
La librería privada `@blend-colombia/houndoc-deployment-library` soporta `taskConfig.secretParams` (ECS los inyecta como variables). Es justo lo que se quería evitar, así que no se usa.

### H7. El rol de la tarea es externo y no tenía permisos de Secrets Manager
`bnd-devs-aiforms-task-role` solo tenía S3 del componente y EFS. El CDK solo crea permisos de lectura de secretos cuando se usa `secretParams`, así que el permiso hay que agregarlo aparte. `HoundocCDKResources` (`iam-stack.ts`) tiene un mecanismo parecido para un solo secreto llamado `<namespace>-secret-aiforms-credentials`, que no cubre los tres nuevos.

### H8. Las imágenes `-dev.N` se publican en otro repositorio ECR
Las versiones de desarrollo van a `base-aiforms-dev-ecr`, no a `base-aiforms-ecr`. El primer despliegue de infra falló por eso (`manifest unknown`).

### H9. Los repos de infra de los clientes tienen configuraciones muy distintas
Al revisar 24 repos aparecieron cuatro "generaciones" de configuración, con ajustes propios que el sistema nuevo podía perder. Ver [05-repos-infra-clientes.md](05-repos-infra-clientes.md).

### H10. Lo que los repos de infra hacen con el `config.yml` durante el build
Varios clientes parchean el `config.yml` al construir (`cju`, `dnp`), otros imprimen el archivo completo en los logs (`bnd` y `prv` de producción, con `cat`), y otros inyectan la contraseña de la base en el `.env` durante el build (`aca`). Todo eso deja de funcionar, o sigue filtrando, con el sistema nuevo.

### H11. Los `.env` versionados en el repo de infra son una práctica del equipo
Se confirmó con el usuario que **no es un problema** versionarlos. Lo que importa es que, tras el cambio, no contengan secretos. No se propuso quitarlos ni ignorarlos.

### H12. Cómo despliega la librería de despliegue
Revisada en las versiones 1.6.0 a 1.11.1 (`@blend-colombia/houndoc-deployment-library`): no copia ni reemplaza archivos de la carpeta de infra (solo ejecuta el `buildspec.yml` del componente y despliega la imagen que construyó); no define `command` ni `entryPoint`, así que se usa el `CMD` de la imagen; no activa ECS Exec; las tareas van en **subredes privadas sin IP pública**; el despliegue es rodante (`minHealthyPercent` 100, `maxHealthyPercent` 200), por lo que la tarea vieja sigue si la nueva no arranca; y no hay circuit breaker ni período de gracia del health check.
