# Guía de configuración de la Software Factory

> Cómo conectar **la IA** y **tus proyectos** a la factory. Escrita el 2026-10-29 sobre lo que existe hoy; lo que aún no está implementado se marca como **[pendiente]**.

## 1. Las tres piezas

| Pieza | Dónde vive | Qué es |
|---|---|---|
| **Motor** (compartido) | `factory-piloto\engine\` | Scripts, dashboard y tests. Uno para todos los proyectos |
| **Plantilla** | `factory-piloto\template\` | Bóveda vacía + `factory.psd1`. De aquí nace cada proyecto |
| **Proyecto** (uno por cada) | `factory-projects\<nombre>\` | Su bóveda (`vault\`), su repo de código (`target\`), `work\`, `.factory\` y `factory.psd1` |

Registro de proyectos: `engine\projects.json` (nombre → carpeta). No se versiona.

## 2. Requisitos
- Windows con PowerShell 5.1, Git y Node (el dashboard y los tests de ejemplo).
- `gh` (GitHub CLI) con sesión iniciada, solo si importas issues.
- Claude Code CLI (`claude`) con sesión iniciada (ver 3).

## 3. Conectar la IA

### Hoy: Claude con tu suscripción (OAuth)
1. Inicia sesión una vez: `claude login`.
2. Comprueba: `claude -p "di hola"` debe responder sin pedir nada.
3. El modelo de cada agente se fija en `factory.psd1`:
   ```powershell
   Models = @{ spec_writer = 'claude-sonnet-5-5'; builder = 'claude-sonnet-5-5'; reviewer = 'claude-sonnet-5-5' }
   ```
4. Los agentes arrancan aislados: no heredan tu CLAUDE.md global, memoria, hooks ni MCP.
5. Si se agota la cuota o caduca la sesión, la tarea queda **pausada** (no pierde nada): resuelve el motivo y vuelve a lanzar `run.ps1` (ver 7).

### Otros proveedores de IA: GitHub Copilot CLI y Codex (adaptadores, fase H)
Cada proveedor es un **adaptador** de `engine\scripts\agent-runner.ps1` que deja las mismas salidas que Claude (texto, consumo y actividad en vivo). Cada CLI usa su propio login (`copilot login` o `/login`; `codex login`), sin claves en el repo.

| Proveedor | CLI | Consumo que se mide |
|---|---|---|
| `claude` (por defecto) | `claude -p` | tokens y coste de lista |
| `copilot` | `copilot -p ... --output-format json` | peticiones premium (sin tokens ni dólares) |
| `codex` | `codex exec --json` | tokens (coste 0) |

En `factory.psd1`:
```powershell
Provider         = 'claude'                          # el de todos los roles
Providers        = @{ reviewer = 'copilot' }         # o uno por rol
ProviderFallback = @('copilot', 'codex')             # si un agente se queda sin cuota, se repite con el siguiente
ProviderModels   = @{ copilot = 'claude-sonnet-5.5'; codex = 'gpt-5-codex' }   # modelo de cada proveedor cuando entra como respaldo
```
- `Models` fija el modelo del proveedor principal de cada rol; `ProviderModels`, el del proveedor de respaldo. Los nombres de modelo cambian según el CLI (p. ej. `claude-sonnet-5.5` en Copilot).
- Los permisos (`Tools`/`Deny`) se traducen: `Bash(git:*)` → `--allow-tool shell(git)` y Edit/Write → `write` en Copilot; sandbox `workspace-write` o `read-only` en Codex.
- Solo se cambia de proveedor por **cuota**; un timeout o una sesión caducada pausan la tarea. El proveedor queda en `usage.jsonl`, en los logs y en la actividad en vivo.
- Pendiente: mostrar el proveedor en el panel, probar una tarea corta real por proveedor y la API directa con clave (DeepSeek, Gemini…).

## 4. Conectar un proyecto nuevo (sin código todavía)
```bash
powershell -File engine\scripts\new-project.ps1 -Name mi-proyecto
```
Crea `factory-projects\mi-proyecto\` con la bóveda desde la plantilla (con su propio git), un repo vacío en `target\`, `factory.psd1` y lo registra.

Después, **rellena** (esto es lo que hace que la factory trabaje siempre igual):
1. `vault\03_Arquitectura_y_Codigo\CONVENCIONES.md`: stack, estructura, estilo, cómo se testea, qué está prohibido. Lo leen todos los agentes en cada tarea.
2. `vault\02_Requisitos_y_Consultoria\PRINCIPIOS.md`: añade los principios propios al final.
3. `factory.psd1` del proyecto:

| Clave | Para qué | Por defecto |
|---|---|---|
| `TestCmd` | Comando de tests en `target\` | `npm test` |
| `BaseBranch` | Rama base del repo | `main` |
| `MaxRounds` | Vueltas máximas builder ↔ reviewer | 3 |
| `ProtectedPaths` | Ficheros que, si se tocan, fuerzan riesgo alto (PR humano) | `.github/*`, `.env*`, `package-lock.json`, `factory.psd1` |
| `Models` | Modelo por agente | `claude-sonnet-5-5` |
| `MaxContextChars` | Tope del paquete de contexto | 12000 |
| `AgentTimeoutSec` / `GateTimeoutSec` | Tiempo máximo por agente / por los tests | 900 / 300 |

## 5. Conectar un proyecto que ya tiene código
```bash
powershell -File engine\scripts\new-project.ps1 -Name orbitex -TargetRepo "C:\ruta\a\mi\repo" -TestCmd "pytest"
```
- `-TargetRepo` acepta una ruta local o una URL de git. Se **clona** en `target\`: la factory trabaja en ese clon, con ramas `factory/<id>`. **Tu repo original no se toca.**
- El merge de riesgo bajo se hace **en el clon**. Para llevar los cambios a tu repo real: `git pull` desde el clon, o un PR **[pendiente, fase C]**.
- Si tu rama principal es `master`, ponlo en `BaseBranch`.
- El comando de tests debe funcionar tal cual dentro de `target\` (si hace falta, instala dependencias antes a mano).
### Adoptar un proyecto con bóveda y repo ya hechos (p. ej. Hodie)
Desde el panel: **Nuevo proyecto** → rellena nombre, repo («Ya existe») y bóveda («Adoptar una existente») → **Comprobar** → **Crear**. Por línea de comandos:
```bash
powershell -File engine\scripts\new-project.ps1 -Name hodie -TargetRepo "C:\ruta\al\repo-hodie" -Vault "C:\ruta\a\boveda-hodie" -TestCmd "npm run test:ci" -BaseBranch main
```
- **Bóveda adoptada:** `<proyecto>\vault` es una *unión de directorio* a tu bóveda (sigue en su sitio, con su git y su Obsidian). La factory **solo crea lo que falte** (carpetas de tareas y specs, `wiki/*`, `BITACORA`, `PRINCIPIOS`, `CONVENCIONES`…; la lista está en `engine\vault-required.json`) y **nunca sobrescribe** nada. Si no tenía `CONVENCIONES.md`, se crea la plantilla: rellénala, es el contexto base de los agentes.
- **Repo, dos modos:** *clonar* (por defecto, recomendado: copia dedicada, tu carpeta no se toca) o *enlazar* (`-LinkRepo`: `target` apunta a tu carpeta y la factory crea en ella ramas `factory/*` y worktrees; déjala limpia).
- **Comprobación en seco** (botón *Comprobar*, no crea nada): git y claude instalados, nombre libre, repo accesible y rama base existente, bóveda existente y no usada por otro proyecto, qué le falta, comando de tests válido y, si marcas «Probar los tests», si pasan hoy (línea base: si ya están en rojo, la factory no distingue un fallo suyo de uno previo).
- **Dos proyectos, una bóveda (p. ej. `cribaengine` y `criba`):** da de alta cada uno con su repo y su comando de tests, y al segundo márcalo como **bóveda compartida** (casilla en el formulario, o `-SharedVault` en `new-project.ps1`). Sin esa marca el panel y el script lo rechazan, para que no sea un descuido.
  - Cada tarea lleva `proyecto: <nombre>` en su cabecera. Cada factory solo ejecuta las suyas; las de otro proyecto no se tocan y las que no dicen de quién son **no se ejecutan en ninguno** (el panel y `run.ps1` lo avisan).
  - Al compartir, el proyecto que ya existía pasa a «compartida» automáticamente y sus tareas pendientes sin `proyecto:` se le anotan, para que sigan ejecutándose.
  - `import-issues.ps1` y el envío Diseño → Desarrollo escriben el `proyecto:` del proyecto desde el que se lanzan. Una tarea que toque los dos repos hay que partirla en una por repo.
  - Se comparten specs, wiki, principios y convenciones (esa es la ventaja); no se comparten el estado de la tarea en curso, el consumo, el repo ni los tests. No lances las dos factories a la vez: escriben en la misma bitácora.
- **Quitar un proyecto adoptado:** borra su línea de `projects.json` y la carpeta con `rmdir /s /q`, **no** con `Remove-Item -Recurse` (seguiría las uniones y borraría la bóveda o el repo reales).
- **Wiki:** el botón **Wiki** del panel lee `vault\wiki` (índice, glosario, temas, contexto, lecciones, reuniones) y **Obsidian** abre la bóveda en la app.
- **Proyectos de cliente / NDA:** una bóveda propia por proyecto; no copies contenido entre bóvedas. Lo reutilizable sale anonimizado por `_para_conocimiento\`.

## 6. Dar tareas a la factory
- **A mano:** copia `vault\03_Arquitectura_y_Codigo\tasks\_plantilla.md` a `tasks\pending\T-NNN-nombre.md` y rellénala (`riesgo: alto` si toca core, base de datos o infraestructura).
- **Desde issues de GitHub:**
  ```bash
  powershell -File engine\scripts\import-issues.ps1 -Project mi-proyecto -Repo owner/repo -Label factory [-WhatIf]
  ```
  Solo issues abiertas con esa etiqueta; `riesgo:alto` marca riesgo alto. Solo lee de GitHub. El texto de la issue se trata como dato no confiable.

## 7. Ejecutar y vigilar
```bash
powershell -File engine\scripts\run.ps1 -Project mi-proyecto -Max 1    # procesa 1 tarea
"Abrir dashboard.bat"                                                  # http://127.0.0.1:5680
```
- **Reanuda solo:** si hay una tarea a medias, `run.ps1` la retoma donde se quedó.
- **Código de salida 2:** tarea pausada (cuota, sesión caducada) o interrumpida (tiempo máximo). Resuelve el motivo y vuelve a lanzarlo.
- **Bloqueadas:** una tarea que agota vueltas, tiene un secreto en el diff o no se puede especificar sale de la cola a `tasks\blocked\` y deja una nota en `vault\revisar\`. La persona decide.
- **Riesgo alto:** no se fusiona; queda la rama `factory/<id>` para revisión humana.

## 8. Qué impide el motor (seguridad)
- Builder y reviewer no ven la bóveda; la spec y el contexto van dentro del prompt.
- Bash limitado al comando de tests; denegados push, merge, curl, etc.
- Un secreto en el diff bloquea la tarea; tocar `ProtectedPaths` fuerza riesgo alto.
- Todo texto de tareas, specs e issues se trata como dato, no como instrucciones.

## 9. GitHub y la factory
- Crear repos, remotos, ramas, PRs y releases se hace en la sesión «Conexión con GitHub»; aquí solo se implementa el motor.
- **PR automático (fase C):** en `factory.psd1` del proyecto pon `AutoPR = $true` (y, si hace falta, `PrRemote`, `PrDraft`). Requisitos: el repo `target\` tiene el remoto configurado y `gh` tiene sesión iniciada.
- Qué hace: solo en **riesgo alto**, empuja `factory/<id>` y abre un PR **en borrador**. Nunca fusiona, nunca hace force-push, nunca cierra issues. Si falla algo, la tarea no se pierde: queda `pr-pendiente` con el motivo en la bitácora.
- Por defecto está desactivado (`AutoPR = $false`). Sin probar aún contra GitHub real.
- **Auto-merge en riesgo bajo (`AutoMergeBajo = $false` por defecto):** `engine\scripts\publish.ps1` lee el riesgo con el que la factory cerró la tarea (bitácora). Si es bajo y el interruptor está activo, abre el PR listo (no borrador) y ejecuta `gh pr merge --auto --squash`: GitHub lo fusiona solo cuando pasen los checks obligatorios. Riesgo alto, o riesgo desconocido, sigue en borrador. Actívalo solo tras marcar `tests` como check obligatorio de la rama base (Settings → Branches).

## 10. Modo automático de Claude Code (no es parte de la factory)
- Afecta a **mis acciones en una sesión de Claude Code**, no a los agentes de la factory (esos ya van acotados por el motor).
- La propuesta de `/auto-mode-setup` solo contiene valores por defecto y no aplica nada hasta que la aceptas.
- Si lo activas, acótalo a `factory-piloto` y `factory-projects`, no a la carpeta `orbitex` de la sesión. Úsalo como **prueba**: empieza sin reglas de permitir y añade solo lo que veas necesario.

## 11. Comprobación rápida de una instalación
1. `claude -p "di hola"` responde.
2. `new-project.ps1 -Name prueba` crea la carpeta y `projects.json` la lista.
3. Una tarea trivial en `tasks\pending\` + `run.ps1 -Project prueba` termina en `merge`.
4. El dashboard muestra el proyecto y la tarea hecha.

## 12. Problemas frecuentes
| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `run.ps1` termina con código 2 | Cuota agotada, sesión caducada o agente colgado | Ver el motivo en el dashboard o en `.factory\logs\`; resolverlo y relanzar |
| Tarea en `blocked\` | Vueltas agotadas, secreto en el diff o spec imposible | Leer la nota de `vault\revisar\`; corregir la tarea y moverla a `pending\` |
| Las tildes salen rotas (`??`) | Codificación | Ya corregido en el motor; si reaparece, avisa |
| Todo va lento | Arrancar `powershell` cuesta segundos en esta máquina | Las etapas ya van en el mismo proceso; evita lanzarlas una a una a mano |
| El proyecto «no está registrado» | Falta en `engine\projects.json` | Usa `new-project.ps1` o pasa la ruta de la carpeta |

## 12b. Cambiar un prompt o el modelo (con red de seguridad)
1. Los prompts base están en `engine\prompts\` (uno por agente) con su versión en la primera línea. Edítalos ahí, **sube la versión** y anótalo en `engine\prompts\CHANGELOG.md`.
2. Para matizar un agente solo en un proyecto: `vault\prompts\<agente>.override.md` (solo añade reglas; no puede quitar las del motor).
3. Ver el prompt resuelto: `factory.ps1 -Project <p> -Stage prompt -Agent reviewer`.
4. Valida con la regresión (gasta cuota, ~12 min): `powershell -File engine
egression
egress.ps1`. Deja un informe en `engine
egression
eports\` con versiones y modelos usados.
5. Cada tarea real anota en la bitácora qué versión de prompt y qué modelo usó cada agente.

## 13. Estado conocido (2026-10-29)
- Los cinco tests del motor (`engine	ests\`: guardia, contrato, resiliencia, PR y núcleo) pasan. Lánzalos de uno en uno: tardan entre 1 y 2 minutos cada uno.
- Fases A (consistencia), B (recuperación de fallos), C (PR automático) D (prompts versionados y regresión) y E (guías) hechas. Para el día a día, ver `GUIA_DE_USO.md`. Pendiente verificar la pausa por cuota con un caso real.
- Resto de pendientes: ver `PENDIENTES.md`.
