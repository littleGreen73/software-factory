# factory-piloto · Software Factory local

Pipeline repetible y auditable: **tarea → spec → build (TDD) → review → tests → merge/PR**.
Sin n8n por ahora: `engine/scripts/run.ps1` orquesta el bucle y ejecuta los agentes con **`claude -p`** (login OAuth). `engine/workflows/factory.json` queda listo para n8n cuando se pueda instalar.

- `vault/` · bóveda Obsidian (brain): plantilla basada en Criba-vault, sin datos de ningún proyecto. Copiar para cada proyecto nuevo.
- `engine/` · n8n, `scripts/factory.ps1` (una etapa por llamada), `workflows/factory.json`, `config.psd1`.
- `target/` · repo git del proyecto objetivo (aquí, un ejemplo con `node --test`). No se versiona en este repo.

## Puesta en marcha
```
claude login                                   # una vez, OAuth
powershell -File engine/scripts/run.ps1 -Max 1 # procesa 1 tarea de la cola
```
Deja una tarea en `vault/03_Arquitectura_y_Codigo/tasks/pending/` (ver `_plantilla.md`).

## Reglas
Máx. 3 vueltas builder↔reviewer (`config.psd1`). Riesgo bajo → merge local; alto → rama `factory/<id>` para PR con revisión humana. Si se agotan las vueltas: nota en `vault/revisar/`.
n8n: `npm install n8n` falla con npm 12 (`EALLOWREMOTE`, dependencia `xlsx` desde cdn.sheetjs.com); pendiente de decidir (--allow-remote o Docker).
