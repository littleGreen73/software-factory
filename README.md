# factory-piloto · Software Factory local

Pipeline repetible y auditable: **tarea → spec → build (TDD) → review → tests → merge/PR**.
Orquesta **n8n** (local, npm) y ejecuta los agentes con **`claude -p`** (login OAuth).

- `vault/` · bóveda Obsidian (brain): plantilla basada en Criba-vault, sin datos de ningún proyecto. Copiar para cada proyecto nuevo.
- `engine/` · n8n, `scripts/factory.ps1` (una etapa por llamada), `workflows/factory.json`, `config.psd1`.
- `target/` · repo git del proyecto objetivo (aquí, un ejemplo con `node --test`). No se versiona en este repo.

## Puesta en marcha
```
claude login                 # una vez, OAuth
cd engine && npm install     # instala n8n
npm run n8n                  # http://localhost:5678 → importar workflows/factory.json
```
Deja una tarea en `vault/03_Arquitectura_y_Codigo/tasks/pending/` (ver `_plantilla.md`) y ejecuta el workflow.

## Reglas
Máx. 3 vueltas builder↔reviewer (`config.psd1`). Riesgo bajo → merge local; alto → rama `factory/<id>` para PR con revisión humana. Si se agotan las vueltas: nota en `vault/revisar/`.
Nota: n8n 2.x desactiva el nodo Execute Command por defecto; usar 1.x o `NODES_EXCLUDE=[]`.
