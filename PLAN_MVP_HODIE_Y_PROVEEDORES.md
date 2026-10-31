# Plan: MVP de Hodie (conejillo de indias de la factory) + proveedor de IA intercambiable

## Contexto
Hodie es el primer proyecto real de la Software Factory; hay que sacar un MVP cuanto antes para poder pasar al resto de proyectos (Criba, CribaEngine…). Estado a 2026-10-30: hechas T-900, T-901, T-005 (manual), T-111, T-202; T-002 bloqueada (Mac); T-001 y T-206 en cola. PR #51 (T-900, fusionado), #52–#54 apilados, #55 (workflow CI de tests) abiertos en `littleGreen73/Hodie`. Cuota semanal de Claude ~87 %.

## Parte A · MVP de Hodie (propuesta, pendiente de que el usuario confirme el recorte)
**MVP = F1 (RF-01, RF-02, RF-03 básico)**: app publicada con login, Hoy sencillo y mesociclo ligado a calorías. Fuera: recetas (F2), fichas de ejercicio, Hodie Pro (F3), escala (F4).

| Bloque | Tareas |
|---|---|
| Hechas | T-900, T-901, T-005, T-111, T-202 |
| Del usuario (infra) | T-001 Supabase (primero, desbloquea casi todo), T-003 Cloudflare, T-004 n8n, T-002 Atajo (Mac) |
| Factory · Hoy sencillo | T-101 → T-102, T-103, T-104 → T-105, T-106, T-107, T-109 |
| Factory · mesociclo | T-201 → T-203 → T-204 (T-205/T-206 opcionales) |
| Dependientes | T-006 (token por usuario), T-108, T-110 |
| Cierre | T-190 (pruebas F1 según TEC-02) |

Orden: usuario hace T-001 ya → factory por tandas pequeñas (primera: T-101, T-102, T-103) → T-190. El orden lo da `ordenPrioridad` (fase y dependencias) del panel («Enviar a Desarrollo»).

**Publicación y fusión (acordado):**
- Riesgo bajo → PR normal + auto-merge de GitHub (`gh pr merge --auto --squash`) cuando pase el check `tests`; riesgo alto → PR en borrador y revisión manual.
- Interruptor `AutoMergeBajo` en `factory.psd1`, apagado por defecto; en Hodie solo se activa tras fusionar Hodie#55 y marcar `tests` como check obligatorio de `main` (lo hace el usuario en Settings → Branches).
- El riesgo se guarda en la tarea al cerrar (hoy solo sale en «cerrada: riesgo=bajo → merge») y `publish.ps1` lo lee. Archivos: `engine/scripts/publish.ps1`, `engine/scripts/factory.ps1` (finish), `engine/dashboard/{console,salida}.js`, tests `publish.tests.ps1`.
- Pendiente decidir: si `run.ps1` publica solo al cerrar cada tarea o sigue siendo acción manual de la consola.

## Parte B · Cambiar de proveedor de IA (opciones)
Hoy todo pasa por **una sola función**: `engine/scripts/agent-runner.ps1` lanza `claude -p --output-format stream-json` (OAuth del CLI), y `factory.ps1` (`Invoke-Claude`, `Get-Model`, `Add-Usage`) fija modelo, herramientas y consumo; el panel lee `live.jsonl` y `usage.jsonl`. Ese es el punto de corte: un **adaptador por proveedor** que reciba el mismo fichero de trabajo (`PromptFile, Workdir, Model, Tools, Deny`) y deje las mismas salidas (`OutFile`, `UsageFile`, `LiveFile`). Configuración por proyecto y por rol en `factory.psd1` (`Provider`, y `Models` por rol ya existe).

Opciones:
1. **Otros CLI agénticos como adaptadores** (recomendada): `codex exec` (OpenAI, login con ChatGPT/OAuth o API key), `gemini -p` (Google, OAuth o API key), `opencode run`/`aider` (multi-proveedor, APIs). Cada uno trae su bucle de herramientas, así que el adaptador solo traduce flags y normaliza la salida a las líneas `live`/`usage`. Menos código, mismo patrón que ahora. Riesgo: cada CLI tiene permisos y formato de salida distintos (mapear `Tools/Deny`).
2. **API directa con bucle propio** (Anthropic/OpenAI/Gemini por clave): control total de herramientas y coste exacto, pero hay que escribir y mantener el bucle de agente (lectura/edición de ficheros, bash) y se paga por token (sin suscripción OAuth).
3. **Pasarela compatible (LiteLLM/OpenRouter) delante de `claude -p`**: `ANTHROPIC_BASE_URL` apunta a la pasarela y Claude Code habla con otros modelos. Cambio mínimo (solo variables de entorno por proyecto), pero depende de que el modelo soporte bien el formato de herramientas y se pierde la suscripción OAuth.
4. **Solo conmutar por rol y escalar** dentro de Anthropic (ya decidido «rol + escalado»): sin multi-proveedor; es lo más barato y no resuelve el límite de cuota.

Recomendación: opción 1 con un adaptador por CLI (empezando por `codex` como segundo proveedor), `Provider` por rol en `factory.psd1`, y **respaldo automático** cuando un agente se pausa por cuota (hoy ya se detecta como `pausa: cuota`): reintentar con el siguiente proveedor configurado. Verificación: tests PowerShell con CLI falsos por proveedor (patrón `FACTORY_CLAUDE_BIN`) y una tarea corta real por proveedor solo con autorización del usuario.

## Verificación general
- Parte A: `node --test engine/tests/*.test.js` y suites PowerShell; simular con `publish.ps1` (sin `-Publicar`); GitHub solo con petición explícita del usuario.
- Parte B: contratos del runner con CLI falsos; el panel muestra proveedor y modelo por llamada.
