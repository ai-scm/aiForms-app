# HTML

| Archivo | Qué es |
|---|---|
| [`aiforms-mapa.html`](aiforms-mapa.html) | Explicación visual, en lenguaje sencillo, de cómo funciona AIForms, sus variables de entorno, las capas de configuración, los problemas encontrados y el sistema nuevo con los secretos. Es el mismo artifact publicado: `https://claude.ai/artifact/6fGSypRcCw1632ZiHrtNBs`. |
| [`informe-redis-compartido.html`](informe-redis-compartido.html) | Informe del 16 de diciembre de 2026 sobre la versión 1.3.2: por qué las 3 réplicas no compartían estado (un Redis por tarea), qué se cambió para usar el ElastiCache, la arquitectura antes y después, las 6 pruebas funcionales con sus resultados y lo que queda pendiente. No está publicado como artifact. |

Se abre directamente en el navegador. Es una sola página con estilos y diagramas incluidos, sin recursos externos salvo las fuentes de Google Fonts, y funciona en tema claro y oscuro.

## Qué refleja

El estado del **26 de noviembre de 2026**, al publicar `1.3.0`. Desde entonces ocurrió esto, que **no está** en el HTML (está en el resto de `docs/`):

- La **versión `1.3.1`** y el `config.yml` parcial ([06-config-yml-parcial.md](../06-config-yml-parcial.md)).
- El análisis de los repos de infra de los clientes ([05-repos-infra-clientes.md](../05-repos-infra-clientes.md)).
- La sección "Para desplegar" del HTML (secretos, permiso, imagen, push) ya está hecha en `bnd` devs; ver [07](../07-recursos-y-cambios-externos.md).

## Cambios respecto del publicado

- Se quitó la pista del secreto filtrado (los primeros caracteres de un secreto de Keycloak que estuvo commiteado) y el ID de la cuenta de AWS. El artifact publicado se actualizó (versión 3) con esa misma corrección, porque estaba compartido con personas de fuera de la organización. El secreto igualmente debe rotarse, porque sigue en el historial de git.
