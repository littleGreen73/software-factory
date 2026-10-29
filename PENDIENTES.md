# Pendientes de la Software Factory (MVP)

> Estado a 2026-10-29. Hecho: pipeline spec → build (TDD) → review (máx. 3 vueltas) → tests → cierre; filtro de riesgo (bajo = merge, alto = rama para revisión); brain en bóveda; motor compartido + plantilla + `new-project.ps1`; dashboard estilo Apple (`Abrir dashboard.bat`). `T-001` completada de punta a punta en el proyecto `demo`.

## Hecho: «Entrada y seguridad» (2026-10-29)
- `engine/scripts/import-issues.ps1`: issues abiertas con etiqueta `factory` → tareas (`riesgo:alto` → riesgo alto); solo lee de GitHub. Dry-run probado (`-WhatIf`); falta probarlo con issues reales.
- Agentes sin acceso a la bóveda (spec y principios van en el prompt); Bash limitado al comando de tests; denegaciones explícitas (push, merge, curl, etc.); avisos anti-inyección en los prompts.
- Guardia determinista en `review`: secreto en el diff → bloquea; `ProtectedPaths` → riesgo alto (PR humano).
- `engine/tests/guard.tests.ps1` (11 comprobaciones en verde) usa `FACTORY_AGENT_STUB` para no llamar a claude.
- Arreglado: ruta del worktree en `build` (`$Root` inexistente).
- Verificado con un agente real (T-002 en demo): builder y reviewer trabajan con los permisos acotados; tests en verde y merge.
- Corregida la codificación: lectura de ficheros como UTF-8 y entrada a claude en UTF-8 (antes `¡` llegaba como `??` al builder). Comprobado con puntos de código Unicode.

## Resto de huecos del MVP
3. **PR automático en riesgo alto**: hoy solo deja la rama `factory/<id>`. Hace falta remoto de GitHub y `gh pr create` (el remoto se gestiona en la sesión «Conexión con GitHub»).
4. **Recuperación de fallos**: comando `resume` y tiempo máximo por agente; hoy `state.json` queda a medias si un agente se cuelga o se agota la cuota.
5. **Coste y cuota**: medir el gasto de suscripción por tarea y mostrarlo en el dashboard.
6. **Pruebas del motor**: ampliar `engine/tests/` (ya cubre la guardia) a las demás etapas (gate, finish, block, next).

7. **Configuración de LLM por API** (añadido 2026-10-29): hoy los agentes solo usan `claude -p` con OAuth. Añadir proveedor configurable por proyecto y por agente en `factory.psd1`: **DeepSeek, Gemini, ChatGPT (OpenAI) y Claude (API)**. Pendiente decidir: capa de abstracción en `Invoke-Agent`; claves fuera del repo (variables de entorno o gestor de credenciales, nunca en `factory.psd1`); cómo dar herramientas (leer/escribir/tests) a modelos sin agente de código propio; coste y cuota por proveedor (enlaza con el punto 5).
8. **Guía de uso de la Software Factory** (añadido 2026-10-29): revisar y redactar cómo se usa de principio a fin (instalar, `claude login`, `new-project.ps1`, escribir tareas o importar issues, `run.ps1`, dashboard, qué hacer con tareas bloqueadas o en PR). Ubicación sugerida: `README.md` + una guía en `template/vault/04_Entregables_y_Cliente/`.

## Fases siguientes (previstas en el traspaso)
- Revisores de seguridad y UX en paralelo al de código.
- Filtro de riesgo más fino que «core, BBDD o infra».
- n8n: pospuesto; `npm install n8n` falla con npm 12 (`EALLOWREMOTE`, dependencia `xlsx` desde cdn.sheetjs.com). Opciones: `--allow-remote` o Docker. `engine/workflows/factory.json` ya está listo.
- Varias tareas en paralelo.

## Detalles menores
- El motor no marca `[x]` en el backlog de `BITACORA.md` al cerrar una tarea (solo añade la entrada del registro); `T-001` sigue como `[ ]` en `demo`.
- La bóveda de `demo` tiene su propio repo git en `factory-projects\demo\vault` (creado al sacarla del repo principal).
- `engine/projects.json` se escribe con BOM al registrar proyectos con `new-project.ps1`; el dashboard lo tolera, Python necesita `utf-8-sig`.

## Dudas abiertas (añadidas 2026-10-29)
- **¿Mono proyecto o multiproyecto? ¿Y cómo se haría? ¿Interesa o no?**
  - Estado actual: ya es **multiproyecto** (un motor compartido en `engine/`; cada proyecto en `factory-projects\<nombre>\` con su bóveda, repo objetivo, worktrees, estado/logs y `factory.psd1`; registro en `engine/projects.json`; el dashboard los lista todos). Se crea con `new-project.ps1`.
  - A favor: una sola mejora del motor beneficia a todos; las bóvedas siguen separadas (NDA); un único dashboard.
  - En contra / a decidir: varios proyectos a la vez compiten por la cuota de suscripción y la máquina (hoy se ejecutan de uno en uno); cualquier fallo del motor afecta a todos; hace falta versionar el motor para que los proyectos no se rompan al actualizarlo.
  - Pendiente de decidir: ¿se queda multiproyecto (recomendado) o se simplifica a un solo proyecto? Si se queda, definir ejecución concurrente (cola global o por proyecto) y versionado del motor.
