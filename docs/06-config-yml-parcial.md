# 6. `config.yml` parcial (AIForms 1.3.1)

## 6.1 Por qué

Con 1.3.0 el `config.yml` se genera siempre al arrancar, desde la plantilla de la imagen, el `.env` y los secretos. Varios clientes tienen ajustes que **no son variables** y que se perderían:

- `cju`: registra su formulario en `dispatch` con un script que parcha el `config.yml` al construir.
- `dnp`: `password login`, `auto login`, HTML/CSS/JS de la página de login, `dispatch`, acceso anónimo.
- `pon`: `auto login`, `password login`, `session lifetime` y el texto del botón de Keycloak.

La idea del usuario fue que cada infra pueda tener **su propio `config.yml` sin las propiedades que ya controlan las variables**. Es más intuitivo que scripts de arranque propios, y un único mecanismo declarativo cubre todos los casos observados.

## 6.2 Cómo funciona

- **En infra:** `AIForms/AIForms/config.yml`, parcial y opcional.
- **En la imagen:** el `Dockerfile` de infra lo copia a `/tmp/config.overrides.yml` con `COPY config.yml /tmp/config.overrides.yml`. El nombre distinto evita chocar con el `config.yml` final y con el `/tmp/config.yml` que escribían las copias viejas de `build_config.py`.
- **Ruta:** `CONFIG_OVERRIDES` (por defecto, `config.overrides.yml` junto al script).
- **Aplicación:** se combina **encima** del `config.yml` generado, antes de validar y escribir.

| El archivo contiene | Resultado |
|---|---|
| Una propiedad que no existe | Se agrega |
| Un valor simple | Reemplaza el generado |
| Una lista | Reemplaza la lista completa |
| Un grupo (por ejemplo `oauth`) | Se fusiona: lo que no se menciona queda como se generó |
| `null` | La propiedad queda en `null` |

Permisos 600 y dueño `www-data`, como siempre.

## 6.3 Propiedades prohibidas

Las que controlan las variables o los secretos: las que tienen un `{{…}}` en `config.template.yml`. Hoy son 25, **deducidas automáticamente** de la plantilla con `managed_keys()`:

`cross site domains`, `db/host`, `db/name`, `db/password`, `db/port`, `db/user`, `default admin account/email`, `default admin account/password`, `secretkey`, `url root` y 15 de `oauth/keycloak` (`authorization url`, `authorization_url`, `client id`, `client secret`, `client_id`, `client_secret`, `domain`, `id`, `key`, `realm`, `secret`, `token url`, `token_url`, `userinfo url`, `userinfo_url`).

Si el archivo contiene alguna, o reemplaza por un valor simple a un grupo que las contiene (`db: null`), el script termina con código 1, **no escribe** `config.yml` y el mensaje nombra la propiedad, nunca el valor:

```
[ERROR] config.overrides.yml contiene propiedades que ya se configuran con variables de entorno o secretos: db/password, secretkey. Quítalas del archivo.
```

Siguen permitidas las propiedades de Keycloak que no son variables (`display name`, `enable`, `scope`, `privilege_map`). Esto también detecta de inmediato un `config.yml` completo heredado y evita que las credenciales vuelvan al repo.

## 6.4 Funciones nuevas en `build_config.py`

| Función | Qué hace |
|---|---|
| `managed_keys(texto)` | Recorre la plantilla con una pila por indentación y devuelve las rutas con `{{`. Un elemento de lista cuenta para la propiedad que lo contiene. |
| `load_overrides(ruta)` | Devuelve `None` si no existe. Exige YAML válido y un objeto en la raíz. `PyYAML` solo es obligatorio si hay archivo. |
| `check_overrides(…)` | Rechaza rutas gestionadas y padres reemplazados por un valor simple. |
| `merge_overrides(base, extra)` | Fusión recursiva. |
| `apply_overrides(texto, extra)` | Carga el YAML generado, fusiona y lo vuelve a escribir (`allow_unicode`, sin ordenar claves, ancho 1000). |

Sin archivo, el texto renderizado no se toca: la salida es **idéntica byte a byte** a la de 1.3.0. Con archivo vacío o solo comentarios, también.

El log, con nombres y nunca valores:

```
[INFO] overrides: sin config.overrides.yml
[INFO] overrides: 4 propiedades de nivel superior desde config.overrides.yml: ['auto login', 'dispatch', 'password login', 'session lifetime']
```

## 6.5 Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Parchar la plantilla antes de renderizar | La plantilla no es YAML válido hasta renderizar; los scripts de los clientes fallan al leerla (probado). |
| Un `CMD` propio en cada infra que ejecute los parches | Duplica cuatro líneas de `aiforms-start.sh`, y se desincroniza si la base cambia. Quedó como camino alternativo, no documentado. |
| Ganchos posteriores a la generación (la imagen ejecuta lo que haya en una carpeta) | Más general, pero menos intuitivo. Se descartó porque el archivo declarativo cubre todos los casos observados. Podría agregarse si alguien necesita lógica arbitraria. |
| Parametrizar claves sueltas (`AUTO_LOGIN`, `SESSION_LIFETIME`…) | Una variable por clave no escala. |

## 6.6 Límites

- Solo claves del `config.yml`. No ejecuta lógica.
- Una clave que la plantilla ya fija se puede reemplazar (por ejemplo `timezone`), pero no quitar: `null` la deja en `null`.
- Los comentarios del archivo generado se pierden cuando hay archivo parcial, porque se reescribe con PyYAML. No tiene efecto funcional.
- No se probó el `CMD` completo con la imagen 1.3.1 (solo la lógica y los scripts reales de los clientes).
