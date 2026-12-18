# Guía: actualizar AIForms de 1.3.1 a 1.4.0

Para quien despliega AIForms desde un repositorio de infraestructura y hoy está en la `1.3.1`. La guía no supone cuántas réplicas tienes, en qué ambiente estás ni quién es el cliente (al final hay un [ejemplo real](#ejemplo-el-ambiente-bnd-devs)): donde un nombre de archivo o un valor depende de tu proyecto, se indica como ejemplo y se pide adaptarlo. En particular, rutas como `AIForms/AIForms/.env` o `version_config.json` son las de un repositorio concreto: usa los archivos equivalentes del tuyo.

> Esta guía describe nombres de variables, archivos y comandos. **No contiene credenciales, identificadores de cuenta ni direcciones completas.** Donde hace falta uno, aparece entre `<...>`.

## En una página

| | |
|---|---|
| **Qué trae** | `1.4.0` reúne todo lo siguiente, sin código nuevo respecto a la `1.3.4`. `1.3.2`: Redis compartido entre réplicas (`REDIS_URL`). `1.3.3`: los trabajos programados (cron) corren en una sola réplica. `1.3.4`: las réplicas que no ejecutan el cron no gastan memoria. |
| **Qué hacer** | Dos cambios en el repositorio de infraestructura: subir el tag de la imagen y añadir `REDIS_URL` al `.env`. Se hacen **siempre**, tengas una o varias réplicas. |
| **A mano** | Activar el *stickiness* del target group del balanceador. El repositorio de infraestructura no lo configura (ver [Stickiness del balanceador](#stickiness-del-balanceador-a-mano)). |
| **Health check** | La **ruta** (`/health_check?ready=1`) se configura en el repositorio de infraestructura (si tu repositorio lo permite; paso 5). El resto (puerto del tráfico, umbrales 2 y 10, timeout 30 s, intervalo 90 s y **código de éxito `200`**) se fija a mano en la consola (ver [Health check del target group](#health-check-del-target-group)). |
| **Por qué siempre** | Con `REDIS_URL`, sesiones, claves de API y resultados de tareas sobreviven al reemplazo de una tarea (por ejemplo, en cada despliegue), aunque solo haya una réplica. Sin ella, cada contenedor guarda todo en su Redis local y lo pierde al reemplazarse. |
| **Ventana** | Cada tarea nueva tarda unos 10 minutos en estar sana. Con N réplicas y el reemplazo de una en una, el despliegue completo tarda del orden de N × 10 minutos (con varias tareas a la vez, menos). |
| **Se pierde** | Lo que estaba solo en el Redis local de cada réplica (ver [qué no se migra](#qué-no-se-migra)). Las respuestas de las interviews **no**: están en PostgreSQL. |

## Qué cambió en cada versión

| Versión | Cambio | Qué necesitas hacer |
|---|---|---|
| **1.3.2** | Nueva variable `REDIS_URL`. Con ella, sesiones, claves de API, resultados de tareas en segundo plano y variables globales se guardan en un Redis compartido y no en el local de cada tarea. La plantilla de `config.yml` pasa a `redis: {{REDIS_URL\|null}}`. | Añadir `REDIS_URL` al `.env` (paso 2 de esta guía). |
| **1.3.3** | Con Redis compartido, cada trabajo programado toma un candado (`da:cronlock:<nombre>`, `SET NX EX`) y solo una réplica lo ejecuta por periodo. Aplica a las tareas `cron_*` de las interviews, la limpieza de interviews viejas y usuarios inactivos, la limpieza de sesiones y los respaldos diarios. Con Redis compartido ya no se copia el `dump.rdb` local. | Nada: no hay variables nuevas. |
| **1.3.4** | El candado se pide **antes** de cargar la aplicación. Las réplicas que pierden salen enseguida. Medido con 9 procesos a la vez en un contenedor de 4 GB: pico de memoria de 3.820 a 775 MiB y de 56 s a 10 a 13 s. | Nada. |
| **1.4.0** | Reúne los cambios de la `1.3.2` a la `1.3.4`. El código de la aplicación es el mismo que el de la `1.3.4`; se añade esta guía de actualización. | Subir el tag a `1.4.0` (paso 1). Quien ya esté en `1.3.4` no necesita nada más. |

Detalle en [`CHANGELOG.md`](../CHANGELOG.md).

## Orden de los pasos

Haz los cambios en este orden. **El push va casi al final, porque despliega.**

1. Cumple los [prerrequisitos](#prerrequisitos) (incluidos [cuenta y permisos](#herramientas-cuenta-y-permisos-para-los-pasos-manuales)) y consigue la URL del Redis ([cómo](#cómo-conseguir-la-url-del-redis)).
2. Cambios en el repositorio, en una rama local, **sin hacer push todavía** ([pasos 1 a 5](#pasos-en-el-repositorio-de-infraestructura)): versión de la imagen, `REDIS_URL`, `config.yml`, montaje de `/var/lib/redis` y ruta del health check.
3. A mano en AWS, **antes del push**: [stickiness](#stickiness-del-balanceador-a-mano) y [health check](#health-check-del-target-group) del target group.
4. [Publicar: commit y push](#publicar-commit-y-push). Esto despliega.
5. Espera el reemplazo de las tareas ([qué esperar](#qué-esperar-durante-el-despliegue)).
6. Vuelve a comprobar stickiness y health check, y [verifica que funciona](#cómo-verificar-que-funciona).

## Prerrequisitos

Marca cada punto antes de empezar con los pasos. Los detalles están debajo.

- [ ] **Redis:** hay un Redis alcanzable por las tareas de AIForms, y tienes su endpoint, puerto y si exige TLS ([detalle](#redis)).
- [ ] **Red:** el grupo de seguridad del Redis permite el puerto `6379` desde el de las tareas de ECS ([detalle](#redis)).
- [ ] **Imagen:** la versión nueva ya está publicada en el repositorio de imágenes que usa tu configuración ([detalle](#imagen)).
- [ ] **Repositorio de infraestructura:** puedes crear una rama, hacer commit y, cuando toque, push; y sabes qué rama despliega qué ambiente ([detalle](#repositorio-de-infraestructura)).
- [ ] **AWS:** tienes cuenta, región, sesión vigente y permisos para los pasos manuales, o quien los hace ([detalle](#herramientas-cuenta-y-permisos-para-los-pasos-manuales)).
- [ ] **Ventana:** sabes cuándo despliegas y has avisado a los usuarios de que tendrán que iniciar sesión otra vez ([detalle](#ventana-y-usuarios)).
- [ ] **Datos:** leíste [qué no se migra](#qué-no-se-migra).

### Redis

- **Un Redis alcanzable por las tareas de AIForms** (una o varias). Puede ser ElastiCache u otro Redis gestionado (el caso documentado y probado es ElastiCache). Necesitas:
  - El punto de enlace (endpoint) y el puerto, normalmente `6379`. Si no lo tienes, mira [cómo conseguir la URL del Redis](#cómo-conseguir-la-url-del-redis).
  - Si exige conexión cifrada (TLS), la URL debe empezar por `rediss://` (con dos `s`).
  - Que el grupo de seguridad del Redis permita el puerto `6379` **desde el grupo de seguridad de las tareas de ECS**. Si hay una regla abierta a `0.0.0.0/0`, revísala: no hace falta y expone el Redis.
- **Sin contraseña en el `.env`.** `REDIS_URL` no se trata como secreto en esta versión. Si tu Redis exige contraseña, no la pongas en la URL del repositorio. El caso probado es un Redis sin token de autenticación, dentro de la red privada.

### Imagen

La imagen nueva debe existir **antes del push**. Cada push al repositorio de infraestructura despliega, y si el tag no está publicado el build falla con `manifest unknown`. Comprueba el tag en el repositorio de imágenes que usa tu configuración (por ejemplo, `ecrRepoUri`).

### Repositorio de infraestructura

- Acceso para crear una rama, hacer commit y push (el push a la rama del ambiente **despliega**).
- Saber qué rama corresponde a qué ambiente, y revisar en qué rama estás antes de cambiar nada.
- Si tu organización exige revisión o permisos para el push, tenlos resueltos antes: no querrás dejar a medias un cambio que ya empezó a desplegar.

### Ventana y usuarios

- Cada tarea nueva tarda unos 10 minutos en estar sana: elige una hora en la que el reemplazo no moleste.
- Avisa a los usuarios: tendrán que iniciar sesión una vez más.
- Si el ambiente tiene apagado programado, despliega dentro del horario de encendido.

### Herramientas, cuenta y permisos para los pasos manuales

Los pasos de AWS de esta guía (consola o CLI) se hacen con una persona o rol que tenga acceso a la cuenta y región donde está el ambiente.

- **Cuenta y región:** las del ambiente que actualizas. Con la CLI, elige el perfil y la región explícitamente en cada sesión, para no actuar sobre otro ambiente por error:

  ```bash
  export AWS_PROFILE=<perfil-del-ambiente>
  export AWS_REGION=<región-del-ambiente>
  aws sts get-caller-identity --query Arn --output text   # confirma con qué identidad actúas
  ```

- **Sesión vigente:** si tu organización usa inicio de sesión por SSO, renueva la sesión antes de empezar; una sesión caducada hace que los comandos fallen o se queden esperando.
- **Versión de la CLI:** AWS CLI v2.

Permisos por tarea (nombres de las acciones de la API; los tomé de los comandos de la guía y **no los probé como política de IAM**, así que ajústalos a las convenciones de tu organización):

| Tarea | Comando de la guía | Acciones necesarias |
|---|---|---|
| Consultar el endpoint del Redis | `aws elasticache describe-replication-groups` | `elasticache:DescribeReplicationGroups` |
| Ver target group, stickiness y salud | `aws elbv2 describe-target-groups`, `describe-target-group-attributes` | `elasticloadbalancing:DescribeTargetGroups`, `elasticloadbalancing:DescribeTargetGroupAttributes` |
| Activar stickiness | `aws elbv2 modify-target-group-attributes` | `elasticloadbalancing:ModifyTargetGroupAttributes` |
| Ajustar el health check | `aws elbv2 modify-target-group` | `elasticloadbalancing:ModifyTargetGroup` |
| Ajustar el número de tareas | `aws ecs update-service` | `ecs:UpdateService` (y `ecs:DescribeServices` para consultarlo) |
| Probar el reemplazo de una tarea | `aws ecs stop-task` | `ecs:StopTask` |

Notas:
- Las consultas (`describe-*`) son de solo lectura. Los comandos `modify-*`, `update-service` y `stop-task` **cambian el ambiente**: en producción, hazlos con la persona o el rol autorizado.
- Si no tienes permisos para modificar, pide el cambio a quien administre el balanceador, con los valores de las secciones de stickiness y health check.
- El push al repositorio de infraestructura no usa tus permisos de AWS: despliega el pipeline con los suyos.

## Cómo conseguir la URL del Redis

Hace falta el **endpoint primario** del grupo de replicación de ElastiCache (el de escritura, no el de lectura). Cada ambiente (y cada cliente) tiene el suyo.

**Opción 1: en el repositorio de infraestructura.** Si tu infraestructura ya conoce el Redis, el endpoint suele estar en el archivo de configuración de los componentes (por ejemplo, un `pipelinesConfig.json`), dentro de un bloque como este (los nombres pueden variar en tu proyecto):

```json
"elastiCache": {
  "clusterEndpoint": "master.<nombre-del-redis>.<id>.<region>.cache.amazonaws.com",
  "port": 6379,
  "securityGroupId": "sg-<id>"
}
```

Ahí también están el puerto y el grupo de seguridad del Redis (el que debe permitir el acceso desde las tareas).

**Opción 2: con la CLI de AWS.**

```bash
# Ver los grupos que existen
aws elasticache describe-replication-groups --query 'ReplicationGroups[].ReplicationGroupId' --output text

# Endpoint primario y puerto de uno
aws elasticache describe-replication-groups \
  --replication-group-id <nombre-del-grupo> \
  --query 'ReplicationGroups[0].NodeGroups[0].PrimaryEndpoint.[Address,Port]' \
  --output text

# ¿Exige TLS?
aws elasticache describe-replication-groups \
  --replication-group-id <nombre-del-grupo> \
  --query 'ReplicationGroups[0].[TransitEncryptionEnabled,AuthTokenEnabled]' --output text
```

**Opción 3: en la consola de AWS.** ElastiCache → Redis OSS caches → el grupo → pestaña *Cluster details* → *Primary endpoint*. Cópialo sin el `:6379`.

**Armar la URL:**

| Si el Redis… | URL |
|---|---|
| exige TLS (`TransitEncryptionEnabled` = `True`) | `rediss://<endpoint>:6379/0?ssl_cert_reqs=required` |
| no usa TLS | `redis://<endpoint>:6379/0` |

- `rediss` lleva **dos `s`**: es lo que indica conexión cifrada.
- `/0` es el número de base de datos; AIForms usa también la `1` y la `2`.
- Si `AuthTokenEnabled` es `True`, el Redis exige contraseña y esta versión no la maneja como secreto (ver [Prerrequisitos](#redis)). No la pongas en el `.env`.

## Qué no se migra

El Redis compartido empieza **vacío**. Lo que estaba solo en el Redis local de cada tarea no se copia:

| Dato | Efecto |
|---|---|
| Sesiones de usuario | Cada usuario vuelve a iniciar sesión una vez. Sus respuestas de interviews siguen intactas. |
| Claves de API | Hay que regenerarlas. Antes de actualizar, anota quién las usa (página `manage_api`). |
| Enlaces con GitHub, Google Drive y OneDrive | Hay que volver a conectarlos. |
| Variables globales de interviews (`da:daglobal:*`) y proyecto del Playground | Se pierden, salvo que las interviews las vuelvan a calcular. |
| Contadores de intentos fallidos de inicio de sesión | Se reinician (sin consecuencia). |
| Resultados de tareas en segundo plano en curso | Las tareas que estén ejecutándose cuando se reemplace su tarea se pierden. Despliega fuera de horas de uso. |

Lo que **sí** se conserva: respuestas y estado de las interviews (PostgreSQL), archivos subidos (volumen compartido) y la configuración.

## Pasos en el repositorio de infraestructura

Todos los cambios van a una rama local. **El push a la rama del ambiente despliega**, así que aquí todavía no se hace: el commit y el push están en [Publicar](#publicar-commit-y-push), después de los pasos manuales de AWS.

### 1. Subir la versión

En `AIForms/AIForms/version_config.json`:

```json
"ecrRepoTag": "1.4.0"
```

Comprueba también que el repositorio de imágenes que usa tu configuración (por ejemplo, `ecrRepoUri`) es aquel donde está publicada esa imagen.

### 2. Configurar `REDIS_URL` (siempre)

En `AIForms/AIForms/.env` añade una línea (sin credenciales):

```
REDIS_URL=rediss://<endpoint-del-redis>:6379/0?ssl_cert_reqs=required
```

- El endpoint se consigue como se explica en [Cómo conseguir la URL del Redis](#cómo-conseguir-la-url-del-redis).
- `rediss://` si el Redis exige TLS; `redis://` si no.
- `/0` es el número de base de datos. AIForms usa también `1` y `2` (sesiones y usuarios) a partir de ese número.
- `ssl_cert_reqs=required` es necesario para que Celery acepte la conexión cifrada.

Pon esta línea **siempre**, aunque hoy tengas una sola réplica: así los datos viven fuera de la tarea y un reemplazo no los pierde. Sin la línea, AIForms usa el Redis local de cada contenedor (el comportamiento de la `1.3.1`), que es lo que esta actualización busca evitar.

### 3. No poner `redis` en el `config.yml` parcial

Si tu repositorio tiene un `AIForms/AIForms/config.yml` parcial, **no incluyas la clave `redis`**: ahora la controla `REDIS_URL`. Si la pones, la aplicación se niega a arrancar y dice cuál es el conflicto. Es el mismo mecanismo que protege las demás claves controladas por variables.

### 4. Quitar el montaje de `/var/lib/redis` (recomendado)

En `1.3.1` el Redis local de cada tarea guardaba su `dump.rdb` en un volumen compartido, y varias tareas escribían el mismo archivo. Con Redis compartido ese volumen deja de tener sentido. En la configuración de volúmenes del componente (por ejemplo, en tu `pipelinesConfig.json`) quita el montaje de `/var/lib/redis` (el punto de acceso y su ruta en el contenedor) y deja los demás (por ejemplo `/usr/share/docassemble/files`). El punto de acceso en sí puede seguir existiendo en el sistema de archivos; no hace falta borrarlo. No toques el bloque `elastiCache` si ya existe: solo informa el endpoint y el grupo de seguridad.

Dejarlo no rompe nada, pero mantiene el problema de varios procesos escribiendo el mismo archivo.

### 5. Ruta del health check

La ruta del health check debe ser `/health_check?ready=1`. Si tu repositorio la define (en el ejemplo, `healthCheckPath` dentro de `taskConfig` del componente `AIForms`, en un `appConfig.json`), ponla ahí:

```json
"taskConfig": {
  "containerPort": 80,
  "healthCheckPath": "/health_check?ready=1",
  "isPublic": true
}
```

- Revisa qué valor tiene hoy tu repositorio. Si dice `/` u otra ruta, pero el target group ya usa `/health_check?ready=1` por haberlo cambiado a mano, el repositorio y lo desplegado no coinciden, y al recrear el target group volvería la ruta del repositorio. Hazlos coincidir.
- Si tu repositorio tiene varios archivos con un `healthCheckPath` (por ejemplo uno generado por un bot de despliegue), cambia el que se edita a mano, no el generado.
- Si tu repositorio no permite definir la ruta, se fija solo en la consola (ver [Health check del target group](#health-check-del-target-group)).
- El código de éxito no va aquí: ver esa misma sección.

## Stickiness del balanceador (a mano)

El *stickiness* hace que el balanceador (ALB) envíe a un mismo usuario siempre a la misma réplica, mediante una cookie. **El repositorio de infraestructura no permite configurarlo hoy**, así que se activa a mano en el target group de AIForms. Hazlo **antes del push** y compruébalo de nuevo después de cada despliegue.

Por qué activarlo, aunque las sesiones ya estén en el Redis compartido:
- Con `REDIS_URL` las sesiones, las claves de API y los resultados de tareas **no dependen** de la réplica (probado sin la cookie del balanceador). El stickiness ya no es lo que mantiene la sesión.
- Sigue siendo recomendable porque las conexiones de websockets y las interviews que mantienen estado en la réplica funcionan mejor si el usuario no salta de una a otra. Los websockets con varias réplicas **no se han probado** sin stickiness.

**Con la CLI de AWS:**

```bash
# Encontrar el target group
aws elbv2 describe-target-groups --names <nombre-del-target-group> --query 'TargetGroups[0].TargetGroupArn' --output text

# Activarlo (cookie del balanceador, 24 horas)
aws elbv2 modify-target-group-attributes \
  --target-group-arn <arn-del-target-group> \
  --attributes Key=stickiness.enabled,Value=true \
               Key=stickiness.type,Value=lb_cookie \
               Key=stickiness.lb_cookie.duration_seconds,Value=86400

# Comprobarlo
aws elbv2 describe-target-group-attributes --target-group-arn <arn-del-target-group> \
  --query 'Attributes[?starts_with(Key,`stickiness`)].[Key,Value]' --output text
```

**En la consola de AWS:** EC2 → Target Groups → el grupo de AIForms → pestaña *Attributes* → *Edit* → activar *Stickiness* → tipo *Load balancer generated cookie* → duración (por ejemplo, 1 día) → *Save changes*.

Notas:
- 24 horas es un valor de ejemplo. Ajústalo a la vida de sesión que tengas configurada.
- Como se hace fuera del repositorio, un despliegue que recree el target group puede dejarlo en su valor por defecto (desactivado). **Compruébalo después de cada despliegue**, sobre todo si cambias la infraestructura del balanceador.

## Health check del target group

El balanceador decide si una réplica puede recibir tráfico con su *health check*. Déjalo configurado **antes del push**, para que las tareas nuevas se evalúen con la ruta y el código correctos desde el primer momento. El target group de AIForms debe quedar así (pantalla *Edit health check settings* de la consola):

| Ajuste en la consola | Valor | Dónde se configura |
|---|---|---|
| Health check protocol | `HTTP` | A mano |
| **Health check path** | **`/health_check?ready=1`** | **En el repositorio** (si tu repo lo permite; paso 5) |
| Health check port | **Traffic port** (no *Override*) | A mano |
| Healthy threshold | `2` | A mano |
| Unhealthy threshold | `10` | A mano |
| Timeout | `30` segundos | A mano |
| Interval | `90` segundos | A mano |
| **Success codes** | **`200`** (solo `200`) | **A mano** |

Lo único que controla el repositorio es la ruta. El resto se fija en la consola y hay que comprobarlo después de cada despliegue, porque un despliegue que recree el target group puede devolverlo a los valores por defecto.

**La ruta.** Usa exactamente `/health_check?ready=1`. Si pones una ruta que no existe, responderá `404`, el balanceador marcará todas las réplicas como no sanas y ECS acabará reemplazándolas una y otra vez. Con otras rutas que sí existen (por ejemplo `/` o `/health_check` sin `?ready=1`) no comprobé qué responden mientras la aplicación aún arranca, así que no las uses.

**El código de éxito: solo `200`.** Pon `200` y no un rango (como `200-399`): así una redirección o un error dejan de contar como "sano".

**En la consola de AWS:** EC2 → Target Groups → el grupo de AIForms → pestaña *Health checks* → *Edit* → protocolo `HTTP` y ruta `/health_check?ready=1`; despliega *Advanced health check settings* y deja *Traffic port*, umbral sano `2`, umbral no sano `10`, timeout `30`, interval `90` y *Success codes* `200` → *Save changes*.

**Con la CLI de AWS:**

```bash
# Ver cómo está ahora
aws elbv2 describe-target-groups --target-group-arns <arn-del-target-group> \
  --query 'TargetGroups[0].[HealthCheckProtocol,HealthCheckPort,HealthCheckPath,Matcher.HttpCode,HealthCheckIntervalSeconds,HealthCheckTimeoutSeconds,HealthyThresholdCount,UnhealthyThresholdCount]' \
  --output text

# Dejarlo con los valores de esta guía
aws elbv2 modify-target-group --target-group-arn <arn-del-target-group> \
  --health-check-protocol HTTP \
  --health-check-port traffic-port \
  --health-check-path '/health_check?ready=1' \
  --matcher HttpCode=200 \
  --health-check-interval-seconds 90 \
  --health-check-timeout-seconds 30 \
  --healthy-threshold-count 2 \
  --unhealthy-threshold-count 10
```

Qué implican estos valores:
- Una tarea nueva tarda unos 10 minutos en responder `200`; hasta entonces el balanceador no le manda tráfico.
- Una réplica que deja de responder tarda unos **15 minutos** en marcarse como no sana (10 fallos × 90 s). Si prefieres detectarlo antes, baja el intervalo o el umbral de no sano, pero un intervalo muy corto puede marcar como no sana a una réplica que solo está ocupada.

## Publicar: commit y push

Solo cuando los pasos anteriores estén listos (incluidos el stickiness y el health check del target group).

```bash
git checkout -b feat/aiforms-1.4.0
git add AIForms/AIForms/.env AIForms/AIForms/version_config.json <archivos-de-configuración-de-infra>   # solo si cambiaste volúmenes o el healthCheckPath
git commit -m "feat: update AIForms to 1.4.0 with shared Redis"
# Fusionar a la rama del ambiente y hacer push (esto despliega)
```

Después del despliegue, vuelve a comprobar el stickiness y el health check: si el despliegue recreó el target group, pudo devolverlos a los valores por defecto.

## Qué esperar durante el despliegue

- ECS reemplaza las tareas poco a poco (mínimo 100 %, máximo 200 %). Cada tarea nueva tarda unos **10 minutos** en pasar el health check.
- El despliegue puede dejar el servicio con el número de tareas que dice el repositorio (`initialTasks`), aunque el autoscaling tenga otro valor. Comprueba `desiredCount` y, si hace falta, ajústalo o alinea el repositorio.
- Si tu ambiente tiene apagado programado (por ejemplo, de noche o los fines de semana), despliega dentro del horario de encendido. Un cron diario puede no ejecutarse nunca si el ambiente está apagado a su hora.

## Cómo verificar que funciona

Las pruebas que comparan réplicas (2, 3 y 4) solo tienen sentido con **al menos 2 réplicas sanas**. Si tienes una sola, haz las demás y sáltate esas.

1. **El health check usa la ruta correcta** (`/health_check?ready=1`) **y el código de éxito es `200`** (ver [Health check](#health-check-del-target-group)), y todos los targets aparecen `healthy`.
2. **El stickiness está activo** en el target group (los tres atributos `stickiness.*`; ver [Stickiness del balanceador](#stickiness-del-balanceador-a-mano)).
3. **El Redis compartido se usa.** El número de elementos del Redis (`CurrItems`) y de conexiones sube de 0 a unas decenas. Si sigue en 0, `REDIS_URL` no se aplicó.
4. **Una clave de API funciona en cualquier réplica.** Crea una clave de prueba (con un permiso limitado), haz 30 peticiones a `/api/user` repartidas entre réplicas (sin la cookie del balanceador) y espera 200 en todas. Con una clave falsa debe dar 403. Borra la clave al terminar.
5. **La sesión no depende de la réplica.** Con la sesión iniciada, 30 peticiones a `/user/profile` sin la cookie del balanceador deben responder con sesión en todas. Sin cookies deben redirigir al inicio de sesión.
6. **Reemplazar una tarea no cierra sesiones.** Detén una tarea (`aws ecs stop-task`), espera a que vuelva a haber el mismo número de tareas sanas que antes y comprueba que sigues con la sesión. Hazlo de una en una.
7. **Los trabajos programados corren una sola vez.** Ver la siguiente sección.
8. **Tareas en segundo plano y documentos.** Una interview que lance un `background_action` y genere un PDF y un DOCX debe mostrar el resultado al refrescar, vaya la petición a la réplica que vaya.

### Prueba del candado del cron (versión 1.3.3 o superior)

Crea una interview en el Playground con una tarea cron de tipo propio (así no se ejecuta ningún trabajo real) que anote en qué réplica corrió:

```yaml
metadata:
  title: Prueba candado cron
---
mandatory: True
code: |
  allow_cron = True
  registro = []
---
event: disparar
code: |
  import subprocess
  subprocess.Popen(['/bin/bash', '-c', 'source /usr/share/docassemble/local3.12/bin/activate && python -m docassemble.webapp.cron /usr/share/docassemble/config/config.yml -type cron_pruebalock'], stdout=open('/tmp/cronrun.log', 'a'), stderr=subprocess.STDOUT)
---
event: cron_pruebalock
code: |
  import socket
  import datetime
  registro.append(socket.gethostname() + ' ' + datetime.datetime.utcnow().strftime('%H:%M:%S'))
---
mandatory: True
question: Prueba candado cron
subquestion: |
  Entradas: ${ len(registro) }

  % for e in registro:
  * ${ e }
  % endfor

  [Disparar cron](${ url_action('disparar') })
event: pantalla_final
```

1. Abre la interview y pulsa "Disparar cron" **varias veces seguidas** (por ejemplo, un número mayor que tus réplicas, desde el navegador o con `fetch`).
2. Espera unos 60 segundos (el cron carga la aplicación) y recarga.
3. **Resultado esperado: 1 sola entrada.** En la `1.3.1` salía una entrada por cada disparo atendido por una réplica distinta. Con una sola réplica no se aprecia la diferencia: la prueba solo demuestra el candado con 2 o más.

Advertencias para no confundirte:
- El candado dura 1 hora para los tipos propios. Si repites la prueba antes, las ejecuciones se omiten y verás 0 entradas nuevas. Cambia el nombre del tipo (`cron_pruebalock2`) para empezar limpio.
- Para leer el resultado **con otra petición**, abre la sesión con su clave (`&session=<clave>`, la ves en la página de interviews). Sin ella, docassemble abre otra sesión vacía y verás 0 aunque haya entradas.
- No lances decenas de disparos a la vez en una sola réplica con la `1.3.3`: cada uno carga la aplicación completa antes de pedir el candado y puede agotar la memoria. Con la `1.3.4` ya no pasa.

## Límites conocidos

- **Redis de un solo nodo, sin copias.** Si falla o se reemplaza, vuelve vacío y se pierde lo de la tabla de arriba. Activa los snapshots diarios y, si el ambiente es crítico, evalúa una réplica con failover.
- **Si la réplica que ganó el candado se cae a mitad de un trabajo,** esa ejecución se pierde hasta el siguiente periodo.
- **Las tareas en segundo plano siguen siendo locales a cada réplica** (cada tarea tiene su propio RabbitMQ). Si la réplica que ejecuta una tarea se reemplaza, la tarea se pierde. El Redis compartido mejora dónde se guarda el **resultado**, no dónde se ejecuta.
- **No probado:** websockets con varias réplicas, carga alta, caída del Redis durante el uso, e instalación de paquetes de Python desde el Playground con varias réplicas.
- **Los scripts de cron horario y diario** (limpieza de sesiones y respaldos) se revisaron pero no se ejecutaron en un contenedor real.

## Ejemplo: el ambiente `bnd-devs`

Este es el ambiente donde se probó la actualización. Sirve de referencia, no de requisito: tus nombres y cantidades serán otros. Estado revisado el 18-dic-2026.

| Tema | En `bnd-devs` |
|---|---|
| Repositorio de infraestructura | `bnd-houndoc-infra`; la rama `develop` despliega el ambiente `devs` (cada push despliega) |
| Réplicas | 3 tareas de ECS (2 vCPU, 4 GB cada una). El repositorio dice `initialTasks: 1`, así que tras cada despliegue se subió a 3 a mano con `aws ecs update-service --desired-count 3` |
| Imágenes | Repositorio `base-aiforms-dev-ecr` (`ecrRepoUri`); tags `1.3.2`, `1.3.3` y `1.3.4` |
| Redis | ElastiCache, un solo nodo, Redis 7.1, con TLS y sin token. `REDIS_URL=rediss://<endpoint-primario>:6379/0?ssl_cert_reqs=required` en `AIForms/AIForms/.env` |
| Volúmenes EFS | Quedaron 2 montajes (`/usr/share/docassemble/backup` y `/usr/share/docassemble/files`); se quitó el de `/var/lib/redis`. Su punto de acceso sigue existiendo en el EFS, sin uso |
| Balanceador | `bnd-devs-aiforms-alb`, público, solo listener HTTPS 443 que reenvía al target group |
| Target group | `bnd-devs-aiforms-tg`, HTTP 80, tipo `ip` |
| Stickiness | Activado a mano: `lb_cookie`, 86400 s |
| Health check | Ruta `/health_check?ready=1`, traffic port, umbrales 2 y 10, timeout 30 s, intervalo 90 s, código `200`. La ruta se fijó a mano en el target group: el `appConfig.json` del repositorio sigue con `/` para AIForms |
| Apagado programado | Una función de ahorro de costos apaga ECS, EKS, EC2 y RDS de lunes a viernes a las 19:30 y 23:30 (hora de Bogotá) y los enciende a las 06:40 y 07:00; no enciende en fin de semana. Por eso el cron diario probablemente nunca corre en este ambiente y solo se probó el candado con interviews de prueba |
| Mantenimiento | Ventana de ElastiCache los miércoles a las 06:00 UTC; la de RDS, los miércoles a las 08:25 UTC |
| Resultado de las pruebas | Con 9 disparos a la vez: sin candado (`1.3.1`), una entrada por réplica que atendía; con la `1.3.4`, 1 sola entrada y 2 omisiones registradas |

Pendientes conocidos en ese ambiente: el Redis no tiene snapshots ni failover, el grupo de seguridad del Redis tenía una regla abierta a `0.0.0.0/0`, y el `healthCheckPath` del repositorio no coincide con lo desplegado.

## Referencias

- [`CHANGELOG.md`](../CHANGELOG.md): cambios por versión.
- [`html/informe-redis-compartido.html`](html/informe-redis-compartido.html): informe de la `1.3.2` (problemas, solución, arquitectura y pruebas).
- [`pruebas/test_cronlock.py`](pruebas/test_cronlock.py): pruebas del candado del cron.
- [`06-config-yml-parcial.md`](06-config-yml-parcial.md): qué claves no puede tener el `config.yml` parcial.
