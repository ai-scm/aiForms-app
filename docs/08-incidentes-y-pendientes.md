# 8. Incidentes, correcciones y pendientes

## 8.1 Incidentes y correcciones

| # | Qué pasó | Cómo se corrigió |
|---|---|---|
| I1 | **Exposición parcial de una credencial.** Al revisar el `.env` de `bnd` `develop`, un comando para comprobar el salto de línea final imprimió los últimos 80 bytes del archivo, y salió parte de `DB_PASSWORD` de devs. | Se avisó en el momento. **Pendiente: rotar** `DB_PASSWORD` de devs. Ese valor ya estaba en el historial de git de infra, pero la exposición en la sesión se suma. El valor no se reproduce en esta documentación. |
| I2 | La primera versión de `build_config.py` dejaba `config.yml` como `root` con permisos 600, ilegible para `www-data`. | Se encontró al revisar `initialize.sh` y `read_config.py`. Se agregó `CONFIG_OWNER`/`CONFIG_OUTPUT` y se probó con la imagen real. |
| I3 | El respaldo diario en EFS iba a pisar el `config.yml` nuevo con uno viejo. | Se desactivó el respaldo del `config.yml` en el cron y el arranque borra el existente. |
| I4 | La primera guía de actualización decía "reemplaza el `Dockerfile` completo", lo que borraría los formularios de `cju`, `aca` y `spd`. | La guía ahora edita solo las tres líneas de generación (D21). |
| I5 | La comprobación `grep -c build_config.py` de la guía devolvía 1 por un comentario del propio `Dockerfile` recomendado. | Ahora excluye las líneas comentadas. |
| I6 | Un corte de texto al editar la guía dejó un trozo duplicado del paso 10 (se detuvo en el separador de una tabla). | Se eliminó y se revisó la estructura y las anclas. |
| I7 | El primer despliegue de infra falló: `manifest unknown`. | La imagen `-dev` está en `base-aiforms-dev-ecr` (H8). Se cambió `ecrRepoUri` (`6ac3aea`). |
| I8 | En la prueba de equivalencia de `dnp`, mi ayudante indentó dos espacios de más en los bloques literales. | Era un error de la prueba, no de la función. Corregido: resultado idéntico. |
| I9 | El sistema de permisos de Claude Code bloqueó descargar la base con el perfil de producción y consultar ECR de la cuenta central. | No se eludió: se dieron los comandos al usuario, que los ejecutó. |
| I10 | Mi análisis inicial señaló el `.env` versionado en el repo de infra como un riesgo. | El usuario aclaró que es práctica del equipo (H11). Se ajustó el análisis, la guía y la documentación. |

## 8.2 Pendientes

### Publicación

- [ ] **Push de `aiForms-app`**: `main`, `develop` y el tag `1.3.1` (hoy `1.3.1` solo está en local).
- [ ] **Push de `HoundocDeploymentCDK`** (`main` y `develop`). No se verificó si un push dispara algún pipeline.
- [ ] **Push de `HoundocDocs`** (publica el sitio de documentación).
- [ ] Hacer commit de esta carpeta `docs/` y del cambio en `.dockerignore` (no se hizo).

### Verificación en devs (`bnd`)

- [ ] Probar **a mano**: login con Keycloak, acceso del admin, y que los formularios y entrevistas existentes sigan ahí.
- [ ] Pasar de `1.3.0-dev.1` a la versión estable cuando la imagen esté publicada. Hay que revisar si va en otro `ecrRepoUri`.
- [ ] Probar el `CMD` de la imagen **1.3.1** con un `config.yml` parcial real.

### Seguridad

- [ ] **Rotar `DB_PASSWORD` y el secreto de Keycloak de devs** (siguen en el historial de git de infra; el primero además se vio parcialmente, ver I1). `SECRET_KEY` no se puede rotar sin perder datos cifrados.
- [ ] Revisar y limpiar los **logs de CodeBuild** de `bnd` `main` y `prv` `main`: sus `Dockerfile` hacen `cat config.yml` y las credenciales están en texto plano en CloudWatch.
- [ ] Revisar el **EFS** de cada cliente: los respaldos anteriores guardaron `config.yml` en texto plano, también en instantáneas o puntos de recuperación (por ejemplo, AWS Backup).
- [ ] Revisar el `config.yml` suelto de `aca` `main` (11 claves de credencial con valor).
- [ ] Revisar quién tiene acceso a los repos de infra donde estuvieron las credenciales.

### Consistencia de la documentación

- [ ] **Repositorio ECR de las versiones estables.** La guía de instalación (4.2) y la de `user-persistence` dicen `base-aiforms-prod-ecr`; los repos de infra y la carpeta de referencia usan `base-aiforms-ecr`. Confirmar cuál es y alinear las tres cosas.
- [ ] La estructura de 4.1 de la guía de instalación lista `appConfig.json` dentro de `AIForms/`, pero la carpeta de referencia solo trae cuatro archivos. Verificar.
- [ ] El paso 3 de la guía de instalación usa `[client]-[env]-aiforms` como namespace de `cdk_config.json`, pero el rol resultante se llamaría `…-aiforms-aiforms-task-role` y en 4.4 el `externalRole` es `[client]-[env]-aiforms-task-role`. Probablemente el namespace correcto es `[client]-[env]`.
- [x] Dirección de la página de versiones: confirmada como `https://products.houndoc.ai/`. Las tres guías la usan (la de actualización decía antes `product.houndoc.ai`).
- [ ] El HTML de [`html/`](html/) refleja el estado de `1.3.0`: no incluye `1.3.1` ni el análisis de los clientes.

- [ ] **`CROSS_SITE_DOMAINS` admite una sola dirección.** La plantilla tiene un único elemento de lista para esa variable, así que no se pueden configurar varios dominios con el `.env`; y esa propiedad no se puede poner en el `config.yml` parcial (es una de las 25 gestionadas). La guía de instalación decía "agrega todos los dominios", lo cual era incorrecto; ahora dice "un solo sitio". Decidir cómo soportar varios (por ejemplo, aceptar una lista separada por comas en `build_config.py`, o permitir esa propiedad en el parcial).

### Infraestructura

- [ ] `HoundocCDKResources` (`iam-stack.ts`): extender el rol de AIForms para darle permiso sobre los tres secretos al crearse. El mecanismo actual (un solo secreto `<namespace>-secret-aiforms-credentials`, consultado con un callback asíncrono durante la síntesis) puede ni siquiera aplicarse. Con eso, el paso manual de IAM desaparece de la guía.
- [ ] Confirmar que la tarea de cada cliente llega a Secrets Manager (NAT, IP pública o endpoint de VPC).

### Por cliente

- [ ] `bnd` `main`, `prv` `main`: aplicar la guía.
- [ ] `cju` `main`: aplicar la guía y pasar su parche de `dispatch` a un `config.yml` parcial.
- [ ] `aca` `main`/`develop`: ver [05-repos-infra-clientes.md](05-repos-infra-clientes.md#54-el-caso-de-aca-alcaldía-de-cali).
- [ ] `sed` `main`: aplicar la guía (copias propias).
- [ ] `dnp` `pocs`/`test`: sin urgencia, pero siguen con credenciales en texto plano.
- [ ] `pon`, `spd`, `nuv`, `bnd` `demo`, `sed` `test`: primero la guía de v1.2.
- [ ] `cnjsa`: no aplica (otra imagen).

## 8.3 Riesgos conocidos

| Riesgo | Mitigación |
|---|---|
| El contenedor necesita Secrets Manager en **cada arranque**; si no hay red o permiso, no arranca | Es a propósito (falla cerrado). La guía incluye una comprobación de red y una tabla de errores. El servicio rodante de ECS mantiene la tarea vieja hasta que la nueva esté sana (no se verificó la configuración de despliegue de cada cliente). |
| `config.yml` existe dentro del contenedor **en ejecución** (docassemble lo necesita) | Permisos 600, dueño `www-data`, fuera de toda imagen. Limitar ECS Exec por IAM. |
| Una migración a medias (por ejemplo, solo el `.env` nuevo con el `Dockerfile` viejo) | La guía exige los cambios juntos en un solo commit, y `build_config.py` falla si faltan los valores. |
| `secret_key` distinta de la anterior | Invalida sesiones y puede dejar ilegibles datos cifrados. La guía lo marca como no rotable. |
| Las copias propias de `build_config.py` en infra pisan las de la imagen | La guía las manda borrar y la comprobación final lo verifica. |
| Una plantilla propia en infra que el `Dockerfile` sigue copiando, con sintaxis de placeholder que el script no entiende | **Riesgo aceptado** (D29). Con `{ { VAR } }` o comillas alrededor de los secretos el contenedor no arranca (falla visible); con `${VAR}` (por ejemplo `sed`) **arranca con texto literal y sin aviso**, incluida la `secretkey`. La guía manda borrar la plantilla y el paso 6.6 lo comprueba; solo ocurre si no se sigue la guía. |
