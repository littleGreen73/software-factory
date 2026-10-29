# factory-piloto · Software Factory local

Pipeline repetible y auditable: **tarea → spec → build (TDD) → review → tests → merge/PR**.
Sin n8n por ahora: `engine/scripts/run.ps1` orquesta el bucle y ejecuta los agentes con **`claude -p`** (login OAuth). `engine/workflows/factory.json` queda listo para n8n cuando se pueda instalar.

- `engine/` · motor **compartido** por todos los proyectos: `scripts/` (`factory.ps1` por etapas, `run.ps1` bucle completo, `new-project.ps1`), `dashboard/` (estilo Apple, botón Actualizar) y `projects.json` (registro nombre → carpeta, no se versiona).
- `template/` · plantilla: `vault/` (bóveda sin datos de ningún proyecto) y `factory.psd1` (comando de tests, vueltas máx., rama base).
- Cada proyecto vive **fuera** de este repo, en `..actory-projects\<nombre>\`: `vault/` (su brain, bajo su NDA), `target/` (su repo de código), `work/` (worktrees), `.factory/` (estado y logs) y `factory.psd1`.

## Puesta en marcha
```
claude login                                                    # una vez, OAuth
engine\scripts
ew-project.ps1 -Name mi-proyecto [-TargetRepo <ruta o url>] [-TestCmd "npm test"]
powershell -File engine\scriptsun.ps1 -Project mi-proyecto -Max 1   # procesa 1 tarea de la cola
"Abrir dashboard.bat"                                           # http://127.0.0.1:5680
```
Deja una tarea en `<proyecto>ault_Arquitectura_y_Codigo	asks\pending\` (ver `_plantilla.md`). El proyecto `demo` ya incluye una tarea completada de ejemplo.

## Reglas
Máx. 3 vueltas builder↔reviewer (`config.psd1`). Riesgo bajo → merge local; alto → rama `factory/<id>` para PR con revisión humana. Si se agotan las vueltas: nota en `vault/revisar/`.
n8n: `npm install n8n` falla con npm 12 (`EALLOWREMOTE`, dependencia `xlsx` desde cdn.sheetjs.com); pendiente de decidir (--allow-remote o Docker).
