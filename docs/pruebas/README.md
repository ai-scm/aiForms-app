# Pruebas de `build_config.py`

| Archivo | Qué es |
|---|---|
| [`test_config_overrides.py`](test_config_overrides.py) | 33 casos del `config.yml` parcial (1.3.1). Sin AWS. |
| [`test_cronlock.py`](test_cronlock.py) | 20 casos del candado del cron (1.3.3). Cliente simulado y, si hay Docker y el módulo `redis`, Redis real. |
| [`test.env`](test.env) | Valores **ficticios** que usan las pruebas. |

## Cómo ejecutarlas

Requiere Python 3, PyYAML y git, con el tag `1.3.0` disponible (el script lo usa como línea base):

```bash
pip install pyyaml
python3 docs/pruebas/test_config_overrides.py
```

Termina con código 0 si todos pasan, y con 1 si alguno falla. Trabaja en un directorio temporal y no modifica el repo.

## Qué comprueban

Ver [04-pruebas.md](../04-pruebas.md#41-build_configpy-sin-aws): equivalencia byte a byte con 1.3.0 cuando no hay archivo parcial, las 26 propiedades gestionadas (la 26.ª, `redis`, llegó en 1.3.2), aplicación del archivo parcial, errores (propiedades prohibidas, YAML inválido, raíz que no es un objeto) y casos límite.

## Lo que este script **no** cubre

- La lectura real de Secrets Manager (se probó aparte, con secretos de prueba de la cuenta de devs).
- El arranque en la imagen Docker (se probó con la imagen real de 1.3.0; ver [04-pruebas.md](../04-pruebas.md#43-con-la-imagen-real)).
- La equivalencia con los parches de `cju` y `dnp` (se hizo con sus scripts reales; ver [04-pruebas.md](../04-pruebas.md#46-equivalencia-con-los-parches-de-los-clientes-131)).
