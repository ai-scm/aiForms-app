# AIForms 1.3: secretos en AWS Secrets Manager y `config.yml` parcial

Documentación del trabajo hecho entre el 26 y el 27 de noviembre de 2026: qué se cambió, **por qué** se decidió así, cómo se probó, qué se encontró en los repositorios de infraestructura y qué queda pendiente.

> Esta carpeta describe nombres de recursos, comandos y resultados. **No contiene valores de credenciales.** Si encuentras alguno, es un error: bórralo y rota ese valor.

## En una página

| | |
|---|---|
| **Problema** | Las credenciales de AIForms (usuario y contraseña de la base, secreto de Keycloak, clave de la aplicación y contraseña del admin) estaban en el `.env` del repo de infra, y el `Dockerfile` de infra las convertía en un `config.yml` **dentro de la imagen desplegada**. Quien hiciera `docker pull` las leía. |
| **Solución 1.3.0** | Los cinco valores viven en **AWS Secrets Manager** (tres secretos por concepto). El contenedor los lee **al arrancar** con el rol de su tarea y genera el `config.yml` en ese momento. La imagen, el `.env`, la definición de la tarea y las variables de entorno no los contienen. |
| **Solución 1.3.1** | Cada repo de infra puede tener un `config.yml` **parcial** con sus ajustes propios (login, `dispatch`, sesión…), sin repetir lo que ya controlan las variables. |
| **Estado** | `1.3.0-dev.1` desplegada y funcionando en el ambiente de devs de `bnd`. `1.3.0` y `1.3.1` publicadas en local con git flow; `1.3.0` ya está en el remoto, **`1.3.1` no**. |

## Índice

1. [Contexto y hallazgos](01-contexto-y-hallazgos.md): cómo funcionaba antes y qué se descubrió al revisarlo.
2. [Decisiones y por qué](02-decisiones.md): cada decisión, la alternativa descartada y la razón.
3. [Implementación](03-implementacion.md): qué cambió en cada repositorio, archivo por archivo.
4. [Pruebas y resultados](04-pruebas.md): qué se probó, con qué resultado y cómo repetirlo.
5. [Repos de infra de los clientes](05-repos-infra-clientes.md): análisis de los 10 repos con AIForms y cómo les afecta. Incluye el caso de `aca`.
6. [`config.yml` parcial (1.3.1)](06-config-yml-parcial.md): diseño de la función.
7. [Recursos fuera del repo](07-recursos-y-cambios-externos.md): lo creado y borrado en AWS, repos clonados y configuración local.
8. [Incidentes, correcciones y pendientes](08-incidentes-y-pendientes.md): lo que salió mal, cómo se corrigió y qué falta.
9. [`html/`](html/): la explicación visual publicada como artifact.
10. [`pruebas/`](pruebas/): el script de pruebas de `build_config.py`.
11. [Guía: actualizar de 1.3.1 a 1.4.0](09-guia-actualizar-1.3.1-a-1.4.0.md): prerrequisitos, pasos, qué se pierde y cómo verificar (Redis compartido y candado del cron).

## Repositorios tocados

| Repo | Qué se hizo | Estado |
|---|---|---|
| `aiForms-app` (este) | Código, imagen, plantilla, README, changelog, versiones `1.3.0` y `1.3.1` | `1.3.0` publicada. `1.3.1` **solo en local** |
| `bnd-houndoc-infra` | `.env`, `Dockerfile` y `version_config.json` de `AIForms/AIForms` | Publicado en `develop` (por el usuario); desplegado en devs |
| `HoundocDeploymentCDK` | Componente de referencia `Components/AIForms` en `main` y `develop` | **Solo en local** |
| `HoundocDocs` | Guía de actualización, guía de instalación, guía de configuración | **Solo en local** |

Los hashes de commit y tags están en [03-implementacion.md](03-implementacion.md).
