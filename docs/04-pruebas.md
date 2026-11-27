# 4. Pruebas y resultados

## 4.1 `build_config.py` sin AWS

Script: [`pruebas/test_config_overrides.py`](pruebas/test_config_overrides.py) (29 casos, todos pasan). Se ejecuta con valores de prueba, sin llamar a AWS.

| Grupo | Qué comprueba |
|---|---|
| Equivalencia | Sin el archivo parcial, la salida es **idéntica byte a byte** a la de 1.3.0. Archivo vacío o solo con comentarios: igual. |
| Claves gestionadas | Las 25 propiedades deducidas de la plantilla coinciden con las esperadas. |
| Archivo parcial válido | Se aplican las propiedades nuevas, se reemplazan las existentes, la fusión de grupos conserva el resto, las variables y los secretos quedan intactos, permisos 600, el log lista nombres y no valores. |
| Errores | Rechaza `db.password`, `secretkey`, `oauth.keycloak.secret`, `url root`, `cross site domains`, un padre reemplazado (`db: null`, `oauth: x`) y un `config.yml` completo heredado. Rechaza YAML inválido y raíz que no es un objeto. En todos: código 1, no se escribe `config.yml`, el mensaje no muestra valores. |
| Casos límite | Listas que reemplazan, `null`, caracteres especiales (`:` `#` comillas), Unicode, bloques literales, `CONFIG_OVERRIDES` con ruta propia. |

## 4.2 Con secretos reales de prueba (cuenta de devs)

Para 1.3.0 se crearon tres secretos de prueba con valores ficticios (después borrados, ver [07](07-recursos-y-cambios-externos.md)):

- Sin secretos: termina con código 1, lista las cinco claves que faltan y **no crea** `config.yml`.
- Con secretos: YAML válido, los cinco valores coinciden, permisos 600. Una contraseña con `:` `#` `"` `'` se escribe bien.
- Falta una clave en un secreto, o el ARN no existe: el error nombra el concepto o `ResourceNotFoundException`, nunca el valor.
- La salida de consola no contiene ningún valor de secreto.
- Un ARN **sin el sufijo aleatorio** funciona con `GetSecretValue` (se usa así en el `.env` de `bnd`).
- La validación del YAML detectó un error que ya existía: el valor por defecto `*` de `CROSS_SITE_DOMAINS`.

## 4.3 Con la imagen real

La imagen base `docassemble-os` se descargó con el perfil de la cuenta central de ECR (lo ejecutó el usuario; el login se cerró después). Se construyó la imagen completa de AIForms con un `.env` y un `docker-config/` señuelo en el contexto.

| Comprobación | Resultado |
|---|---|
| `docker build` con el `Dockerfile` real | Exit 0. `boto3 1.42.17` convive con los paquetes apt. |
| `docker inspect` y `docker history --no-trunc` | Sin secretos ni señuelos; solo los `ENV` originales, vacíos. |
| Capas (`docker save`) | La capa del `COPY` (2910 archivos) no tiene `.env`, `docker-config/` ni `config.yml`. **Se revisó listando archivos de cada capa**: un `grep` sobre las capas comprimidas no prueba nada. |
| Imagen sin ejecutar | No contiene `config.yml` (solo `config.yml.dist`). |
| Python del sistema de la imagen | `boto3` y `PyYAML` disponibles (Python 3.12.3). |
| Arranque con un `supervisord` de prueba | `config.yml` queda `www-data:www-data` con permisos 600; `www-data` lo lee con `read_config`; el respaldo viejo desaparece; no queda copia en `/tmp`; sin `/tmp/.env` arranca directo. |
| `env`, `/proc/1/environ`, `docker inspect` del contenedor | Ningún valor de secreto aparece. |
| Contenedor **sin credenciales AWS** | Falla con `NoCredentialsError` y no genera `config.yml` (lo que vería quien solo baje la imagen). |

## 4.4 Despliegue real en `bnd` devs

| Evidencia | Resultado |
|---|---|
| Primer intento del pipeline | Falló en `PRE_BUILD`: `manifest unknown` para `base-aiforms-ecr:1.3.0-dev.1`. La imagen estaba en `base-aiforms-dev-ecr`. Se corrigió `ecrRepoUri` (commit `6ac3aea`). |
| Servicio ECS | Despliegue `COMPLETED`, 1 tarea corriendo, 0 fallidas, estado estable. |
| Tarea | `RUNNING`, imagen `bnd-devs-aiforms-ecr:6ac3aea`, target group `healthy`. |
| Definición de la tarea | Sin secretos; solo `CACHE_ENDPOINT` y `CACHE_ENDPOINT_PORT`. |
| Log del contenedor | `aiforms-start`, `db: 2 claves`, `keycloak: 1 clave`, `app: 2 claves`, `config.yml generado … (dueño: www-data)`; luego `uwsgi`, `celery` y `websockets` en `RUNNING`, sin errores. Sin avisos de restauración del respaldo. |
| `https://forms.devs.ia.blend360.com` | HTTP 200. |
| Red de la tarea hacia Secrets Manager | Las tareas no tienen IP pública (`assignPublicIp: DISABLED`) y corren en subredes privadas. La subred tiene una ruta `0.0.0.0/0` hacia un **NAT gateway**; no hay endpoint de VPC para Secrets Manager. Por eso la lectura de los secretos funciona. |
| **No verificado por mí** | Inicio de sesión con Keycloak, acceso del admin y que los formularios existentes sigan ahí (debería, porque la base y la `secret_key` son las mismas). |

### Equivalencia de configuración

Con el script antiguo y el `.env` anterior se generó un `config.yml`; con el nuevo y los secretos de devs, otro. Al compararlos por claves: **ninguna clave con valor distinto**. Los secretos se crearon con un script que no imprime valores y comprueba que lo guardado coincide con el `.env` de origen.

## 4.5 Permiso IAM

La simulación (`iam simulate-principal-policy`) del rol `bnd-devs-aiforms-task-role` da `allowed` para `GetSecretValue` sobre los tres secretos y `implicitDeny` para cualquier otro secreto de la cuenta.

## 4.6 Equivalencia con los parches de los clientes (1.3.1)

Comparando el YAML final, no el texto:

| Cliente | Parche original | Con el `config.yml` parcial |
|---|---|---|
| `cju` | `configure_forms.py` (registra el formulario en `dispatch`) | **Idéntico** |
| `dnp` | `configure_login.py` (login, y HTML, CSS y JS como bloques literales) | **Idéntico** (parcial de 129 líneas) |
| `pon` | Plantilla propia con `auto login`, `password login`, `session lifetime` y texto del botón | Igual **salvo** la base de datos (su plantilla la fija con la base interna y valores por defecto), claves `ssl` en `null` e `initial dict` |

Una primera comparación de `dnp` falló por un error de mi ayudante (dos espacios de más al construir los bloques literales), no de la función; se corrigió y el resultado quedó idéntico.

## 4.7 Documentación

- El script de la guía para crear secretos se probó con un `.env` de prueba: crea, es idempotente, aborta sin crear nada si falta una variable y genera una política IAM válida (`accessanalyzer validate-policy`: sin hallazgos). Se repitió **sin `--profile`**, solo con credenciales de la terminal.
- El script de la guía es idéntico al probado (se verificó por diff).
- Las líneas de log y el mensaje de error que cita la documentación se compararon con la salida real.
- `npm run build` de `HoundocDocs`: exit 0.

## 4.8 Qué no se probó

- El arranque completo con la imagen real **1.3.1** y su `config.yml` parcial (se probó la lógica y los scripts, no el `CMD` en la imagen).
- La integración con una tarea real de un cliente con `config.yml` parcial.
- La salida de red hacia Secrets Manager en la VPC de cada cliente (en `bnd` devs se verificó: NAT gateway, sin IP pública).
