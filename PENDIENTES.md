# Pendientes de la Software Factory (MVP)

**Anulado o retirado:** OpenSentry, filtro nuevo de prompt
injection y LangWatch; multiusuario/backend central. n8n queda solo como backlog opcional (F9.2).

Esta sección prevalece sobre todo lo que sigue. El resto del documento es **histórico**:
conserva decisiones y evidencias, pero sus «pendiente», «falta» o «hoy no» pueden estar ya resueltos.
Plan de fases detallado: F0–F5 cierran v1.0; F6–F9 son backlog posterior y no se ejecutan sin decisión expresa.

| Requisito | Implementación | Evidencia | Pendiente real |
|---|---|---|---|
| Puerta de fase y «Depende» (urgente/hotfix como excepción) | `factory.ps1 next`, `run.ps1`, panel | `shared.tests.ps1`, `objetos.test.js` | — |
| Recuperación, timeout, reanudación | `-Resume`, pausa, recuperación Git | `core`, `recovery` | Evidencia operativa ampliada (F5) |
| Consumo y topes de gasto | Reservas persistentes + Configuración → Límites de gasto | `budget-integration`, `proveedores-store.test.js` | — |
| Proveedores CLI (Claude, Copilot, Codex) | `agent-runner.ps1` | `providers.tests.ps1` | — |
| **Proveedores por API directa** | `agent-runner.ps1` → `api-runner.mjs`: OpenAI, Anthropic, Gemini y DeepSeek; herramientas locales con allowlist por rol, sin shell ni acceso a `.git` | `api-runner.test.js`, `proveedores-store.test.js`, `console.test.js`; `providers.tests.ps1` | — (cuenta real solo con consentimiento; revisar términos en F4) |
| Chat, Documentos, editor único, paginación, dudas | `chat.js`, `documentos.js`, `/api/objetos` | `chat`, `editor-unico`, `server`, `objetos` | — |
| Tutorial interactivo (14 pasos, demo desechable) | `tutorial*.js`; simulación asíncrona con cerrojo (409 «El demo está ocupado») | `tutorial`, `tutorial-demo` (9) | Recorrido visual completo por una persona 🧑 |
| Protección DPAPI de claves | `proveedores-store.js`: asíncrona, en cola, timeout 60 s (504 propio) | `providers.tests.ps1`, `proveedores-store.test.js` (9) | — (medido: 14 s en frío, 4–5 s en caliente) |
| Rendimiento de arranque/carga | Precalentado al arrancar; consultas Git de la auditoría cacheadas por firma de `.git` (tope 30 s) | `estado.test.js`, medición `medir-arranque` | — (ver notas F1) |
| Revisor independiente, verificador, `diff_matches_claims` | `factory.ps1` | `review-integrity`, `reviewer-independence`, `findings` | Regresión con agentes reales (cuota autorizada) |
| Multiproyecto, cola global, versionado | `run.ps1`, `engine/VERSION` | `offline-package.test.js` | — |
| Agentes opcionales (triaje, documentation, release_manager, knowledge_curator) | Etapa `assist`, desactivados de serie (`fe7a247`) | `optional-agents.tests.ps1` | Evaluación de calidad con IA real (consentida); UI opcional (F7.9) |
| CLI Python experimental (P5) | `factory`: estado/pausa/reanudación/tareas/specs, asesores con confirmación, notificación opt-in y lectura CI | `engine/python/tests/test_cli*.py` | Integrada por PR #28; 32 pruebas enfocadas aprobadas; sin llamada real a proveedores ni envío de notificaciones |
| Paquete portable, firma Ed25519, actualización lado a lado | `offline-package.mjs` | `offline-package.test.js`; `GUIA_DISTRIBUCION.md` | F3 parcial: matriz y protocolo documentados; falta ensayo en Windows limpio y ejecutar/archivar candidato exacto; identidad, canal y custodia reales 🧑 |
| CI | Workflows que descubren tests nuevos | `.github\workflows` | F3: evidencia del commit candidato |
| Legal, privacidad, soporte | `GUIA_CONFIGURACION.md` (mapa de datos, términos, soporte y retención actual); `GUIA_DE_USO.md` (diagnóstico local) | `diagnostics.js`, `provconfig.test.js` | F4 parcial: revisión profesional, contrato OpenAI (403; datos API y términos DeepSeek ya verificados), titularidad del trabajo con cuenta corporativa y aprobación de plazos de retención 🧑 |
| Piloto y liberación | F5.2 simulación E2E; F5.3 una tarea real con Claude CLI | `pilot-e2e.tests.ps1`; tarea T-901 en el proyecto demo | F5.3 con los demás proveedores; F5.4 publicación/pausa real; F5.1 piloto consentido; F5.5 decisión final |
| **Fase final: decisiones del titular** | — | — | Ver «Fase final» abajo 🧑 |

**No volver a implementar** (resueltos aunque figuren abajo como pendientes): formulario de límites, adaptadores
Copilot/Codex, `Models.vault_prompt`, paginación, filtro de dudas, chat/editor, tutorial, firma/actualización,
verificador, independencia del revisor, cola global, agentes opcionales.

**Decision vigente (2026-11-05):** P0-P5 integrados solo en
`integracion/python-engine`; el usuario reactiva la migracion a Python
FastAPI + PydanticAI, anulando su aparcado anterior. P0 cerrado con excepcion
autorizada; P1-P5 no habilitan `Engine=py`.
PS+Node permanece en produccion hasta demostrar
paridad. Se conserva la boveda Markdown y se previenen cambios de estado
ficticios (`approve` no equivale a completar). Sin n8n ni codigo del ZIP Gemini.

**Anulado o retirado:** OpenSentry, filtro nuevo de prompt injection y
LangWatch; multiusuario/backend central. n8n no forma parte del destino ligero.

### Migracion strangler P0-P6 (orden vigente)

**Orden automatica vigente:** implementar P2-P6 consecutivas sin preguntas,
cada fase con rama/PR a integracion. Fusion de fases permitida solo con CI
verde. Nunca main. P1 #23 y P2 #24 fusionados en integracion;
rama actual `feat/py-p5-cli`; P3 #25 y P4 #26 tambien integrados solo en
`integracion/python-engine`. Cero llamadas reales; se usan dobles locales.
Los bloqueos humanos se documentan sin certificar paridad inexistente.

**Cierre documental de cada fase (orden del usuario):** antes de dar por
cerrada P4 y cada fase posterior, usar `sube-conocimiento`: documentar en la
boveda del proyecto el alcance implementado, decisiones, cambios de uso,
evidencias de pruebas/CI, limitaciones, pendientes y referencias de rama/PR.
Actualizar su indice/trazabilidad respetando las instrucciones locales.
Despues, transferir a la boveda general solo lecciones reutilizables
anonimizadas, con fuente local y nota compilada segun sus convenciones.
Resolver ambos destinos desde configuracion/rutas autorizadas; no inventarlos,
sobrescribir versiones ni copiar codigo, secretos o datos privados.
Verificar los archivos y enlaces antes de declarar el cierre documental.
Si falta un destino, hay conflicto o se requiere aprobacion, anotarlo en
`Requiere usuario` y continuar el trabajo seguro, sin fingir la transferencia.
El cierre de un bloque interno no equivale al cierre de toda una fase.

### P5 integrada — CLI local y extras opt-in

Rama `feat/py-p5-cli`, integrada en `integracion/python-engine` mediante
el PR [#28](https://github.com/littleGreen73/software-factory/pull/28)
(merge `ceb5f6c`). La CLI registra el
entry point `factory` y ofrece `status`, `pause`, `resume`, `submit`,
`approve`, `advise`, `notify` y `ci-status`. `submit` solo crea tareas locales;
`approve` requiere confirmacion exacta y solo aprueba specs manuales en
Borrador. Los asesores requieren estar listados en `OptionalAgents`, son de
solo lectura, validan contratos JSON y requieren
`--confirm-use "USAR CUOTA"`. Notificaciones webhook/Telegram estan
desactivadas salvo comando explicito y `--confirm "SEND NOTIFICATION"`; su
payload se limita a evento/proyecto. `ci-status` consulta GitHub con `gh` en
solo lectura. No se hicieron llamadas a proveedores, notificaciones ni
consultas remotas en esta validacion.

Validacion local: `python -m pytest engine\python\tests\test_cli.py
engine\python\tests\test_cli_advisors.py
engine\python\tests\test_cli_integrations.py -q --tb=short`: 32 aprobados.
Wheel construido e entry point verificado; `factory.exe --help` en el user
Scripts y `python -m factory_cli --help` desde fuera del checkout aprobados.
Ese directorio Scripts no esta en PATH; la forma portable inmediata es
`python -m factory_cli`. La regresion `powershell -NoProfile -File
engine\tests\core.tests.ps1` paso completa al ejecutarse sola; el timeout de
la prueba de gate tardo 28 s y no dejo procesos huerfanos. La suite Python
completa tuvo una corrida con 942 aprobados, 54 omitidos y 1 fallo transitorio
en `test_batch_journal_preserves_bom_crlf_and_archives_originals`; ese test y
los 13 tests de `test_mutations.py` pasaron al repetirse aislados. Una segunda
corrida completa se interrumpio sin resumen final y no permite certificar el
resultado. Los checks CI del PR #28 (`feasibility`, `linkage`, `regression`)
quedaron verdes. Validacion final: `python -m pytest engine\python` — 943
aprobados, 54 omitidos y ningun fallo (997 casos, 1916.47 s); las omisiones
corresponden a ejecuciones legacy explicitas y a privilegios symlink no
disponibles en Windows. El test PowerShell `budget.tests.ps1` y sus ocho
aserciones tambien pasan en P6. La issue #29 se cerro con esta evidencia. La
prueba Windows limpio/wheelhouse continua diferida a P6; no se habilita el
motor productivo ni se cambia main.

### P6 activa — matriz de paridad

Rama `feat/py-p6-paridad`, basada en el merge `2313c74` de
`integracion/python-engine`. `engine/python/contracts/python-parity.json`
registra las ocho aserciones de `engine/tests/budget.tests.ps1`, vinculadas
con pruebas Python y el SHA-256 del contrato PowerShell. Una prueba nueva
cubre el rechazo de limites invalidos sin crear estado; `test_parity_contract.py`
invalida la equivalencia si cambian las aserciones, el hash o desaparece una
prueba referenciada.

Verificacion de presupuesto: `python -m pytest
engine\python\tests\test_core_budget.py
engine\python\tests\test_parity_contract.py -q --tb=short` — 26 aprobados;
`powershell -NoProfile -NonInteractive -File engine\tests\budget.tests.ps1`
— ocho aserciones aprobadas. Este primer bloque no habilita selector
`Engine=py`, corte ni retiro del motor PowerShell.

`budget-integration.tests.ps1` y `queue.tests.ps1` añadidos a la matriz con
hashes y todas sus aserciones vinculadas. Se cubren fallback
sin segunda llamada al agotar presupuesto, chat agotado tras reintento y
exclusion/reentrada/liberacion del lock Python entre operaciones y procesos.
Verificacion: suites Python dirigidas — 146 aprobados, 1 omitido por symlink
Windows; `budget-integration.tests.ps1` — 4/4; `queue.tests.ps1` — 6/6;
`test_core_storage.py` + `test_parity_contract.py` — 23 aprobados, 1 omitido.
`core.tests.ps1` se incorporo como equivalencia parcial: 28 de sus 32
comprobaciones enlazan a pruebas Python existentes o nuevas; cuatro se dejan
sin equivalencia porque dependen de metadatos de agentes del estado PS, de
inspeccion del proceso PING.EXE, de `ErrorRecord` o de un formato de bitacora
con campos de agentes que Python no registra. Se agrego una prueba de cola que
cubre orden, plantilla, etapa, riesgo y vaciado; y el E2E ahora verifica la
version de motor en la bitacora. Verificacion: `core.tests.ps1` — 32/32;
regresion Python dirigida — 51 aprobados en 167.97 s; `git diff --check` —
limpio. El puente Diseño→Desarrollo se verifico completo: specs Aprobada e
Implementada inician en build, las Borrador/inexistentes esperan sin bloquear
otras tareas, y urgente/hotfix no omiten aprobacion. `bridge.tests.ps1` — 16
comprobaciones aprobadas; `python -m pytest
engine\python\tests\test_core_selection.py
engine\python\tests\test_parity_contract.py -q --tb=short` — 49 aprobados.
En total, 5 de 49 suites legacy tienen entradas en la matriz (4 completas y
1 parcial), con 61 de 65 comprobaciones indexadas enlazadas; 44 suites aun
no tienen registro de paridad. `contract.tests.ps1` se añade parcialmente:
13 de 16 comprobaciones se enlazan, incluidos retry de reviewer valido,
resolucion de specs y contexto estable/ordenado/limitado. Se documentan como
diferencias, sin equiparar, los resultados legacy que convierten respuestas
malformadas en `ok=false`/`ready=false`; Python rechaza esos contratos y falla
cerrado. Verificacion: `contract.tests.ps1` — 16/16; regresion Python
enfocada — 7 aprobados; `git diff --check` — limpio. La matriz suma 6 de 49
suites (4 completas, 2 parciales), 74 de 81 comprobaciones enlazadas y 43
suites aun sin registro.

`findings.tests.ps1` se incorpora parcialmente: las pruebas Python validan
blockers confirmados, hallazgos no bloqueantes, deduplicacion, umbral/evidencia,
refutacion independiente y feedback legacy. Se amplio el contrato de
verificacion para conservar el motivo de una refutacion y el diario ahora
registra el veredicto original del reviewer aun si un finding confirmado
prevalece. Cuatro puntos no se declaran equivalentes: version de agente en el
estado PS; el comportamiento del verificador malformado (Python falla cerrado);
y la ausencia del JSON/resumen cuando no hay lineas `HALLAZGO` (Python guarda
auditoria estructurada). Verificacion: `findings.tests.ps1` — 22/22;
regresion Python dirigida — 8 aprobados; `git diff --check` — limpio. La matriz
suma 7 de 49 suites (4 completas, 3 parciales), 92 de 103 comprobaciones
enlazadas y 42 suites aun sin registro.

`guard.tests.ps1` queda verificada de extremo a extremo: el escaneo de
secretos evita llamar al revisor y bloquea con nota; una ruta protegida sube
riesgo y conserva rama sin merge; un cambio limpio sigue con riesgo bajo.
Verificacion: `guard.tests.ps1` — 11/11; pruebas Python enfocadas + contrato
de matriz — 4 aprobados; `git diff --check` — limpio. La matriz registra 8 de
49 suites (5 completas, 3 parciales), 103 de 114 comprobaciones enlazadas y
41 suites aun sin registro. Ninguna de estas equivalencias activa el motor
Python en produccion.

`shared.tests.ps1` queda verificada completa: ownership en boveda compartida
y privada, tareas legacy sin ProjectName, espera/manual/entorno, puerta de
fase con tareas pendientes y bloqueadas, excepciones urgente/hotfix, tareas
sin fase y dependencias completadas/descartadas. Verificacion:
`shared.tests.ps1` — 22/22; `python -m pytest
engine\python\tests\test_core_selection.py
engine\python\tests\test_parity_contract.py -q --tb=short` — 56 aprobados;
`git diff --check` — limpio. La matriz registra 9 de 49 suites (6 completas,
3 parciales), con 136 de 136 verificaciones enlazadas; 40 suites siguen sin
registro. El contrato de paridad fuerza hash y casos completos para declarar
una suite verificada, pero esto no significa que la migracion P6 global haya
terminado: corte, Windows limpio y otras puertas siguen bloqueados.

`taskcontext.tests.ps1` se añade parcialmente: la paridad Python cubre que
builder/reviewer reciben tarea y spec, que sin cambios no se llama al revisor,
que una revision limpia pasa a gate, y el prompt de boveda solo admite lectura
y no se ejecuta con tarea activa. Queda sin equivalencia exacta el texto
humano concreto del motivo de bloqueo (Python conserva el codigo `sin-cambios`).
Verificacion: `taskcontext.tests.ps1` — 16/16; regresion Python del contrato,
pipeline y prompts — 26 aprobados; `git diff --check` — limpio. La matriz
registra 10 de 49 suites (6 completas, 4 parciales), 151 de 152
comprobaciones enlazadas; 39 suites aun sin registro.

`review-integrity.tests.ps1` queda parcialmente mapeada: snapshot y restauracion
del contenido, indice Git, referencias, worktree/target incluso tras excepcion,
integridad del verificador, claims y renombres. Cuatro comprobaciones se
mantienen sin equivalencia exacta: el agente Python no recibe Git de solo
lectura; los claims Python difieren en el registro de `faltan/sobran` y
feedback; y la fixture de cambios previos con claims completos aun requiere
un caso dedicado. Durante la prueba de renombre se detecto que Git rechaza
`git add --all` con pathspec de un origen ya eliminado bajo
`--literal-pathspecs`; `Repository.commit_build` ahora separa archivos
existentes y eliminaciones, aplicando `git update-index --remove` a estas
ultimas. Verificacion: `review-integrity.tests.ps1` — 23/23; regresion Python
de claims/renombre y `test_pipeline_repository.py` — 19 aprobados; contrato
completo de paridad — 1 aprobado; `git diff --check` — limpio. Estado en ese
bloque: 11 de 49 suites en la matriz (6 completas, 5 parciales), con 159 de
175 comprobaciones enlazadas y 38 suites sin registro. El motor Python sigue
experimental; no se habilita el corte ni se ejecutan proveedores reales.

La suite Node
`contrast.test.js` revela que el inventario no detectaba titulos de prueba
entre backticks: se corrigio el extractor y ahora detecta sus seis pruebas
nombradas (12 ejecuciones claro/oscuro). Su regresion Node paso 12/12; el
contrato congelado se regenero y `test_contracts.py` lo verifica. El corte y el selector siguen
bloqueados.

`reviewer-independence.tests.ps1` queda parcialmente mapeada: la cobertura
Python comprueba que feedback previo llega al builder y que ni la salida del
builder, ni mensajes de commit, feedback previo o logs de tests contaminan
los prompts del reviewer/verifier; tambien comprueba spec aprobada, diff real,
herramientas de lectura y retorno de findings confirmados al builder. Se dejan
sin equivalencia exacta dos diferencias intencionales: Python presenta el
comando de tests, no resultados certificados previos, y bloquea un diff mayor
que `MaxDiffChars` en vez de truncarlo. Verificacion: `reviewer-independence.tests.ps1`
— aprobada; regresion Python dirigida + contrato — 4 aprobados;
`git diff --check` — limpio. Estado P6: 12 de 49 suites (6 completas,
6 parciales), 166 de 184 comprobaciones enlazadas; 18 sin equivalencia y
37 suites sin registrar. El motor sigue experimental, sin llamadas reales ni
corte de produccion.

La suite Node `salida.test.js` queda parcialmente mapeada: el runtime Python
produce una salida de cola vacia legible (en espera/manual/fase/dependencia)
en vez de volcar JSON, y el E2E verifica que las lineas de tarea cerrada se
separan y muestran sin JSON ni estado ficticio «en marcha». Los estados de UI
que pertenecen al renderer Node, el escape HTML y la accion de publicar
permanecen sin equivalencia Python; tampoco se crean enlaces PR ficticios.
Verificacion: `salida.test.js` — 8/8; regresion Python runtime dirigida —
3 aprobados; contrato de paridad — 1 aprobado; `git diff --check` — limpio.
Estado P6: 13 de 49 suites (6 completas, 7 parciales), 169 de 192
comprobaciones enlazadas; 23 sin equivalencia y 36 suites sin registro. Sin
proveedores reales ni habilitacion de `Engine=py`.

La suite `server.test.js` queda completamente enlazada: rutas de Diseño y
Desarrollo, autorización, alta/carga de documentos, handoff idempotente,
documentos/wiki, chat, tutorial y paginación. Se añadieron pruebas Python para
los recursos públicos sin credenciales de IA, la autorización de carga,
consultas profundas del índice, alertas/dudas de Diseño y la repetición del
handoff sin duplicados. La suite Node `server.test.js` pasó 24/24; la
regresión Python de APIs, contratos enlazados, configuración y documentos
pasó 202 pruebas con 2 omitidas por privilegios de symlink no disponibles en
Windows; `git diff --check` pasó. Estado P6: 14 de 49 suites (7 completas,
7 parciales), 193 de 216 comprobaciones enlazadas; 23 sin equivalencia y
35 suites sin registro. No se ejecutan proveedores reales ni se habilita
`Engine=py`.

`ampliacion.test.js` queda parcial: Python verifica títulos y metadatos de
dudas, extracción FR/RF con línea, resolución de dudas y los títulos cortos
de plantillas/prompts. Las utilidades de renderizado HTML/chips/editor y el
helper Node que acepta rutas absolutas bajo una unión no tienen equivalente
Python y quedan documentados como diferencias, no como paridad. Verificación:
`ampliacion.test.js` — 11/11; regresión Python de vistas, registros, Markdown
y contrato — 43 aprobadas, 1 omitida por privilegio de symlink no disponible
en Windows; `git diff --check` — limpio. Estado P6: 15 de 49 suites
(7 completas, 8 parciales), 198 de 227 comprobaciones enlazadas; 29 sin
equivalencia y 34 suites sin registro. No se habilita `Engine=py`.

`api-runner.test.js` queda parcial: Python ya cubre rondas de herramientas
allowlist, bloqueo de lectura/escritura de metadatos Git y errores API
sanitizados con uso desconocido en 429. Se dejan sin equivalencia la prueba
agregada de los cuatro protocolos y la integración del proveedor API elegido
desde el pipeline, porque no hay una prueba Python end-to-end equivalente.
Verificación: `api-runner.test.js` — 5/5, usando solo servidores HTTP
locales; regresión Python de proveedores y contrato — 70 aprobadas;
`git diff --check` — limpio. Estado P6: 16 de 49 suites (7 completas,
9 parciales), 201 de 232 comprobaciones enlazadas; 31 diferencias explícitas
y 33 suites sin registro. No se usaron proveedores reales ni se gastó cuota.

`chat-context.tests.ps1` queda parcial: Python preserva BOM y registro final
sin salto, rechaza historiales parciales y procesa registros mayores de 64 KiB.
El límite de contexto difiere intencionadamente (12 mensajes previos en Python
frente a 13 en la suite legacy) y permanece sin equivalencia. Verificación:
`chat-context.tests.ps1` — 4/4; regresión Python dirigida de chat/historial y
contrato — 6 aprobadas; `git diff --check` — limpio. Estado P6: 17 de 49
suites (7 completas, 10 parciales), 204 de 236 comprobaciones enlazadas;
32 diferencias explícitas y 32 suites sin registro. Sin proveedores reales,
cuota ni habilitación de `Engine=py`.

`chat.test.js` queda parcial: Python cubre validación de mensajes y bloques,
lectura/aplicación confirmada de propuestas, errores de historial, enlaces y
apéndices JSONL. El renderer del diff y el envío del formulario son del cliente
compartido; además, el endpoint Python de aplicación no liga la solicitud a la
versión del historial mostrada antes de confirmar, por lo que esa aserción queda
sin equivalencia y requiere revisión antes de afirmar paridad de propuestas
obsoletas. Verificación: `node --test --test-timeout=30000
engine/tests/chat.test.js` — 8/8; `python -m pytest
engine\python\tests\test_chat_runtime.py engine\python\tests\test_chat_apply.py
engine\python\tests\test_chat_history.py engine\python\tests\test_parity_contract.py
-q --tb=short -x` — 85 aprobadas, 1 omitida por privilegio symlink no disponible
en Windows. Estado P6: 18 de 49 suites (7 completas, 11 parciales), 209 de 244
comprobaciones enlazadas; 35 diferencias explícitas y 31 suites sin registro.
Sin proveedores reales, cuota ni habilitación de `Engine=py`.

`console.test.js` queda parcial: Python prueba el contrato de acciones, la vista
previa y los cambios obsoletos de proveedor, la validación/auth, el sondeo y la
parada de trabajos, y el catálogo de prompts. No se declara paridad para el
renderer de confirmación, clasificación visual de facturación, propagación del
registro al entorno hijo ni los constructores de comandos PowerShell. La acción
remota `publicar` sigue ausente intencionadamente. Verificación:
`node --test --test-timeout=30000 engine/tests/console.test.js` — 17/17;
`python -m pytest engine\python\tests\test_console_jobs.py
engine\python\tests\test_chat_runtime.py engine\python\tests\test_vault_runtime.py
engine\python\tests\test_project_commands.py engine\python\tests\test_api.py
engine\python\tests\test_parity_contract.py -q --tb=short -x` — 111 aprobadas.
Estado P6: 19 de 49 suites (7 completas, 12 parciales), 219 de 261
comprobaciones enlazadas; 42 diferencias explícitas y 30 suites sin registro.
Sin proveedores reales, cuota ni habilitación de `Engine=py`.

`contrast.test.js` queda parcial por pertenecer a la capa de presentación: sus
6 comprobaciones (cada una aplicada a tema claro y oscuro) de tokens CSS y
contraste WCAG no tienen equivalente en el runtime Python, que no renderiza ni define el CSS del
dashboard. Se mantienen como cobertura de interfaz, sin fingir paridad del
motor. Verificación: `node --test --test-timeout=30000
engine/tests/contrast.test.js` — 12/12; `python -m pytest
engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada.
Estado P6: 20 de 49 suites (7 completas, 13 parciales),
219 de 267 comprobaciones enlazadas; 48 diferencias explícitas y 29 suites sin
registro. Sin proveedores reales, cuota ni habilitación de `Engine=py`.

`core.tests.ps1` ya estaba registrada en la matriz; esta revalidación confirmó
su suite y reforzó el vínculo de la aserción de reintento del gate. Se mantienen
las diferencias para metadata de agentes en `status`, procesos descendientes
huérfanos, `ErrorRecord` y versiones de agentes en la bitácora de cierre. Verificación:
`powershell -NoProfile -NonInteractive -File engine\tests\core.tests.ps1` —
32/32; `python -m pytest engine\python\tests\test_providers.py::test_core_prompt_templates_are_versioned_and_security_scoped
engine\python\tests\test_providers.py::test_prompt_version_and_additive_override
engine\python\tests\test_core_selection.py::test_queue_orders_tasks_ignores_template_and_preserves_risk
engine\python\tests\test_pipeline.py::test_gate_failure_retries_before_exhausting_round_limit
engine\python\tests\test_pipeline.py::test_gate_failure_retries_then_blocks_and_timeout_is_real
engine\python\tests\test_pipeline.py::test_bootstrap_runs_before_tests_without_modifying_reviewed_tree
engine\python\tests\test_project_commands.py::test_tests_timeout_reaps_owned_command_without_success
engine\python\tests\test_pipeline_repository.py::test_worktree_idempotence_and_existing_branch_recovery
engine\python\tests\test_pipeline.py::test_claims_incomplete_with_uncommitted_changes_retries
engine\python\tests\test_pipeline.py::test_native_end_to_end_has_real_review_gate_merge_and_audit
-q --tb=short` — 10 aprobadas en 328,50 s; contrato de paridad — 1 aprobada.
P6 permanece en 20 de 49 suites (7 completas, 13 parciales), 219 de 267
comprobaciones enlazadas; 48 diferencias explícitas y 29 suites sin registro.
Sin proveedores reales, cuota ni habilitación de `Engine=py`.

`document-index.test.js` queda parcial: seis de siete comprobaciones se enlazan
con pruebas Python. Node 7/7 con un fixture sintético de 721 documentos; la
regresión Python focalizada pasó 19/19 y el contrato de paridad 1/1. Se añadieron pruebas de paginación,
reconstrucción, cambios externos, Unicode/FTS, exclusión de archivos grandes,
migración de esquema 1 y propiedad de tareas compartidas. El servicio worker
persistente y su ciclo de conexiones no tienen equivalente Python. Comandos:
`node --test --test-timeout=120000 engine\tests\document-index.test.js`;
`python -m pytest engine\python\tests\test_document_index.py engine\python\tests\test_development.py::test_shared_indexed_queue_excludes_foreign_waiting_tasks engine\python\tests\test_traceability.py::test_oversized_structured_note_never_becomes_a_successful_empty_model -q --tb=short`;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`.
P6 queda en 21/49 suites (7 completas, 14 parciales), 225/274
comprobaciones enlazadas; 49 diferencias explícitas y 28 suites sin registro.
Sin proveedores reales, cuota ni habilitación de `Engine=py`.

`editor-unico.test.js` queda parcial: sus cinco comprobaciones prueban el
renderer compartido (delegación `data-md`, navegación, pestañas y estado de
editor), no el runtime Python. Node 5/5; regresión de API documental Python
9/9, sin contarla como equivalencia de UI; contrato de paridad 1/1.
Comandos: `node --test --test-timeout=120000
engine\tests\editor-unico.test.js`; `python -m pytest
engine\python\tests\test_document_views.py -q --tb=short`; `python -m pytest
engine\python\tests\test_parity_contract.py -q --tb=short`.
P6 queda en 22/49 suites (7 completas, 15 parciales), 225/279 comprobaciones
enlazadas; 54 diferencias explícitas y 27 suites sin registro. Sin proveedores
reales, cuota ni habilitación de `Engine=py`.

`estado.test.js` queda parcial: nueve de diez comprobaciones enlazadas. Node
10/10; regresión Python enfocada 64/64 y contrato de paridad 1/1. Se añadieron
comparación exacta de normalización de fases, 404 para proyecto inexistente y
cobertura de autenticación, origen, validación, efectos y formato de partes.
La caché de snapshots Git de Node (por firma, hasta 30 s) queda como diferencia:
Python recalcula la auditoría en cada petición. Comandos:
`node --test --test-timeout=120000 engine\tests\estado.test.js`;
`python -m pytest engine\python\tests\test_records.py engine\python\tests\test_declared_status.py engine\python\tests\test_project_state.py engine\python\tests\test_progress_parts.py engine\python\tests\test_parity_contract.py -q --tb=short`;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`;
`git diff --check`.
P6 queda en 23/49 suites (7 completas, 16 parciales), 234/289 comprobaciones
enlazadas; 55 diferencias explícitas y 26 suites sin registro. Sin proveedores
reales, cuota ni habilitación de `Engine=py`.

`github-workflows.test.js` queda parcial: sus tres comprobaciones no tienen
equivalente en el runtime Python porque cubren una acción GitHub Actions, el
procesamiento de referencias PR/incidencia y la configuración de CI/distribución.
La consulta Python `ci-status` no implementa esos contratos. Node 3/3 con API
GitHub simulada; contrato de paridad 1/1; `git diff --check` limpio. Comandos:
`node --test --test-timeout=120000 engine\tests\github-workflows.test.js`;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`;
`git diff --check`.
P6 queda en 24/49 suites (7 completas, 17 parciales), 234/292 comprobaciones
enlazadas; 58 diferencias explícitas y 25 suites sin registro. Sin llamadas
reales a GitHub, proveedores ni cuota; `Engine=py` sigue deshabilitado.

`history-index.test.js` queda verificada: las cuatro comprobaciones se enlazan
con pruebas Python. Node 4/4; regresión Python de historial/contrato: 50
aprobadas y 1 omitida por privilegio symlink no disponible en Windows. Se
verifican ordinales estables, anexado idempotente, líneas parciales/corruptas,
truncado/reemplazo, agregación de uso y límites de eventos/ejecuciones.
Comandos:
`node --test --test-timeout=120000 engine\tests\history-index.test.js`;
`python -m pytest engine\python\tests\test_history_index.py engine\python\tests\test_chat_history.py engine\python\tests\test_parity_contract.py -q --tb=short`;
`git diff --check`.
P6 queda en 25/49 suites (8 completas, 17 parciales), 238/296 comprobaciones
enlazadas; 58 diferencias explícitas y 24 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

`issue-reference.tests.ps1` queda parcial: sus siete aserciones se registran
ahora por nombre, pero ninguna tiene equivalente en Python. Comprueban la
referencia cualificada, la forma corta del repositorio local, issues externas,
ausencia de vínculo y rechazo de URL de PR/host ajeno/número cero. Python no
publica commits o PR ni transforma referencias de tareas para cierres; la
importación de issues de solo lectura no sustituye ese contrato. PowerShell
7/7, sin operaciones remotas; contrato de paridad 1/1; `git diff --check`
limpio. Comandos:
`powershell -NoProfile -NonInteractive -File engine\tests\issue-reference.tests.ps1`;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`;
`git diff --check`.
P6 queda en 26/49 suites (8 completas, 18 parciales), 238/303 comprobaciones
enlazadas; 65 diferencias explícitas y 23 suites sin registro. Sin GitHub real,
proveedores ni cuota; `Engine=py` sigue deshabilitado.

`live.test.js` queda verificada: seis de seis aserciones enlazadas con Python.
Node 6/6; `test_activity.py` 11/11; contrato de paridad 1/1; `git diff
--check` limpio. Se cubren humanización de herramientas, actividad vacía y en
curso, llamada más reciente, pausa/etapa del motor y resumen HTTP/404; la prueba
HTTP también verifica ingestión incremental, estado inválido y autenticación.
Comandos:
`node --test --test-timeout=120000 engine\tests\live.test.js`;
`python -m pytest engine\python\tests\test_activity.py -q --tb=short`;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`;
`git diff --check`.
P6 queda en 28/49 suites (10 completas, 18 parciales), 248/313 comprobaciones
enlazadas; 65 diferencias explícitas y 21 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `mdstore.test.js` verificado: lectura y escritura confinadas a Markdown
de la bóveda, guardado con copia previa y control de versión, creación de
borradores no destructiva, duplicado, búsqueda, backlinks y renombrado que
actualiza wikilinks. El contrato agrupa varias pruebas Python para la aserción
compuesta de operaciones documentales; no atribuye la cobertura de API a la UI.
Verificación:
`node --test --test-timeout=120000 engine\tests\mdstore.test.js` — 4/4;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_markdown.py engine\python\tests\test_document_index.py -q` — 37 aprobadas, 1 omitida por privilegio de symlink no disponible en Windows;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`;
`git diff --check`.
P6 queda en 28/49 suites (10 verificadas, 18 parciales), 248/313 aserciones
enlazadas, 65 diferencias explícitas y 21 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `methodology.test.js` parcial: Node 7/7. Sus contratos de plantillas,
confirmaciones, filtros por fase, resumen de planes/hallazgos y paginación
validan contenido compartido y funciones del renderer JavaScript. No se
atribuyen como paridad Python: el runtime no implementa diálogos, chips,
presentación HTML ni controles de página. Las pruebas Python adyacentes de
creación, prompts, datos de Diseño/objetos y acciones se ejecutaron por
separado; no sustituyen esos contratos visuales.
Verificación:
`node --test --test-timeout=120000 engine\tests\methodology.test.js` — 7/7;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_design.py::test_complete_native_design_http_matches_node_phases_pages_quality_and_scopes engine\python\tests\test_objects.py::test_authenticated_object_http_pages_filters_and_legacy_full_shape_match_node_server engine\python\tests\test_task_actions.py::test_all_seven_preview_effects_match_legacy_without_writing_notes engine\python\tests\test_design_writes.py::test_four_native_creations_match_legacy_templates engine\python\tests\test_providers.py::test_core_prompt_templates_are_versioned_and_security_scoped -q --tb=short` — 9 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada;
`git diff --check` — limpio.
P6 queda en 29/49 suites (10 verificadas, 19 parciales), 248/320 aserciones
enlazadas; 72 diferencias explícitas y 20 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `mutation-recovery.test.js` parcial: Node 7/7. La suite valida el flujo
de confirmación del navegador para recuperar una mutación pendiente. Python sí
prueba el estado del journal, la propiedad de la marca, el token de transacción
y el rechazo de conflictos en sus endpoints; esos tests no implementan la
confirmación, cancelación, avisos ni propagación de errores del cliente.
Verificación:
`node --test --test-timeout=120000 engine\tests\mutation-recovery.test.js` — 7/7;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_task_actions.py::test_reviewed_recovery_survives_losing_the_original_http_body engine\python\tests\test_task_actions.py::test_completed_journal_does_not_claim_another_projects_pending_marker engine\python\tests\test_task_actions.py::test_http_recovers_interrupted_change_with_the_same_request -q --tb=short` — 3 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada;
`git diff --check`.
P6 queda en 30/49 suites (10 verificadas, 20 parciales), 248/325 aserciones
enlazadas; 77 diferencias explícitas y 19 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `nav.test.js` parcial: Node 4/4. Sus cuatro aserciones cubren
validación de destinos, atributos HTML/IDs, tipo de ficha y wikilinks,
frontmatter y esquema en el cliente. Python tiene pruebas adyacentes de
resolución y vistas de wiki, pero no equivalen a los helpers ni al renderer;
las cuatro se mantienen como diferencias explícitas.
Verificación:
`node --test --test-timeout=120000 engine\tests\nav.test.js` — 4/4;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_document_index.py::test_index_reconciliation_pagination_literals_and_ambiguity engine\python\tests\test_document_views.py::test_native_wiki_groups_keep_frontmatter_separate_and_direct_notes_only -q --tb=short` — 2 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada;
`git diff --check`.
P6 queda en 31/49 suites (10 verificadas, 21 parciales), 248/329 aserciones
enlazadas; 81 diferencias explícitas y 18 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `newproject.test.js` parcial: Node 16/16 en fixtures temporales. Siete
de sus 16 aserciones quedan enlazadas a pruebas Python de adopción/repositorio,
validación sin escrituras, autenticación/errores y aislamiento de bóveda
compartida. Las nueve diferencias restantes cubren detalles del preflight,
contenido del prompt, grupos Wiki y ruta real de la ficha que Python no prueba
en la misma capa. Verificación:
`node --test --test-timeout=120000 engine\tests\newproject.test.js` — 16/16;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_project_creation.py engine\python\tests\test_document_views.py::test_native_wiki_groups_keep_frontmatter_separate_and_direct_notes_only engine\python\tests\test_document_views.py::test_fixed_documents_and_guides_use_allowlists_and_report_missing_files engine\python\tests\test_core_selection.py::test_shared_vault_selects_only_owned_tasks_and_reports_skipped_rows engine\python\tests\test_development.py::test_shared_indexed_queue_excludes_foreign_waiting_tasks engine\python\tests\test_development.py::test_complete_development_http_without_git_matches_real_node_server engine\python\tests\test_api.py::test_write_token_type_and_streamed_body_bounds -q --tb=short` — 32 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada;
`git diff --check`.
P6 queda en 33/49 suites (10 verificadas, 23 parciales), 273/371 aserciones
enlazadas; 98 diferencias explícitas y 16 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `objetos.test.js` parcial: Node 26/26. Dieciocho de sus 26 grupos
quedan enlazados con pruebas Python de modelos, filtros/paginación, fichas,
prioridad y acciones. Ocho diferencias mantienen explícitos los gaps de
descarte/restauración masiva, devolución con proyección del handoff, estados
de espera con TEC, entorno manual y cierre manual con todos sus efectos.
Se añadieron pruebas Python para proyecto desconocido en objetos/fichas y
para que estado corrupto también bloquee el descarte sin modificar la bóveda.
Verificación:
`node --test --test-timeout=120000 engine\tests\objetos.test.js` — 26/26;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_objects.py engine\python\tests\test_details.py engine\python\tests\test_records.py engine\python\tests\test_core_selection.py engine\python\tests\test_design.py engine\python\tests\test_task_actions.py engine\python\tests\test_development.py -q --tb=short` — 151 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada;
`git diff --check`.

Bloque `offline-package.test.js` parcial: Node 13/13 en la repetición completa.
Sus 13 grupos quedan como diferencias porque Python solo sondea un runtime ZIP,
no implementa el paquete instalable de la aplicación, su firma, desinstalador
ni actualización offline. El primer run tuvo un `EPERM` transitorio al renombrar
un directorio en Windows; el caso aislado y el rerun completo pasaron. `test_packaging.py`
pasó 10/10, pero no es equivalente por cubrir otra capa. Verificación:
`node --test --test-timeout=120000 engine\tests\offline-package.test.js` — 13/13
en la repetición; `$env:PYTHONPATH='engine\python\src'; python -m pytest
engine\python\tests\test_packaging.py -q --tb=short` — 10 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada;
`git diff --check`.
P6 queda en 34/49 suites (10 verificadas, 24 parciales), 273/384 aserciones
enlazadas; 111 diferencias explícitas y 15 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `optional-agents.tests.ps1` parcial: PowerShell 63/63 sin llamadas IA.
Diez de sus 18 grupos se enlazan con contratos de salida JSON, opt-in,
propuestas sin aplicación, versión del prompt y permisos de solo lectura.
Ocho diferencias cubren texto libre, metadatos del modelo, contexto de bóveda,
estado/no escritura end-to-end, rechazo y reintento integrados y coherencia
SemVer/tipo. Verificación:
`powershell -NoProfile -NonInteractive -File engine\tests\optional-agents.tests.ps1` — 63/63;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_cli_advisors.py engine\python\tests\test_cli.py::test_advisor_requires_cost_confirmation_and_validates_its_read_only_result engine\python\tests\test_providers.py::test_read_only_roles_never_receive_write_git_or_shell engine\python\tests\test_providers.py::test_prompt_version_and_additive_override engine\python\tests\test_parity_contract.py -q --tb=short` — 22 aprobadas;
`git diff --check`.
P6 queda en 35/49 suites (10 verificadas, 25 parciales), 283/402 aserciones
enlazadas; 119 diferencias explícitas y 14 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `pilot-e2e.tests.ps1` parcial: simulación PowerShell 32/32, con
proyecto y Git temporales, agentes falsos y sin cuota. Once de sus 32 grupos
se enlazan con pruebas Python de puerta de fase/dependencias/spec, riesgo alto,
reintento/bloqueo del gate, pausa y fin de pipeline. Veintiuna diferencias
conservan explícitos los contratos de CLI PowerShell, lote exacto, logs/
bitácora, pruebas sobre `main` y ciclo de copia/restauración/reanudación.
Verificación:
`powershell -NoProfile -NonInteractive -File engine\tests\pilot-e2e.tests.ps1` — 32/32;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_core_selection.py::test_phase_gate_counts_open_waiting_and_blocked_tasks_and_releases_closed_phases engine\python\tests\test_core_selection.py::test_dependency_gate_skips_ready_predecessor_and_releases_only_resolved_dependencies engine\python\tests\test_core_selection.py::test_draft_spec_waits_without_blocking_next_task_or_disappearing engine\python\tests\test_core_selection.py::test_linked_approved_spec_starts_at_build_with_design_origin engine\python\tests\test_pipeline_runtime.py::test_native_runner_reviews_and_tests_but_preserves_high_risk_branch engine\python\tests\test_pipeline.py::test_high_declared_risk_never_merges_or_publishes engine\python\tests\test_pipeline.py::test_gate_failure_retries_before_exhausting_round_limit engine\python\tests\test_pipeline.py::test_gate_failure_retries_then_blocks_and_timeout_is_real engine\python\tests\test_pipeline.py::test_native_end_to_end_has_real_review_gate_merge_and_audit engine\python\tests\test_pipeline.py::test_provider_pause_preserves_stage_round_and_changes engine\python\tests\test_parity_contract.py -q --tb=short` — 15 aprobadas;
`git diff --check`.
P6 queda en 36/49 suites (10 verificadas, 26 parciales), 294/434 aserciones
enlazadas; 140 diferencias explícitas y 13 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `plegables.test.js` parcial: Node 3/3. Las tres comprobaciones quedan
como diferencias respecto al runtime Python porque cubren interacciones del
renderer (estado de tarjetas, repetición de teclado) y layout CSS, no lógica
del motor. Se conservan en su suite de UI; no se atribuye paridad por compartir
el dashboard. Verificación:
`node --test --test-timeout=120000 engine\tests\plegables.test.js` — 3/3;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada;
`git diff --check`.
P6 queda en 37/49 suites (10 verificadas, 27 parciales), 294/437 aserciones
enlazadas; 143 diferencias explícitas y 12 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `pr.tests.ps1` parcial: la simulación legacy pasó 28/28 con remoto bare
temporal y `gh` falso. Se enlazan cinco aserciones sobre resultado/URL del PR,
publicación draft y conservación del target; 23 diferencias mantienen sin
equivalencia el push integrado, argumentos/cuerpo, estados del worktree, rutas
de AutoPR y remoto ausente/fallido, y referencias de cierre de issues.
Verificación:
`powershell -NoProfile -NonInteractive -File engine\tests\pr.tests.ps1` — 28/28;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_publication.py engine\python\tests\test_pipeline.py -q --tb=short` — 53 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada.
La simulación solo usó fixtures temporales y no modificó los remotos del checkout,
ni publicó en GitHub ni consumió cuota.
P6 queda en 38/49 suites (10 verificadas, 28 parciales), 299/465 aserciones
enlazadas; 166 diferencias explícitas y 11 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `project-backup.test.js` parcial: Node pasó 10/10. Las diez aserciones
pertenecen al backup/restauración completa del proyecto y a la inspección
segura de su layout Git, capacidades sin equivalente Python. Las pruebas Python
de snapshots de repositorio (15/15) validan recuperación de otra capa, por lo
que no se enlazan como sustituto. La suite solo creó repositorios sintéticos
temporales; sus referencias `origin`/`PrRemote` no afectan clones reales.
Verificación:
`node --test --test-timeout=120000 engine\tests\project-backup.test.js` — 10/10;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_pipeline_repository.py -q --tb=short` — 15 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada.
P6 queda en 39/49 suites (10 verificadas, 29 parciales), 299/475 aserciones
enlazadas; 176 diferencias explícitas y 10 suites sin registro. Sin proyectos
reales, proveedores ni cuota; `Engine=py` sigue deshabilitado.

Bloque `provconfig.test.js` parcial: Node pasó 3/3. Las tres comprobaciones
validan HTML del renderer (aviso de privacidad y visibilidad condicional de
asignaciones); las pruebas Python de configuración cubren API/almacenamiento,
no equivalencia visual, así que quedan sin enlace.
Verificación:
`node --test --test-timeout=120000 engine\tests\provconfig.test.js` — 3/3;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada.
Antes del bloque `proveedores-store.test.js`, P6 estaba en 40/49 suites
(10 verificadas, 30 parciales), 299/478 aserciones enlazadas; 179 diferencias
explícitas y 9 suites sin registro. Sin proyectos reales, proveedores ni cuota;
`Engine=py` sigue deshabilitado.

Bloque `proveedores-store.test.js` parcial: Node pasó 10/10. Se enlazan seis
aserciones sobre cifrado/listado, edición vacía, validación, URL HTTPS,
concurrencia y asignación PSD1; quedan cuatro diferencias de renderer,
idempotencia de migración y valores/formulario de límites. Se corrigió la
asignación vacía para retirar `Providers` y `ProviderFallback` del PSD1,
preservando comentarios, BOM/CRLF, `AutoPR`, `PrRemote` y otras propiedades.
Verificación:
`node --test --test-timeout=120000 engine\tests\proveedores-store.test.js` — 10/10;
`python -m pytest engine\python\tests\test_provider_api.py engine\python\tests\test_project_settings.py engine\python\tests\test_dpapi.py engine\python\tests\test_parity_contract.py -q --tb=short` — 70 aprobados, 1 omitido por privilegio symlink Windows.
P6 queda en 41/49 suites (10 verificadas, 31 parciales), 305/488 aserciones
enlazadas; 183 diferencias explícitas y 8 suites sin registro. Sin proveedores
reales ni cuota; `Engine=py` sigue deshabilitado.

Bloque `providers.tests.ps1` parcial: PowerShell pasó 27/27 con CLI falsos.
Se enlazan 22 aserciones; cinco diferencias siguen explícitas: Python conserva
el coste Codex como desconocido en vez de cero, no emite eventos live.jsonl
desde el proveedor, deniega shell en Copilot en lugar de traducir permisos
`Bash(git:*)`, y no tiene una regresión agregada de las cuatro acciones. Se
añadió el registro de `premiumRequests`, el alias personalizado en el uso y
pruebas de DPAPI, argumentos y fallback agotado. Verificación:
`powershell -NoProfile -NonInteractive -File engine\tests\providers.tests.ps1`
— 27/27;
`python -m pytest engine\python\tests\test_providers.py engine\python\tests\test_provider_registry.py engine\python\tests\test_provider_api.py engine\python\tests\test_chat_runtime.py engine\python\tests\test_queries.py engine\python\tests\test_vault_runtime.py engine\python\tests\test_history_index.py -q --tb=short`
— 219 aprobados, 1 omitido por symlink Windows;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`
— 1 aprobado. Todo con datos sintéticos, sin proveedores reales ni cuota.
P6 queda en 42/49 suites (10 verificadas, 32 parciales), 327/515 aserciones
enlazadas; 188 diferencias explícitas y 7 suites sin registro.

Bloque `publish.tests.ps1` parcial: PowerShell pasó 21/21 usando remoto bare
temporal y `gh` falso. Se enlazan cinco aserciones: push de la rama de tarea,
creación del PR draft sobre `main`, URL devuelta y conservación de `main`.
Dieciséis diferencias mantienen explícitos el modo simulación, referencias
`Closes`, selección de tareas, apilado automático, mensajes de reparación de
remoto y la política legacy de `AutoMergeBajo`; Python no la activa ni fusiona.
Verificación:
`powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File engine\tests\publish.tests.ps1`
— 21/21;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_publication.py -q --tb=short`
— 9 aprobadas;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`
— 1 aprobada. El test añadido usa Git local bare y `gh` falso; no publica,
modifica remotos existentes, AutoPR/PrRemote, invoca proveedores ni consume cuota.
P6 queda en 43/49 suites (10 verificadas, 33 parciales), 332/536 aserciones
enlazadas; 204 diferencias explícitas y 6 suites sin registro. `Engine=py`
sigue deshabilitado.

Bloque `resilience.tests.ps1` verificado: PowerShell pasó 20/20 con proveedor y
CLI falsos. Las 20 aserciones se enlazan a pruebas Python de pausa por cuota,
reanudación en la misma etapa, clasificación de auth, reintentos del builder,
bloqueo/limpieza de tarea y timeout que termina el proceso sin efecto tardío.
Verificación:
`powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File engine\tests\resilience.tests.ps1`
— 20/20;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_pipeline.py::test_provider_pause_preserves_stage_round_and_changes engine\python\tests\test_pipeline.py::test_review_pause_preserves_stage_and_resumes_to_gate engine\python\tests\test_pipeline.py::test_build_claims_without_file_list_exhaust_and_block engine\python\tests\test_pipeline.py::test_builder_retries_until_round_limit_then_cleans_blocked_task engine\python\tests\test_providers.py::test_unstructured_cli_issue_is_pause_not_success engine\python\tests\test_providers.py::test_cli_real_subprocess_and_timeout_use_fakes_only -q --tb=short`
— 10 aprobadas;
`$env:PYTHONPATH='engine\python\src'; python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`
— 1 aprobada. Sin llamadas a proveedores, cuota, red ni cambios a remotos.
P6 queda en 44/49 suites (11 verificadas, 33 parciales), 352/556 aserciones
enlazadas; 204 diferencias explícitas y 5 suites sin registro. `Engine=py`
sigue deshabilitado.

Bloque `traza.test.js` verificado: Node pasó 9/9. Las nueve aserciones quedan
enlazadas con pruebas Python de lectura de RF, agregación por fase, tareas de
cola, specs autogeneradas, clasificación/orden de huecos, proyecto vacío y
respuesta HTTP; se añadieron checks explícitos de RF cubierto, spec aprobada sin
tareas y contador de huecos en `/api/estado`.
Verificación:
`node --test --test-timeout=120000 engine\tests\traza.test.js` — 9/9;
`python -m pytest engine\python\tests\test_traceability.py engine\python\tests\test_project_state.py::test_authenticated_full_state_and_parts_match_real_node_http engine\python\tests\test_parity_contract.py -q`
— 12 aprobadas. Solo fixtures locales; sin proveedores ni cuota.
P6 queda en 45/49 suites (12 verificadas, 33 parciales), 361/565 aserciones
enlazadas; 204 diferencias explícitas y 4 suites sin registro. `Engine=py`
sigue deshabilitado.

Bloque `tutorial-demo.test.js` parcial: Node pasó 9/9; Python pasó 18/18 y el
contrato 1/1. Ocho aserciones se enlazan: autorización, diseño/dependencias,
simulación local y cierre, pausa/reanudación, diff de chat, regeneración y
retirada. Diferencia explícita: Python rechaza el demo preexistente no propio
en vez de moverlo automáticamente a respaldo.
Verificación:
`node --test --test-timeout=120000 engine\tests\tutorial-demo.test.js` — 9/9;
`python -m pytest engine\python\tests\test_tutorial_demo.py -q` — 18 aprobadas
en 126.63 s;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`
— 1 aprobada. Solo fixtures temporales y Git local; sin proveedores ni cuota.
P6 queda en 46/49 suites (12 verificadas, 34 parciales), 369/565 aserciones
enlazadas; 205 diferencias explícitas y 3 suites sin registro. `Engine=py`
sigue deshabilitado.

Bloque `tutorial.test.js` parcial: Node pasó 6/6; Python diagnostics 5/5 y
contrato 1/1. Se enlaza la protección del diagnóstico (descubre comandos con
dobles, no ejecuta proveedores ni expone rutas). Las cinco diferencias son del
cliente: etiqueta de runtime, pasos/comprobaciones, avance del tutorial y
persistencia local versionada.
Verificación:
`node --test --test-timeout=120000 engine\tests\tutorial.test.js` — 6/6;
`python -m pytest engine\python\tests\test_diagnostics.py -q` — 5 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short`
— 1 aprobada. Sin proveedores ni cuota.
P6 queda en 47/49 suites (12 verificadas, 35 parciales), 370/565 aserciones
enlazadas; 210 diferencias explícitas y 2 suites sin registro. `Engine=py`
sigue deshabilitado.

Bloque `usage.test.js` parcial: Node pasó 6/6. Cinco de sus seis grupos se
enlazan con el resumen Python, el proveedor por defecto, el historial vacío y
la recuperación HTTP; el formato monetario pertenece al renderer. Se conserva
como diferencia que `usageSummary` ignora líneas JSON rotas, mientras Python
rechaza una línea terminada inválida con 503 y preserva el índice; ambos
aceptan BOM. `usage.tests.ps1` pasó 20/20 comprobaciones con CLI falso y
directorio temporal aislado. Once de sus 19 grupos se enlazan con contratos de
proveedores Python; quedan explícitos el stub de agente, salida plana no medida,
campos de caché/vueltas, extracción de `modelUsage` del stream de Claude y la
emisión de eventos `live.jsonl`. No se invocaron proveedores reales ni se gastó
cuota.
Verificación:
`node --test --test-timeout=120000 engine\tests\usage.test.js` — 6/6;
`powershell -NoProfile -NonInteractive -File engine\tests\usage.tests.ps1 -TempRoot <temporal>` — 20/20;
`python -m pytest engine\python\tests\test_history_index.py -q --tb=short` — 21 aprobadas;
`python -m pytest engine\python\tests\test_project_state.py -q --tb=short` — 21 aprobadas;
`python -m pytest engine\python\tests\test_providers.py::test_codex_usage_records_tokens_with_unknown_cost engine\python\tests\test_providers.py::test_codex_review_contract_uses_fake_cli_and_validates_final_message engine\python\tests\test_providers.py::test_invalid_marker_retry_is_counted_and_recorded -q --tb=short` — 3 aprobadas;
`python -m pytest engine\python\tests\test_parity_contract.py -q --tb=short` — 1 aprobada.
P6 queda en 49/49 suites (12 verificadas, 37 parciales), 387/605 aserciones
enlazadas; 226 diferencias explícitas y ninguna suite sin registro. `Engine=py`
sigue deshabilitado.

`chat.test.js` ahora verifica que el boton envía el hash del historial completo
que se mostró. Node y Python comparan ese hash con los registros indexados
antes de guardar: si el historial cambió y el ordinal ahora apunta a otra
propuesta, responden 409 sin tocar el documento ni crear journal. Las rutas
inválidas siguen rechazándose antes de exigir un token de historial. Verificación:
`node --test --test-timeout=30000 engine\tests\chat.test.js` — 9/9;
`node --test --test-name-pattern="chat API paginates history"
--test-timeout=30000 engine\tests\server.test.js` — 1/1;
`python -m pytest engine\python\tests\test_chat_runtime.py
engine\python\tests\test_chat_apply.py engine\python\tests\test_chat_history.py
engine\python\tests\test_tutorial_demo.py engine\python\tests\test_parity_contract.py
engine\python\tests\test_contracts.py -q --tb=short -x` — 114 aprobadas,
1 omitida por privilegio symlink no disponible
en Windows. P6 se actualiza a
49/49 suites (12 verificadas, 37 parciales), 388/606 aserciones enlazadas;
226 diferencias explícitas y ninguna suite sin registro. Sin proveedores
reales ni cuota; `Engine=py` sigue deshabilitado.

P6 paridad, lote 1 (publicacion y PR): `factory_core.issue_reference`
(referencias `Closes` cualificadas), cierre de riesgo bajo con `Closes` en el
commit de merge, PR de riesgo alto con cuerpo y motivos legacy, notas
visibles sin remoto o con fallo de `gh`, worktree retirado tras merge o PR y
`factory publish [--publicar]` (simulacion, PR apilados, omision de tareas
manuales o con PR, AutoMergeBajo opcional). `pr.tests.ps1`,
`publish.tests.ps1` e `issue-reference.tests.ps1` pasan a verificadas con
`test_parity_publication.py`. Divergencias aprobadas por el titular: Python
sigue exigiendo permiso explicito de publicacion y remoto GitHub reconocido.
P6: 15 verificadas, 34 parciales, 426/606 aserciones enlazadas; 180
diferencias explicitas. `Engine=py` sigue deshabilitado.

P6 paridad, lote 2 (consumo y actividad de proveedores): `factory_core.live`
produce `.factory/live.jsonl` desde los CLI claude (stream-json), codex y
copilot (inicio/fin, herramientas, texto, detalle y cuota; nunca copia
resultados de herramientas). `usage.jsonl` guarda tokens de cache, vueltas y
`apiMs` desde `modelUsage`; codex prefiere el mensaje final de `-o` como el
legacy. Corregido el guardado de limites con decimales no exactos (0.29) y la
linea en blanco al anadir claves al psd1. `usage.tests.ps1` y
`providers.tests.ps1` pasan a verificadas (`test_parity_providers.py`).
Divergencias aprobadas: texto plano sin evento final falla cerrado, coste
codex desconocido es null, Copilot sin shell, y usage.jsonl corrupto da 503.
P6: 17 verificadas, 449/606 enlazadas, 158 diferencias explicitas.

P6 paridad, lote 3 (runner de punta a punta): `factory_core.runner` y
`factory run --project X [--max N] [--publicar-pr]` portan `run.ps1` (mismas
lineas, reanudacion al relanzar, codigos 0/2). El estado y la bitacora
registran version, hash y modelo de cada agente; el motivo de bloqueo sin
cambios y el feedback `diff_matches_claims` usan el texto legacy; `advise`
anade el modelo base y el contexto de la boveda. `test_parity_pilot.py`
reproduce el piloto F5.2 con `node --test` real. Todas las suites
PowerShell quedan verificadas salvo las 7 aserciones de copia/restauracion
de `pilot-e2e` (lote 4). P6: 25 verificadas, 490/606 enlazadas, 117
diferencias explicitas.

P6 paridad, lote 4 (copias y paquete portable): `factory_core.project_backup`
porta `project-backup.js` (copia offline, restauracion, inspeccion Git sin
mostrar URLs, reintento del renombrado final) y `factory_core.offline_package`
porta `offline-package.mjs` (build, verify, install, uninstall, firma Ed25519 y
actualizacion lado a lado). Mismo manifiesto y misma lista de permitidos: un
paquete construido por Node y por Python tiene el mismo SHA-256 y cada motor
restaura las copias del otro. El piloto Python ya copia, restaura y reanuda
en la copia restaurada. `cryptography` pasa a dependencia explicita. P6: 28
verificadas, 520/606 enlazadas, 87 diferencias explicitas. Lote 5 (panel, API,
consola con «Publicar», auditoría y workflows): 49/49 verificadas, 606/606 enlazadas,
21 divergencias aprobadas y documentadas. Lote 6: selector `Engine = 'ps'|'py'` por proyecto en `factory.psd1` (`run.ps1` delega en Python; por defecto sigue PowerShell). PowerShell no se retira.

### Requiere usuario

- La acción Node **Publicar en GitHub** no se expone en la consola Python
  experimental: ejecutarla escribe en un remoto. No portarla/activarla hasta
  recibir autorización expresa para ese alcance; mantener intactos AutoPR,
  PrRemote y los remotos configurados.
- **PR stack P6 en curso:** el PR [#31](https://github.com/littleGreen73/software-factory/pull/31)
  sigue abierto contra `integracion/python-engine`; el PR #33 está apilado
  encima. Su fallo de `feasibility` por inventario de suites se reparó en el
  commit `ac42c05`; los checks de #33 se están repitiendo. La nueva
  capa `feat/py-p6-chat-integrity` parte del commit del PR #33; no se publicará
  hasta que su base esté reparada y revalidada. Se excluye `propuestas/`.
- Cierre documental de P5: ya existe la bóveda local
  `Software-Factory-vault` bajo la raíz de bóvedas; la documentación de estado
  y validación está en borrador. Completarla y transferir su síntesis
  anonimizada a `Knowledge-vault` cuando P5 cierre; las síntesis de bloques P6
  ya transferidas no sustituyen ese cierre. `factory-piloto\vault` conserva
  solo `.obsidian` y no se utiliza como destino documental.
- Antes de corte: VM/equipo Windows limpio, wheelhouse offline y paridad
  nativa en limpio. Diferidos de P0, no se sustituyen por CI Windows.
- Antes de activar cuota real: consentimiento de piloto y presupuesto.
  Los adaptadores Python permanecen desactivados por defecto.
- Distribucion: identidad/custodia de firma, canal/rotacion y condiciones
  legales/licencias. No generar identidades ni aceptar contratos por el usuario.
- CLI Windows: preferir ejecutables nativos; shims `.cmd/.bat/.ps1` no se
  ejecutan automaticamente desde Python (evita shell ambiguo). Mantener PS
  productivo hasta validar una distribucion CLI segura, sin modificar remotos.
- Tutorial Python: recorrido visual completo por una persona y comprobacion
  de interferencias de antivirus/bloqueos en Windows limpio. Una corrida
  encontro PermissionError transitorio; se conserva la etapa sin falso exito.
  Seleccion aislada y dos repeticiones completas pasaron; esto no sustituye
  la prueba del equipo limpio ni autoriza mover/borrar un demo ajeno.

### Estado de fases automaticas

P2 implementado y validado localmente: PydanticAI con contabilidad por cada
request (incluidos rounds de herramientas y formato), adaptadores
API/CLI/Ollama, registro DPAPI, allowlist por rol, prompts versionados y
contratos tipados. `python -m pytest engine\python -q --tb=short --durations=8
-o faulthandler_timeout=90`: 217 aprobados / 50 omitidos explicitamente
(48 suites legacy, replay sin --legacy y symlink sin privilegios).
Incluye 82 casos P2. HTTP simulado y red externa bloqueada en sus pruebas;
subprocesos CLI falsos. No se acredita piloto real ni paridad global.
P2 publicado en 8266725; PR [#24](https://github.com/littleGreen73/software-factory/pull/24)
fusionado solo hacia integracion en 084cbe1 con CI verde: Python
41636594642, PS+Node 41636594620 y linkage 41636594861.
P3 iniciado en `feat/py-p3-pipeline` desde el head P2.
Primer bloque P3: worktrees idempotentes, huerfanos preservados y fotografia
de contenido/indice/refs restaurada incluso tras error del agente.
`python -m pytest engine\python\tests\test_pipeline_repository.py -q --tb=short
--maxfail=1`: 12 aprobados (93.26 s). Corregido manejo Windows de objetos Git
de solo lectura. Revision ampliada: 48 aprobados en 877.87 s (intermedia);
13 regresiones posteriores aprobadas en 120.67 s. Recuperacion final en
cuatro puntos, seleccion P1 y proveedores: 129 aprobados en 231.08 s.
Ultima seleccion: 8 aprobados en 224.40 s para bootstrap opt-in, gate,
E2E, cambios de entradas, JSON oracle e inspeccion de huerfanos.
Conjuntos solapados: no sumar como pruebas distintas.
El journal conserva tareas y auditoria ante fallo de cierre; publica/mezcla
solo el HEAD aprobado. Guards protegen Git/target del builder y el ambito
de specs. Timeout de API total ademas del individual por request.
BootstrapCommand vacio por defecto, con timeout/log y sin certificar tests
si falla. Inspeccion no destructiva; no limpiar huerfanos automaticamente.
PR [#25](https://github.com/littleGreen73/software-factory/pull/25) fusionado
solo a integracion (b26caaa3). Primer CI Python: 273 aprobados / 49 omisiones y 1 fallo
de timeout en Python 3.12/AnyIO al cancelar canales del SDK. Corregida carrera:
un unico deadline total y normalizacion de ClosedResourceError solo si
vence ese deadline. Regresion local de proveedores: 85 aprobados en 34.96 s;
incluye negativos que no convierten errores prematuros en timeout.
CI final del head 8897b7f aprobado: Python 41645129627 (276 aprobados /
49 omisiones y replay 26 aprobados), PS+Node 41645129569 y linkage 41645129894.
Git usa archivos de salida y desactiva gc/maintenance auto por llamada para
evitar esperas por tuberias heredadas; no se modifica config de repositorios.
P4 activo en `feat/py-p4-api`: base FastAPI/configuracion literal PSD1/registro
sin ejecutar PS; token en GET/POST, Host/Origin exactos, JSON estricto,
limites de entrada y allowlist estatica. UI autentica lecturas y bloquea URLs
externas/redirecciones para no enviar token fuera.
`python -m pytest engine\python\tests\test_configuration.py
engine\python\tests\test_api.py engine\python\tests\test_providers.py
engine\python\tests\test_provider_registry.py
engine\python\tests\test_provider_boundaries.py -q --tb=short --maxfail=1
--durations=5`: 123 aprobados en 33.23 s (38 P4 + 85 proveedores).
`node --test --test-timeout=120000 engine\tests\editor-unico.test.js`:
5 aprobados. Smoke real del servidor en 5680 con registro sintetico vacio:
token valido 200 y ausente/Origin ajeno 403; detenido al terminar.
Segundo bloque P4: Documentos nativo (leer/guardar/nuevo/crear/duplicar)
con versiones SHA1 compatibles, BOM/CRLF preservados, limite UTF-16 como JS,
backups identificados y conflicto 409. Indice SQLite schema 2 compartido con
Node: reconciliacion incremental, FTS, paginacion SQL, resolver/backlinks y
deteccion de cambios externos aun conservando mtime/tamano en Windows.
Se invalida metadata derivada modificada para que Node la regenere al volver;
la prueba abre la misma base en ambos motores y comprueba titulo actualizado.
Una base corrupta/nueva no se borra ni reinicia; API devuelve 503 explicito.
`python -m pytest engine\python\tests\test_markdown.py
engine\python\tests\test_document_index.py engine\python\tests\test_api.py
engine\python\tests\test_configuration.py -q --tb=short --maxfail=1
--durations=5 -o faulthandler_timeout=90`: 61 aprobados / 1 omitido
(privilegio symlink Windows), 17.46 s. Sin proyectos/proveedores reales.
Segundo bloque publicado en 70347ff.
Tercer bloque P4: renombrado/movimiento con wikilinks (alias/anclas conservados),
version del editor, backups y journal reanudable. Conflictos externos no se
sobrescriben; un journal invalido se conserva y bloquea escrituras.
Resolucion de dudas requiere confirmacion expresa y mueve a revisar/resueltas
con estado/fecha, conservando contenido y actualizando enlaces.
Mismo comando Python anterior: 71 aprobados / 1 omitido (privilegio symlink
Windows), 9.08 s. Incluye recuperacion despues de retirar origen y antes de
cerrar journal, fallos parciales y conflictos externos de origen/destino/enlaces;
HTTP verifica version obsoleta y confirmacion booleana estricta.
Editor Node: 5 aprobados con el comando anterior. No hay cuota ni datos reales.
Tercer bloque publicado 1c026e0.
Cuarto bloque P4: lecturas nativas /api/wiki, /api/doc y /api/guide;
grupos allowlist, frontmatter separado, titulos/descripciones/origen,
limites UTF-16 sin partir caracteres y maximo 200 paginas del visor.
Ausencia de una carpeta de notas equivale a grupo vacio; documentos ausentes,
no UTF-8 o demasiado grandes producen error explicito, no una nota vacia.
Metadatos comparados con las funciones Node reales sobre fixtures sinteticas.
Seleccion anterior mas test_document_views.py: 79 aprobados / 1 omitido
(symlink Windows), 71.13 s. Sin ejecutar Node como backend ni proveedores.
Cuarto bloque publicado 9bb9d02.
Quinto bloque P4: metadata nativa de tareas/specs, fases, filas TEC y titulos/
lineas de FR/RF. SQLite genera y regenera document_records sin releer notas
sin cambios; Node consume esos mismos registros al volver, sin cambiar schema.
Oraculo Node real compara los campos de los cinco estados de cola, specs
aprobadas/autogeneradas, TEC, FR/RF y normalizacion de fase.
Seleccion Python con test_records.py: 89 aprobados / 1 omitido por symlink
Windows, 19.97 s. Regresion `node --test --test-timeout=120000
engine\tests\document-index.test.js engine\tests\objetos.test.js`:
33 aprobados en 40.80 s. No acredita aun la paridad de las 48 suites.
Quinto bloque publicado f86baa7.
Sexto bloque P4: STATUS declarado nativo (cabecera/tablas/fases/specs/auditoria/
listas/fechas) y trazabilidad RF -> spec -> FR -> tarea, huecos y resumen.
El modelo usa una transaccion de lectura SQLite; no relee notas. Filtra
propiedad en bovedas compartidas, excluye descartadas y conserva autogeneradas.
Documentos estructurados excesivos o metadata invalida fallan explicitamente;
no se genera un modelo vacio ficticio ni se reinicia la base.
Oraculos Node reales comparan JSON completo, incluidos los once tipos de hueco.
`python -m pytest engine\python\tests\test_traceability.py
engine\python\tests\test_declared_status.py engine\python\tests\test_records.py
engine\python\tests\test_document_index.py engine\python\tests\test_document_views.py
engine\python\tests\test_markdown.py engine\python\tests\test_api.py
engine\python\tests\test_configuration.py -q --tb=short --maxfail=1 --durations=5
-o faulthandler_timeout=90`: 108 aprobados / 1 omitido por symlink Windows,
18.85 s. Bibliotecas verificadas; no afirmar que /api/estado u objetos ya
estan conectados a estos modelos. Cero proveedores o proyectos reales.
Sexto bloque publicado b22b0d3.
Septimo bloque P4: historial JSONL incremental en la misma documents.sqlite,
tablas compatibles con Node para consumo, live y ultimas 100 ejecuciones/tarea.
Append sin duplicados, registro final parcial diferido con aviso, corrupcion
de linea completa revierte la transaccion; truncar/reemplazar/eliminar fuente
reconcilia solo cache, sin modificar el JSONL. Coste desconocido sigue contando.
Tabla auxiliar python_history_stamps detecta reescritura central conservando
mtime/tamano; no altera las ocho columnas de history_sources que consume Node.
Seleccion anterior mas test_history_index.py: 127 aprobados / 1 omitido por
symlink Windows (18.44 s). `node --test --test-timeout=120000
engine\tests\history-index.test.js`: 4 aprobados. Prueba Node/Python real sobre
la misma DB; filas corruptas/NaN/Unicode invalido y limite 4 MiB preservados.
Las bibliotecas aun no estan conectadas al HTTP de consumo/live/chat.
Septimo bloque publicado 6af85b7.
Octavo bloque P4: /api/objetos nativo conectado a snapshots/metadatos/consumo;
etapas de tareas/specs, coste desconocido, pausas, manuales, gates fase/Depende
y excepcion urgente (no omite aprobar spec). Filtros, busqueda, agrupacion,
paginacion/contadores/acciones y respuesta completa legacy.
Estado corrupto bloquea con 503 y se conserva; SharedVault sin ProjectName
falla con 409 en vez de mostrar tareas ajenas. Lectura sin ejecutar agentes.
Oraculo compara modelos completos de todas las etapas y pausas, con/sin
scope compartido. Trece consultas HTTP comparadas con el servidor Node real
(puerto efimero y detenido), incluidas opciones vacias y pagina fuera de rango.
Seleccion anterior mas test_objects.py: 143 aprobados / 1 omitido por symlink
Windows, 46.04 s. Regresion `node --test --test-timeout=120000
engine\tests\objetos.test.js engine\tests\document-index.test.js
engine\tests\history-index.test.js engine\tests\editor-unico.test.js`:
42 aprobados en 41.19 s. Sin cuota/proyectos reales; API aun experimental.
Octavo bloque publicado b6b05bd.
Noveno bloque P4: /api/live nativo, humanizacion de herramientas, ultima
llamada, pausas/cuota, 600 eventos acotados y ocho acciones recientes.
Usa historial incremental; registro parcial espera, corrupcion de actividad
o estado devuelve 503 y conserva fuentes. Campos ausentes mantienen el JSON
legacy (no se inventan claves), incluida cuota anterior al ultimo start.
Once ficheros P4: 154 aprobados/1 omitido por symlink Windows, 32.21 s.
Regresion Node history-index/objetos: 30 aprobados, 32.56 s.
Smoke HTTP real en 5680 con fixture demo sintetico fuera de proyectos reales:
8 tareas/2 specs, gates, paginacion, health/live/indice 200; sin token u
Origin ajeno 403. Servidor async detenido al acabar; sin agentes/cuota real.
Noveno bloque publicado 871081e.
Decimo bloque P4 CERRADO localmente en su alcance:
/api/estado nativo con auditoria tecnica, Git readonly, declarado/real,
partes, resumen, trazabilidad, consumo y objetos. Respuesta HTTP completa
contrastada con Node real, incluido `rel` de los partes.
Tiempos de tareas y partes salen del mismo snapshot SQLite, sin releer notas.
Git acotado a ocho segundos/4 MB por comando, sin refrescar el indice.
Respeta BaseBranch y conserva compatibilidad main -> master. Si Git falla,
target no es un repo o falta la base, error explicito (503/409), nunca
repositorio limpio/progreso vacio ficticio. No hay fetch ni cambios de refs.
Seleccion State/repository/records/document_index: 53 aprobados, 114.78 s.
Node estado/objetos/history-index: 40 aprobados, 36.84 s.
Los partes se incluyen solo en Estado: un parte excesivo produce 503 alli,
sin bloquear Objetos, que no lo necesita. Epoch 0 se distingue de fecha ausente.
Primera corrida completa: 280 aprobados/51 omitidos y 1 fallo en P3:
caso bootstrap exit(7) competia con un limite de 1 segundo. Reproducido
aisladamente; tres lanzamientos de la misma orden Windows tardaron
0.768/0.729/0.813 s. La prueba separa ahora salida fallida (30 s) del
timeout intencional (1 s, sleep 20). Limites productivos sin cambios;
Reverificacion bootstrap: 2 aprobados/49 deseleccionados, 218.86 s.
P4 completo antes del aislamiento final: 173 aprobados/1 omitido por symlink
Windows, 160.95 s. Tras el ultimo ajuste, seleccion State/objetos/indice/records:
56 aprobados, 229.00 s. Node relacionado: 40 aprobados.
Git/FS del host ha mostrado demoras largas (incluido wait de 90 s); no se
han aumentado limites productivos ni detenido procesos ajenos.
Decimo bloque publicado 5c7fa69. CI Windows completo nativo APROBADO:
41662253748, head 5c7fa69ccfa43e3d0a2077e0e3f0941ed956927a.
451 aprobados/49 omitidos (48 legacy sin --legacy y replay diferido), 78.48 s;
replay sintetico separado: 26 aprobados, 9.47 s. No proveedores reales.
No se declara paridad de las 48 suites legacy ni Windows limpio de usuario.
Undecimo bloque CERRADO localmente: /api/status y /api/watch nativos.
Cola con propiedad compartida/sinProyecto/enEspera; metadata aislada de
requisitos/specs que esta vista no necesita. Estado raw validado sin inventar
campos; logs/bitacora/registro con cola UTF-16 acotada y sin surrogate partido.
Watch opaco/estable con change time (tambien directorios Windows), detecta
configuracion reescrita conservando mtime/tamano. Rutas internas enlazadas
rechazadas. Git local solo lectura, ocho segundos/4 MB por comando, errores
explicitos; git=0 funciona antes de preparar target. Muestra tests nativos.
Modelo HTTP completo sin Git contra Node real, con/sin boveda compartida.
Seleccion development/objects/activity/Estado HTTP/document_index:
45 aprobados, 203.09 s. `node --test --test-timeout=120000
engine\tests\server.test.js engine\tests\live.test.js`: 30 aprobados, 70.62 s.
Undecimo publicado a3531a3; CI Windows 41666487774 APROBADO en ese SHA:
458 aprobados/49 omisiones explicitas (94.39 s), replay 26 (11.80 s).
Duodecimo bloque CERRADO localmente: /api/ficha nativo para tareas/specs.
Requisitos FR/RF con definiciones/lineas y referencias ausentes, documentos
relacionados, resumen, tareas, bitacora, bloqueo y hallazgos de revision.
Metadata/notas/consumo/ejecuciones en un snapshot SQLite consistente sin
releer Markdown inalterado; ultimas 100 ejecuciones con total explicito,
costes desconocidos no gratuitos y notas adicionales limitadas a 4 M UTF-16.
Commits Git readonly exactos, sin confundir T-001 con T-0010; error explicito
si Git no esta disponible. Specs no requieren target preparado.
Corrupcion de hallazgos/mediciones y rutas enlazadas no se ocultan.
`python -m pytest engine\python\tests\test_details.py -q --tb=short -x
-o faulthandler_timeout=90`: 23 aprobados, 81.11 s.
Regresion objects/history_index/document_index: 45 aprobados, 189.52 s.
`node --test --test-timeout=120000 engine\tests\objetos.test.js
engine\tests\usage.test.js`: 32 aprobados, 277.13 s.
Oraculo detecto colision del campo tareas en specs; corregida.
Fixture de FR ausente corregido: fila TEC duplicada se ignora en ambos motores.
Duodecimo publicado a631e7b; CI Windows 41671014948 APROBADO en ese SHA:
481 aprobados/49 omisiones explicitas (139.11 s), replay 26 (14.59 s).
Decimotercer bloque CERRADO localmente: /api/design nativo de lectura.
Colecciones/titulos/FR/RF/avisos/dudas/wiki/material, fases/auto/SIN-FASE,
etapas y siguiente accion por fase, cola y backlog priorizado por
fase/dependencias (ciclos finitos). Paginacion independiente con totales y all=1.
Scope compartido excluye tareas ajenas; requiere propietario explicito.
Snapshot SQLite/notas cacheadas; no depende de Git, estado ni consumo.
Notas excesivas/enlaces internos se informan, no se computan como notas vacias.
14 casos nuevos aprobados (15.99 s), incluidos JSON HTTP completos contra Node
con/sin scope compartido. Bateria design/details/api/records: 66 aprobados
(54.82 s); `node --test --test-timeout=120000 engine\tests\server.test.js`:
24 aprobados (11.38 s). Sin proveedores ni proyectos reales.
Decimotercero publicado dda7a93; CI Windows 41672124650 APROBADO en ese SHA:
495 aprobados/49 omisiones explicitas (117.30 s), replay 26 (11.93 s).
Decimocuarto bloque CERRADO localmente en su alcance: base transaccional
para cambios de tareas, aun sin acciones HTTP conectadas. Journal tipado y
copias originales retenidas, BOM/CRLF conservados, creacion exclusiva y
escrituras atomicas; recupera la misma accion sin sustituir el journal.
Rechaza rutas fuera de tasks/archivo, enlaces internos, cambios externos
y copias/journals corruptos. No elimina ni sobrescribe contenido en conflicto.
Bloqueos global/estado/Markdown interoperables; una marca global bloquea
Python y PS hasta completar/recuperar la accion interrumpida (tambien otros
proyectos del mismo motor). Guardia PS minima de interoperabilidad Python.
35 pruebas mutations/core_storage/core_recovery aprobadas, 1 omision de
symlink sin privilegio Windows (22.46 s); incluye PS en copia aislada.
`powershell -NoProfile -File engine\tests\core.tests.ps1`: Todo OK, agentes
stub y repositorios sinteticos; no main ni proyectos reales modificados.
CI ec1d321: fallo en arranque PowerShell de la prueba aislada, antes de la
guarda esperada; 507 aprobados/49 omitidos. Ajustado entorno del hijo como
en replay legacy (modulos WindowsPowerShell y FACTORY_* aislado), con stderr
completo para diagnosticar recurrencia. Nueva CI pendiente, no se declara verde.
Decimoquinto bloque CERRADO localmente: `/api/plan`, seis acciones de tareas,
handoff y recuperacion HTTP transaccional. Lotes con hash vigente y descarte
confirmado; conserva BOM/CRLF, omite activas/ajenas/ambiguas y notas sin
propietario en SharedVault. Las marcas TEC nuevas incluyen propietario.
Recupera peticion identica o transaccion revisada con confirmacion expresa;
no muestra cuerpos de notas, fuerza conflictos ni adopta marca de otro proyecto.
`python -m pytest engine\python\tests\test_task_actions.py
engine\python\tests\test_mutations.py engine\python\tests\test_api.py
-q --tb=short -x -o faulthandler_timeout=90`: 50 aprobados (26.26 s).
`node --test --test-timeout=120000 engine\tests\server.test.js
engine\tests\objetos.test.js`: 50 aprobados (36.64 s), sin cuota/datos reales.
Correccion publicada a3584aa; CI Windows 41677429053 APROBADO:
526 aprobados/49 omitidos (136.27 s), replay 26 (12.04 s).
Suite local completa de ese bloque: 524 aprobados/51 omitidos (554.04 s).
Decimosexto CERRADO localmente: creacion de propuestas/REQ/spec/tareas desde
plantillas y subida de material. Publicacion completa exclusiva, bytes intactos,
nombres libres, numeracion TEC/cola incluyendo waiting, propietario y locks.
Se exige ProjectName ASCII alfanumerico/guion/guion bajo (1-120), coherente
con ambos parsers; no se crean notas con propietario truncado.
Base64 estricto, allowlist, limite exacto de 10 MiB y rechazo un byte por encima.
Seleccion design_writes/task_actions/mutations/core_storage/design/api:
110 aprobados/1 omision symlink Windows (37.86 s), 25 casos nuevos incluyendo
cuatro documentos completos contra Node real, errores y conflictos.
Decimosexto publicado 60500a3, CI Windows 41678888641 APROBADO:
551 aprobados/49 omitidos (163.32 s), replay 26 (14.79 s).
Decimoseptimo CERRADO localmente: partes nativos con auditoria Git readonly,
publicacion exclusiva y propuestas sin aplicar STATUS. Notas UTF-16, horas
0-200, configuracion resuelta una vez y fallo explicito sin Git; seis
documentos completos contra Node y comprobacion del indice Git sin modificar.
Recuperacion en menu Mas solo para API Python experimental, oculta con Node:
revisa proyecto/efectos y confirma; cancela sin POST y conserva conflictos.
Seleccion contracts/api/progress_parts/project_state: 65 aprobados (42.12 s).
Node recovery/methodology/server: 38 aprobados (9.35 s); revalidacion final
recovery/methodology: 14 aprobados (0.20 s). Inventario actual 49 suites
(21 PS + 28 Node); 48 entradas originales comprobadas identicas, nueva suite
de recuperacion agregada sin atribuir paridad.
Decimoseptimo publicado 404438f; CI Windows 41680634755 APROBADO:
568 aprobados/50 omitidos (169.66 s), replay 26 (14.34 s).
Decimoctavo CERRADO localmente: consola nativa con status/context/prompt, sin IA ni
wrappers PS/Node. Un worker propio, sondeo incremental, cancelacion y cierre;
salida acotada y log persistente sin argumentos. Contexto compartido con P3
con rechazo explicito de enlaces internos y notas mayores de 1.6 MB.
19 casos nuevos; seleccion consola/API: 38 aprobados (28.44 s).
Regresion consola/pipeline/API: 68 aprobados (695.73 s); incluye los 17 casos
iniciales de consola. Los 19 finales estan incluidos en la seleccion de 38.
Smoke HTTP real en 5680: tres workers status/context/prompt correctos,
token/Origin protegidos y run no disponible rechazado. Cierre del helper de
prueba devolvio 404 por orden del catchall; se detuvo el proceso propio, se
verifico puerto libre y se elimino solo su fixture sintetica.
Decimoctavo publicado 2682025; CI 41685314425 APROBADO:
587 aprobados/50 omitidos (161.27 s), replay 26 (14.12 s).
Decimonoveno CERRADO localmente: registro nativo de proveedores (lectura enmascarada,
guardar/borrar/proteger con DPAPI). Sin llamadas reales; asignacion por
proyecto y edicion de limites aun pendientes.
Seleccion inicial provider_api/provider_registry/api: 54 aprobados (27.45 s),
incluido listado HTTP completo contra Node (Ollama adicional intencional)
y DPAPI Windows real. Seleccion ampliada provider_api/console_jobs/api y
los tres ficheros de proveedores: 151 aprobados/1 omision de symlink Windows
(155.30 s). Node proveedores-store/provconfig: 11 aprobados (137.92 s).
Incluye limite exacto de 4000 caracteres, concurrencia de 20 aliases,
conflicto externo durante cifrado, errores sin secretos y preservacion de bytes.
No se ejecutaron proveedores reales. Decimonoveno publicado 25194e9;
CI 41686639268 APROBADO: 616 aprobados/50 omitidos (167.41 s),
replay 26 (13.75 s).
Vigesimo CERRADO localmente: asignacion por rol/fallback y edicion de limites
nativos. Spans literales top-level conservan otras propiedades, comentarios,
BOM/CRLF y copia previa. Locks global/estado/configuracion, bloqueo por
recuperacion y conflictos externos sin sobrescribir. AutoPR/PrRemote intactos.
Limites efectivos verificados con BudgetLedger sin llamadas a proveedores.
Seleccion project_settings/provider_api/configuration/core_storage/api:
123 aprobados/2 omisiones de symlink Windows (65.78 s). CI pendiente.
Vigesimo publicado 1213bbc; CI 41687841329 en curso.
Resultado final APROBADO: 651 aprobados/50 omitidos (216.16 s),
replay 26 (13.34 s).
Vigesimoprimero CERRADO localmente: GET chat/lista y chat, paginacion SQL
estable por origen/ordinal, cinco diffs desde notas actuales sin escribir,
marcas aplicadas y aviso UI de registro final parcial. Esquema/JSON corruptos
dan error explicito; fuentes intactas, sin leer otra historia por compartir ID.
Oraculo Node de seis respuestas completas; 1201 mensajes/106 conversaciones
recorridos sin huecos ni duplicados. Pagina maxima 100 y 4 millones UTF-16.
Seleccion chat_history/history_index/api/document_index: 76 aprobados y
1 omision symlink Windows (81.11 s). Node chat/history-index: 11 (6.80 s).
Vigesimoprimero publicado fc8ee7b; CI 41688786887 APROBADO:
680 aprobados/50 omitidos (270.63 s), replay 26 (15.41 s).
Vigesimosegundo CERRADO localmente: aplicar propuestas desde historial con
version revisada, backup, journal previo y un solo evento aplicado. UI recupera
referencia original tras recargar; cuatro puntos de interrupcion, evento parcial,
documento nuevo, indice borrado y fuente sin salto final. Conflictos externos
de documento/historial se conservan; no notas fuera de boveda ni contenido del cliente.
Seleccion chat_apply/chat_history/markdown/api/mutations: 102 aprobados y
2 omisiones symlink Windows (100.12 s); Node chat/history-index/server: 35 (17.85 s).
Guarda PS local fallo dos veces por timeout de test 30 s. Diagnostico aislado
31.81 s con guarda observada y sin estado; margen del test 90 s y NonInteractive,
sin cambiar limites productivos. Regresion final incluye guarda aprobada.
Publicado 04866b5; CI 41691271088 APROBADO:
700 aprobados/50 omitidos (213.44 s), replay 26 (18.90 s).
Vigesimotercero CERRADO localmente: envio de chat nativo con revision/confirmacion ligada a
mensaje/configuracion/proveedores/prompt; rol assistant adaptado a permisos chat.
Contexto del proyecto y ultimos doce mensajes acotados; solo lectura de boveda,
sin aplicar propuestas automaticamente. Historial con fsync y conflictos
externos conservados, bloqueo por propuesta interrumpida. Presupuesto P2
global del proyecto, reservas/uso/fallback y cancelacion sin coste cero ficticio.
Selector assistant solo en API Python experimental, sin cambiar uso PS/Node.
Corregido ID diferente entre revision y envio de nueva conversacion en la UI.
Seleccion inicial ampliada: 109 aprobados/1 omision symlink (153.35 s).
Seleccion final de ocho ficheros: 189 aprobados/2 omisiones symlink (174.01 s).
Revalidacion final de guardas/chat/contratos: 42 aprobados (26.54 s), con
solapamiento respecto a la seleccion anterior, no sumarlos.
Node provconfig/chat/history-index/server: 38 aprobados por fichero con timeout.
Smoke async 5680: preview 200, sin token 403, sin confirmacion 400; worker
nativo termina por auth sin credencial, sin presupuesto ni red. Historial
usuario/error correcto; servidor detenido, puerto libre y fixture eliminada.
Publicado 0d69465; CI 41695859759 APROBADO:
733 aprobados/50 omitidos (233.42 s), replay 26 (15.39 s).
Sin IA real ni credenciales.
Inventario sigue en 49 suites: ampliadas chat/provconfig con dos casos UI,
aserciones anteriores conservadas y hashes regenerados explicitamente.
P4 parcial: faltan otras acciones de consola, alta/tutorial y paridad HTTP;
la ejecucion del pipeline desde consola se conecta en bloque26.
P5/P6 no iniciados.

Vigesimocuarto CERRADO localmente: consola nativa «Tests del proyecto», comando solo de PSD1,
revision/confirmacion estricta y revalidacion en worker; target y locks sin
enlaces, cola global, timeout y parada del arbol propio. Exito/fallo no cambia
estado ni certifica una puerta del pipeline. UI envia confirmacion para todas
las acciones revisadas, incluidos tests sin cuota. Sin comandos del cliente.
Seleccion project_commands/console_jobs/chat_runtime: 61 aprobados (117.27 s).
Node console: 17 aprobados (70.15 s), incluye recorrido UI real simulado.
Regresion final project_commands/contracts/api: 37 aprobados (72.29 s).
Inventario regenerado: siguen 49 suites, console agrega una asercion UI sin
retirar las anteriores. Publicado 0b35530; CI 41699274158 APROBADO:
742 aprobados/50 omitidos (226.90 s), replay 26 (12.02 s).
Sin IA real ni proyectos reales.

Vigesimoquinto CERRADO localmente: base de cancelacion cooperativa en Invocation/Pipeline.
Reserva comprueba parada antes de gastar; API cancela y espera la llamada,
CLI/tests detienen su proceso propio. Sin fallback/reintento por cancelado.
Guardas Snapshot salen normalmente antes de pausar; escritura no autorizada
restaurada eleva riesgo/bloquea, no certifica una revision cancelada.
83 pruebas cancellation/providers/pipeline_repository aprobadas (130.54 s).
Regresion completa pipeline: 32 aprobados (571.89 s).
Espera cancelable de locks global/proyecto, sin capturar excepciones del cuerpo
como contencion; reentrada y liberacion verificadas. Seleccion adicional
cancellation/core_storage/runner en desarrollo: 42 aprobados/1 omision symlink
(85.68 s). Publicado b971032; CI 41702063421 APROBADO:
754 aprobados/50 omitidos (309.63 s), replay 26 (15.47 s).

Vigesimosexto CERRADO localmente: run nativo desde consola, maximo estricto 1-5,
review SHA de argumentos/PSD1/proveedores/prompts/overrides, roles/fallbacks
visibles y confirmar:true real. Worker revalida tambien despues de esperar
el lock y antes de cada proveedor. Reanuda sin reiniciar contadores; ejecuta
revision/gate reales; sin publicacion remota aunque AutoPR siga configurado.
Canal de parada por UUID propio: stop/timeout/salida excesiva/shutdown no
matan el worker de pipeline; esperan restauracion y liberacion normal.
Salida acotada, una sola ejecucion, sin exito falso de tareas bloqueadas.
Seleccion consola/chat/tests/runner: 81 aprobados (124.25 s).
Regresion final ampliada: 128 aprobados (330.58 s). Dos casos adicionales de
verifier/fallback real y cambio de configuracion entre agentes aprobados
(37.18 s). Node console 17 aprobados (35.95 s).
Smoke HTTP async 5680: preview200, sin token403, sin confirmacion400;
worker pausa build/auth exit2 sin presupuesto/llamada real. Servidor
detenido, fixture retirada y puerto libre.
Marca persistente por etapa: fallo inesperado/restore fallido/cierre forzado
bloquea nuevos run, sin sobrescribir el marcador; restore fallido conserva
ruta de copia. Recuperacion manual, no desbloqueo automatico ni cambio a PS
como atajo. Manifiesto durable de Snapshot, recuperacion automatizada y
guardia equivalente al cambiar de motor siguen antes del corte.
P4 no cerrada; P5/P6 no iniciados.
Vigesimosexto publicado 207674a; CI 41704543810 APROBADO:
783 aprobados/50 omitidos (318.65 s), replay 26 (19.13 s).

Vigesimoseptimo CERRADO localmente: diagnostico nativo autenticado, sin
PowerShell/Node como backend ni ejecucion de herramientas/proveedores.
Descubre disponibilidad, runtime Python y metadata/hash de prompts; no
exporta rutas, secretos ni contenido, ni certifica sesion o cuota.
Fallo de fuentes explicito 503. Metadata completa contrastada con Node real
inyectando solo descubrimiento falso; HTTP autentica y no crea subprocess.
UI muestra Python sin cambiar el fallback Node; confirmacion de run muestra
TestCmd exacto (antes solo se mostraba para tests).
33 pruebas diagnostics/api/contracts aprobadas (13.10 s), Node tutorial
6 (0.41 s) y console 17 (38.86 s) aprobadas. Inventario revisado/regenerado,
49 suites; tutorial amplía un caso, console conserva sus casos y añade
asercion TestCmd. Smoke HTTP async 5680: diagnostics200/Python y sin token403,
run revisado pausa auth exit2 sin cuota. Servidor detenido y puerto libre.
Publicado 97c5c06; CI 41705447857 en curso, no paridad global.

Vigesimoctavo CERRADO localmente: salida run Python compatible con el parser real
del dashboard (tarea/etapa/cierre/pausa/reanudacion), sin backend PS/Node.
Los tests pasan stdout de pipeline con agentes falsos al parser/renderizador
Node real; no solo comprueban HTTP. Job parado/error sin cierre muestra
«Ejecucion detenida», no «en marcha» ni finalizacion inventada.
Node salida 8 aprobados (0.69 s), console 17 (54.13 s); regresion nativa
pipeline_runtime/console_jobs/contracts: 57 aprobados (331.64 s).
Inventario 49 suites, salida conserva previos y agrega
caso explicito del estado terminal del trabajo. P4 sigue incompleta.
Publicado 656b656; CI 41706910363 APROBADO en ese SHA:
788 aprobados/50 omitidos (289.50 s), replay 26 (14.68 s).
Bloque29 CERRADO localmente: `/api/projects/check` y `/new` nativos, repo
nuevo/clonar/enlazar, boveda nueva/adoptada/compartida y alta en registro al
final. Uniones Windows nativas sin PowerShell ni privilegio de symlink.
Solo completa documentos/carpetas ausentes; configura SharedVault/ProjectName
de propietarios previos y anota tareas pendientes sin proyecto cuando hay
un unico propietario. AutoPR/PrRemote/origin y el indice Git fuente intactos.
Comprobacion sin escrituras, salvo TestCmd opt-in con permisos del usuario;
crear revalida sin ejecutar tests. Rechaza tipos incorrectos, nombres de
dispositivo Windows, enlaces internos y alta dentro de la fuente adoptada.
Journal tipado y marca global PS/Python; locks global/registro/propietarios,
compare-and-swap por archivo, backups y repeticion exacta tras fallo al aplicar
o publicar el registro. Conflictos/retarget de boveda conservados y bloqueados.
Preparacion de repo interrumpida requiere recuperacion manual, sin borrar
carpeta ni levantar la marca; no se afirma atomicidad de todo el arbol.
CLI API admite `--projects-root` para aislar altas junto al registro de prueba.
Primera seleccion: 72 aprobados (376.97 s). Regresion final:
`python -m pytest -q engine\python\tests\test_project_creation.py
engine\python\tests\test_project_settings.py engine\python\tests\test_api.py
engine\python\tests\test_mutations.py engine\python\tests\test_configuration.py
--maxfail=2`: 108 aprobados (207.56 s).
`node --test --test-timeout=180000 engine\tests\newproject.test.js`: 16 aprobados
(251.31 s); diagnosticos Git lentos visibles, sin fallos de suite.
Smoke real async 5680 con fixture temporal: check200/no escritura, new201,
duplicado409, token/Origin403, sin proveedores. Servidor detenido, fixture
retirada y puerto libre. Primer smoke detecto solo normalizacion de ruta
Windows 8.3 de la fixture; se canonizo la raiz y se repitio correctamente.
Publicado 047175c; CI 41754320199 APROBADO:
809 aprobados/50 omitidos (248.23 s), replay 26 (13.12 s).
No se declara P4 completa ni paridad global.

Bloque30 CERRADO localmente: ask/gendoc nativos revisados/confirmados,
pregunta 600/indicacion 300 UTF-16, catalogo de cuatro borradores contrastado
con Node real. Comparte el adaptador readonly del chat, sin guardar historial
ni documentos; consumo/reservas P2 y salida acotada de consola. No usa PS/Node
como backend ni cambia providers, AutoPR/PrRemote/origin.
Version ligada a accion/args/PSD1/providers/prompt/override; worker revalida
tras el lock. SDK falso real comprueba las tres herramientas readonly,
prohibe escritura y contabiliza ambos requests. Worker real sin credencial
termina exit2 antes de presupuesto/red. Chat conserva sus errores/historial.
`python -m pytest -q engine\python\tests\test_queries.py
engine\python\tests\test_chat_runtime.py engine\python\tests\test_console_jobs.py
engine\python\tests\test_api.py --maxfail=2`: 97 aprobados (63.09 s).
Primer intento: 51 aprobados y dos fallos de textos, corregidos sin retirar
aserciones de chat. Seleccion contracts/provider_boundaries/project_commands:
35 aprobados (30.75 s). Node console completo: 17 aprobados (34.37 s).
Smoke HTTP async 5680 ask/gendoc: preview200, sin confirmar400, sin token403,
worker auth exit2 sin cuota/red/historial; servidor detenido, fixture retirada
y puerto libre. CI 41755345370 APROBADO en 5b9295f: 835 aprobados/50 omitidos
(335.77 s), replay 26 (14.51 s). Resto P4/P5/P6 siguen abiertos.

Bloque31 P4 CERRADO localmente en su alcance: tutorial Python nativo con alta aislable,
Diseno/backlog y chat sembrados, siete etapas locales sin proveedores,
gate Node real, pausa/reanudacion simuladas y logs visibles en Desarrollo.
Decision conservadora distinta de Node: nunca mover/borrar un demo ajeno;
retirada y regeneracion del propio conservan la carpeta completa como
`demo.retirado-<uuid>` y desregistran solo ese demo. La UI Python anuncia
retirada/respaldo; el backend Node conserva su comportamiento previo.
Journals/cerrojos y marca global protegen retirada interrumpida; un paso
interrumpido exige regenerar con respaldo, sin fingir exito ni cerrar tareas.
Estado/controles corruptos, enlaces y cambios de registro no se sobrescriben.
Chat/ask/gendoc/run del tutorial se rechazan tambien en adaptadores nativos:
sin reserva de cuota ni llamada a IA. El diff sembrado usa la aplicacion
confirmada habitual y mantiene backups. Sin AutoPR/PrRemote/origin/Hodie.
Primer recorrido tutorial/alta/api: 49 aprobados (143.98 s).
Node tutorial 6 aprobados; Node demo 9 (28.05 s). Smoke async 5680 en fixture:
alta201, siete etapas/gate real, cuatro logs, pausa/reanudacion, IA403 y
token/Origin403, retirada conserva notas. Servidor detenido/fixture retirada/
puerto libre. Seleccion final tutorial/api/chat_apply: 57 aprobados (138.45 s);
18 casos tutorial incluyen error de permiso preservado. Recorrido completo
repetido dos veces: 1 aprobado/17 excluidos por seleccion, 71.67 s y 35.88 s.
Regresion ampliada previa: 117 aprobados/1 fallo transitorio PermissionError;
sin repro en aislada 17 (110.15 s) ni repeticiones. Otro intento dio
116 aprobados/2 errores de fixture por identificador de test >limite de
entorno Windows; corregido con ids cortos, sin reducir el documento de 1 MB.
Publicado d1b2f3c; CI 41759502241 APROBADO en ese SHA:
853 aprobados/50 omitidos (321.33 s), replay 26 (13.79 s). P4 no completa.

Bloque32 P4, prompts de bóveda: validado localmente, sin commit ni push.
Catálogo/lectura/args acotados, sin enlaces ni overrides; 1000 prompts,
10000 entradas, 200000 bytes y 300 UTF-16, con errores de acceso explícitos.
Consola y worker exponen el rol readonly `vault_prompt`, con configuración
asignable solo cuando el backend lo anuncia. El proveedor trabaja en una copia
temporal de documentos editables (5000/10 MB), nunca en la bóveda original;
el motor aplica como máximo cinco bloques CAMBIO tras confirmación explícita,
con journal, backups, CAS y reintento sin volver al proveedor. No tareas,
raw/inputs, prompts, instrucciones, secretos ni promoción automática. Editor
bloqueado ante journal pendiente; demo rechaza ejecuciones reales.
Verificación: runtime/prompts in-process, `41 passed, 1 deselected (265.98 s)`;
selección P4 relacionada, `230 passed, 2 skipped (484.66 s)`;
Node consola/proveedores, `20 passed (75.52 s)`. La llamada interrumpida antes
de guardar journal no escribe documentos y repetirla puede consumir otra vez.
No se amplió ningún timeout ni se alteró seguridad/procesos ajenos.

Bloque33 P4, importación de issues: acción de consola Python con preview y
confirmación estrictos vinculados a repo/etiqueta/config/destino,
`gh issue list` de solo lectura (máximo 50), crea tareas locales en `pending`,
no comenta ni cierra issues. Valida repo, etiqueta, URL, autor,
título y tamaño del cuerpo; el contenido remoto se marca como dato no confiable.
Tareas ya existentes se omiten, el reintento es idempotente y errores tras
escrituras parciales informan cuántas se crearon. Sin `gh`, auth, red o API
externa durante las pruebas. `test_issues_import.py` + `test_console_jobs.py`:
`31 passed (29.62 s)`; con tutorial/demo: `49 passed (286.29 s)`;
Node consola/proveedores: `20 passed`.
Smoke HTTP async aislado en 5680: acciones/preview correctos, cambio de repo
tras revisión 409, token ausente y Origin ajeno 403. No se inició un job ni se
consultó GitHub/proveedores. Servidor detenido, puerto libre y fixture sintética
retirada. Commit `7166850` publicado en `feat/py-p4-api`.
CI `41812154883` verde para ese SHA: `914 passed, 50 skipped` (282.35 s);
los 49 legacy siguen omitidos explícitamente, replay separado `26 passed`
(10.54 s), sin certificar paridad global. Al cerrar el bloque33, P4 seguía
abierto por la paridad acordada de API/consola; bloque34 registra el contrato
visible de acciones. P5/P6 aún no iniciados en ese punto; ninguna
cuota real, Hodie ni corte productivo.

Bloque34 P4: contrato de acciones de consola Python comparado directamente
con `listActions` del dashboard Node. Coinciden las nueve acciones visibles,
sus etiquetas, costo/publicación y forma de campos; `publicar` queda excluida
porque escribe en remoto y requiere autorización específica. Se corrigieron
las etiquetas de `run`, `gendoc`, `import-issues` y `vault-prompt`.
Python consola/issues/prompts recuperables: 74 aprobados (123.41 s);
Node console/provconfig: 20 aprobados (114.98 s). P4 sigue abierto por la
paridad global pendiente; estos oráculos de consola no certifican las 49 suites
legacy. CI `41814418571` aprobado para `f332daa2d1a027a2bbdee3a274f05b57ed72c3a3`:
915 aprobados/50 omitidos (281.08 s); replay 26 aprobados (10.39 s).
Implementación P4 completada en el alcance seguro; la publicación remota
permanece pendiente de autorización y la paridad completa se reserva para P6.
Falta cerrar la transferencia documental a la bóveda por destino no resuelto.

**Politica de ramas:** P0-P6 se desarrollan en ramas de fase y sus PR apuntan
a `integracion/python-engine`, creada desde main con F5 y rendimiento ya
integrados. Nunca fusionar esta integracion en main hasta completar el motor
Python y recibir orden explicita del usuario. P0 se reconstruye en
`feat/py-p0-contratos`; `feat/py-core` queda preservada como historial.
Por orden explicita, Windows limpio, wheelhouse y paridad nativa en limpio
pasan a P6 antes del corte. P1 se desarrolla en `feat/py-p1-nucleo`.

**P1 bloque modelos/seleccion cerrado:** 42 tests nativos aprobados.
Replay exacto de las 8 salidas `next` P0 y lectura de estados legacy sin
perder metadatos; casos adicionales de fases, dependencias, urgencia,
spec aprobada/implementada, propiedad, manual/espera y configuracion invalida.
**P1 cerrado localmente:** `python -m pytest engine\python -q --durations=5`:
135 aprobados / 50 omitidos explicitamente (48 suites legacy, replay PS sin
`--legacy`, y symlink local sin privilegios). Incluye 88 tests nativos P1:
cola global espera/reutiliza su propietario, FileShare.None PS/Python,
escritura atomica, pausas, riesgo, logs, reservas/coste desconocido/topes,
concurrencia entre procesos y recuperacion tras muerte del propietario.
Main permanece d1b97e2 sin Python. PR [#23](https://github.com/littleGreen73/software-factory/pull/23)
fusionado hacia `integracion/python-engine` con CI verde (b4add1e).
Commits de implementacion: dba6013 y dd14e6b. No hay
proveedores ni pipeline Python productivo; no se declara paridad completa.

| Fase | Alcance | Puerta para avanzar/cortar |
|---|---|---|
| **P0: cerrado con excepcion** | `engine\python`: inventario exhaustivo de 21 suites PS + 27 Node, entradas/salidas, persistencia y codigos; oracle sintetico + pytest; prototipos venv/embebido y DPAPI ctypes | Cerrado por orden del usuario sin Windows limpio; wheels/paridad nativa en limpio diferidos a P6. No habilita motor Python |
| **P1: integrado, PR #23** | Modelos Pydantic, configuracion por mapa compatible, cola, fases/dependencias, riesgo, bitacora, reservas/cuota y reanudacion | Lote P0+P1: 135 aprobados / 50 omitidos explicitamente; 88 casos P1 aprobados y CI verde. No acredita gate/providers/cierre P3 ni paridad de todas las suites |
| **P2: integrado, PR #24** | PydanticAI, CLI existentes, API y Ollama; DPAPI, allowlist por rol, contabilidad/fallback | 82 casos P2 aprobados; lote P0-P2 217 aprobados / 50 omisiones explicitas; CI verde y merge solo a integracion. Fakes locales; USD desconocido no gratuito |
| **P3: integrado, PR #25** | Worktrees, spec/build/review/gate/cierre recuperable, reviewer/verifier independientes, review-integrity y bootstrap opt-in | CI final verde: 276 aprobados/49 omisiones, replay 26 y regresion PS+Node. Alto riesgo no se fusiona; huerfanos preservados |
| **P4: integrado, PR #26** | FastAPI local experimental; lecturas, Documentos, acciones recuperables, alta/material, partes, run y consultas nativas, DPAPI, asignacion/limites, chat/propuestas y tutorial sin IA | PR #26 integrado solo en `integracion/python-engine`; CI Windows 914/50 y replay 26 verdes. No acredita paridad global ni habilita produccion |
| **P5: integrado, PR #28** | CLI compatible y diagnostico; notificaciones opt-in; Ollama local | PR #28 integrado solo en `integracion/python-engine`; 32 pruebas enfocadas, CI verde y suite Python final 943/54 sin fallos. Sin cuota real ni notificaciones externas |
| **P6: en curso** | Paridad P0-P5; selector por proyecto `Engine=py|ps`, paquete firmado, rollback y metricas | 49/49 suites legacy registradas (49 verificadas, 0 parciales), 606/606 aserciones enlazadas; 87 diferencias explícitas y ninguna suite pendiente de registro. Windows limpio, wheelhouse y corte siguen bloqueados hasta completar paridad y sus puertas |

**P0 no acredita paridad:** `legacy-suites.json` congela hashes/aserciones y
pytest ofrece su ejecucion legacy. La paridad se registra en
`python-parity.json`; solo `budget.tests.ps1`, `budget-integration.tests.ps1`
y `queue.tests.ps1` estan verificadas y el resto sigue pendiente.
La cantidad inicial 19 PS + 23 Node era anterior: se descubren las 48 actuales,
no se excluyen suites nuevas para encajar ese numero. Portar la implementacion
de cada regla y su test corresponde a P1-P6.

**Evidencia P0 local:** 47 pruebas pytest aprobadas (49 omitidas explicitamente
sin `--legacy`); replay independiente de las 22 observaciones del motor:
26 aprobadas. DPAPI interoperable PS/Python, estados/entradas/salidas y
archivos sinteticos, aislamiento de venv y protecciones del ZIP comprobados.
La configuracion CI Windows esta escrita, no se declara CI remoto aprobado.
El lote legacy completo fue detenido, no se acredita como aprobado. Las
selecciones posteriores de consola (1 aprobada, 62 s) y publicacion local
(1 aprobada, 204 s) pasan; el wrapper ya no fuerza el fichero de proveedores
a los tests Node y recoge salida parcial con limpieza del arbol por PID.
**CI remoto `26c7e20`:** Python P0 contracts (41563037624) aprobado; pasos
Node y PowerShell de Local engine regression (41563037413) aprobados.
Se supera la limitacion de no tener regresion legacy remota verificada;
Windows limpio del paquete y paridad nativa Python siguen pendientes.

**Empaquetado P0:** probado Python 3.14.7 x64 embebido oficial (12.673.909 bytes),
aislado de Python global, SQLite/TLS y DPAPI, con relocalizacion; venv normal
probado aparte sin pip/red. No se promete un venv dentro del embebido ni un venv
portable. El paquete actual no incluye FastAPI/PydanticAI, wheelhouse, modelo
Ollama o firma. Windows limpio requiere VM/equipo apropiado y sigue pendiente.

**Go/no-go:** GO para implementar P1 por orden explicita; NO-GO para
cambiar produccion o declarar paridad. P0 no llama proveedores: coste real de
IA 0 llamadas / USD 0. Riesgos, evidencias y comandos en
`engine\python\README.md`; no se inventan RAM, coste futuro o velocidad del motor
aun inexistente. Restricciones conservadas: no Hodie, no AutoPR/PrRemote/origin,
sin cuota real adicional, commits/push por bloques y PR sin fusionar.

## Estado vigente (2026-11-06) — fuente única de pendientes

**Fuera de este backlog:** tareas y PR del proyecto Hodie; las referencias antiguas a PR #2/#5 no son estado remoto vigente.

### Fase final: decisiones del titular (no requieren código)
Decisión del usuario (2026-11-02): todo lo de F4 que es responsabilidad suya y no implementación queda como fase final, después de F5.
1. Revisión profesional de avisos, condiciones/EULA y privacidad.
2. Contrato de OpenAI (Services Agreement / Terms of Use, inaccesibles por HTTP 403) y validación de modalidad/uso comercial de cada proveedor y suscripción.
3. Confirmar que el trabajo hecho con la cuenta corporativa no pertenece al empleador y revisar titularidad de salidas de las herramientas de IA usadas.
4. Aprobar plazos de retención/archivado por categoría (luego se implementan en F9.7).
5. Identidad, custodia y canal de firma reales (F3.5) y ensayo en Windows limpio (F3.2), cuando haya VM o equipo.

### F5.2: simulación de punta a punta sin cuota (2026-11-02)
- `engine\tests\pilot-e2e.tests.ps1` crea un proyecto temporal desde `engine\regression\seed` y ejecuta `run.ps1` con spec_writer, builder y reviewer simulados (sin IA, sin cuota, sin remotos). Resultado: «Todo OK» (36 comprobaciones).
- Cubre: tarea urgente que se salta la puerta de fase; puerta de fase F1→F2; «Depende»; espera por spec en Borrador y ejecución tras aprobarla; riesgo alto → `pr-pendiente` sin fusionar; tests en rojo con reintento y bloqueo tras 3 vueltas (nota en `revisar/`); bitácora; `main` en verde; pausa por cuota (exit 2), copia offline, restauración en otra carpeta y reanudación.
- Fallo real encontrado: el renombrado final de copia/restauración podía fallar con EPERM/EBUSY en Windows (antivirus). `project-backup.js` reintenta ahora hasta 8 veces con espera creciente (test nuevo en `project-backup.test.js`).
- Duración: 7–21 min según la carga del equipo; la CI la descubre sola (`local-regression.yml`, límite 45 min).
- No sustituye al piloto real (F5.1) ni a las pruebas con proveedores reales (F5.3/F5.4).
- Decisión del usuario (2026-11-02): autorizar una única tarea pequeña con Claude CLI en el proyecto `demo`; no usar Hodie ni publicar. Se implementó T-901 contra SPEC-001 aprobada, con tope temporal de 3 llamadas por tarea (configuración restaurada al terminar). Dos llamadas reales con `claude-sonnet-5-5`, coste reportado $0.14450; revisión de riesgo bajo, puerta `npm test` en verde y merge solo local en `target/main`. La prueba del archivo dio 5/5. La bóveda conserva la tarea cerrada y la bitácora/log generados; no se hizo commit ni push en el proyecto demo.
- F5.3 queda parcial: falta repetir una tarea corta por cada otro proveedor/modelo que se decida validar; no se amplía esta autorización a más cuota.
- `providers.tests.ps1` y `pr.tests.ps1` pasan con CLIs/`gh` falsos y un remoto Git local temporal; verifican fallback/pausa por cuota, límites de publicación, rama conservada y PR en borrador. No contactan proveedores ni GitHub, ni prueban una publicación real.
- Candidato local instalable: `software-factory-0.2.0-beta.1-windows-portable.zip`, 116 archivos, construido desde `a7409809c942a83cf27437d86a20c0d88aa43438`; verificación del ZIP extraído e instalación en un destino nuevo pasaron. SHA-256 del ZIP: `e63c74e5e8ca7a263cf73ace9063f4e0b13c0e7cc0144dd14e3f0c46601db68e`. Adjunto en el chat. Es beta sin Authenticode ni firma Ed25519 confiable; no certifica Windows limpio ni es una release.
- F5.4 (publicación/pausa real), F5.1 (piloto consentido) y F5.5 (decisión final) siguen pendientes. No se ha autorizado publicar en un remoto ni liberar; F5.5 depende también de las puertas humanas de F3/F4.

### F3 parcial: instalacion, recuperacion y distribucion verificables (2026-11-02)
- Publicada la matriz de compatibilidad conocida y el protocolo para ensayar en Windows limpio en `GUIA_DISTRIBUCION.md`; `GUIA_CONFIGURACION.md` enlaza la base local observada.
- La regresion automatizada ya cubre fixtures de empaquetado, firma con claves efimeras, actualizacion lado a lado, fallo durante copia y restauracion del proyecto con el motor anterior (`offline-package.test.js` y `project-backup.test.js`). No equivale a instalar desde cero ni a usar una identidad de firma confiable.
- Candidato de CI: `Portable distribution candidate` terminó en verde sobre `ef2d8c3622283e40e318ee8c43ecdac85739f94f` ([run 41484785591](https://github.com/littleGreen73/software-factory/actions/runs/41484785591)); el artifact `portable-candidate` caduca el 2026-11-16. Genera un ZIP temporal sin firma; no es una release ni se ha distribuido.
- Pendiente humano: ejecutar el ensayo de Windows limpio sin datos ni credenciales reales y decidir/custodiar identidad y canal de firma. La evidencia de CI/fixtures no sustituye esas puertas.
- Decisión del usuario (2026-11-02): dejar el ensayo de Windows limpio pendiente hasta disponer de una VM o equipo apropiado; no certificar compatibilidad de distribución en su ausencia.

### F4 parcial: privacidad, licencias y soporte (2026-11-02)
- Actualizada la comprobación documental oficial de Anthropic, GitHub Copilot y Gemini API. Google distingue nivel sin cargo (uso de prompts/respuestas y revisión humana; no enviar datos sensibles/confidenciales/personales) de nivel de pago; la UI de Proveedores muestra la advertencia y el enlace oficial.
- OpenAI: el Services Agreement y los Terms of Use siguen respondiendo HTTP 403, pero se verificó la guía oficial de datos de la API (sin entrenamiento salvo opt-in; registros de abuso hasta 30 días; ZDR requiere aprobación). El adaptador `openai-api` envía ahora `store: false` explícito (test en `api-runner.test.js`). DeepSeek: verificados sus términos de plataforma abierta en la URL oficial `cdn.deepseek.com` (Inputs/Outputs del integrador, obligaciones de datos personales, prohibición de sugerir asociación oficial). Ninguna de estas comprobaciones sustituye la revisión contractual.
- Inventario de procedencia por autoría Git documentado en `GUIA_CONFIGURACION.md`: titular (cuentas personal y corporativa), agentes de IA supervisados y commits automáticos del motor; sin contribuciones de terceros externos.
- Documentados el comportamiento de retención existente y un procedimiento de soporte que requiere fixture, revisión previa y consentimiento antes de compartir el diagnóstico. No se asignan plazos ni se activa limpieza automática.
- Pendiente humano: revisión profesional de avisos/condiciones, contrato OpenAI (403), confirmar titularidad del trabajo hecho con la cuenta corporativa y aprobar plazos de retención antes de uso comercial.

### Notas F2 (API directa, 2026-11-02)
- **Adaptadores:** OpenAI Chat Completions, Anthropic Messages, Gemini `generateContent` y DeepSeek Chat Completions. Los CLI existentes no cambian. Las claves y URLs base de cuentas personalizadas siguen cifradas con DPAPI.
- **Herramientas:** los adaptadores API reciben solo funciones locales declaradas según el rol: lectura/escritura limitada al workspace, tests con el comando exacto del proyecto y operaciones Git permitidas. No reciben un shell general ni acceso a archivos de credenciales; symlinks que salgan del workspace se rechazan.
- **Presupuesto:** se conserva una reserva persistente por invocación del agente, como los CLI; reintentos y respaldos reservan de nuevo. Las rondas de herramientas API se contabilizan en `turns` y tokens. El coste USD de API directa se marca desconocido: si hay límite monetario configurado, la política existente impide nuevas invocaciones después de una llamada con coste desconocido.
- **Sin uso real:** los contratos HTTP se verifican con servidores locales ficticios; no se han usado claves reales ni consumido cuota. La compatibilidad final y términos de cada proveedor requieren validación consentida/humana.

### Notas F1 (estabilidad y rendimiento, 2026-11-02)
- Corrección local (2026-11-03): carga paralela de objetos/estado, monitor `/api/watch`, cola directa sin auditoría Git y tipo de ficha derivado de `T-*`/`SPEC-*`. Las lecturas Git de Estado se paralelizan conservando la caché. En `demo`, auditoría fría de 10,45 s a 3,4 s; Tareas/Diseño/Documentos respondieron en 104–304 ms en la última medición. Suites Estado/índice/servidor: 41/41; proveedores: 10/10; navegación: 4/4. El 504 DPAPI fue intermitente bajo carga y dejó de reproducirse al repetir las suites completas; no se elevó el timeout ni se relajó el cifrado. Puerto 5680 detenido por orden del usuario. Falta medir proyectos grandes y certificar límites de respuesta.
- **Tutorial:** crear/simular/borrar el demo usan procesos asíncronos; el servidor sigue respondiendo durante la simulación y una segunda acción simultánea recibe 409.
- **DPAPI:** el ayudante PowerShell tarda ~14 s en frío y 4–5 s en caliente; el fallo intermitente venía del límite de 15 s. Ahora 60 s, asíncrono y serializado (altas/bajas concurrentes no se pisan); un timeout devuelve 504 con mensaje propio.
- **Arranque:** el servidor responde en 0,4–1,5 s; no era el cuello. La lentitud percibida era el recálculo del estado tras la caché de 2 s: 1,5–2,7 s por las 4 consultas `git` síncronas de la auditoría técnica. Con la caché por firma de `.git` (HEAD, index, refs, reflog; tope 30 s para ediciones sin indexar) las peticiones espaciadas bajan a 30–450 ms. Además, el estado de cada proyecto se precalienta al arrancar.
- **Límite conocido:** un cambio en el árbol de trabajo de `target/` sin `git add` puede tardar hasta 30 s en reflejarse en «repo limpio».

---

# Histórico

> Estado a 2026-10-29. Hecho: pipeline spec → build (TDD) → review (máx. 3 vueltas) → tests → cierre; filtro de riesgo (bajo = merge, alto = rama para revisión); brain en bóveda; motor compartido + plantilla + `new-project.ps1`; dashboard estilo Apple (`Abrir dashboard.bat`). `T-001` completada de punta a punta en el proyecto `demo`.

## Hoja de ruta: fases de implementación (orden propuesto, 2026-10-29)
| Fase | Contenido | Por qué ahí |
|---|---|---|
| ✅ **A · Consistencia de agentes** (hecha 2026-10-29) | Fijar modelo por agente; aislar entorno; `CONVENCIONES.md` + paquete de contexto; contrato de salida con un reintento | Que la factory trabaje siempre igual; poco esfuerzo |
| ✅ **B · Recuperación de fallos** (hecha 2026-10-29) | `-Resume`, tiempo máximo por agente, detección de cuota agotada, estado «pausada» en el dashboard | El ciclo ya funciona; el mayor riesgo es que se corte a medias |
| ✅ **C · PR automático (riesgo alto)** (hecha 2026-10-29, sin probar contra GitHub real) | Remoto GitHub + `gh pr create` | Cierra el filtro de riesgo; depende de crear el remoto |
| ✅ **D · Prompts versionados y regresión** (hecha 2026-10-29) | Prompts base en el motor con versión; registrar versión y modelo en logs/bitácora; `T-001`/`T-002` como tareas de referencia; más tests del motor | Cambiar prompts o modelo sin miedo |
| ✅ **E · Guía de uso** (hecha 2026-10-29) | README + guía de usuario | Con el flujo ya estable |
| ✅ **F · Memoria controlada** (hecha 2026-10-31) | `prompts/lecciones_conocimiento.md` propone lecciones en `wiki/lecciones/` y material anonimizado en `_para_conocimiento/`; la persona revisa y promueve | Aprender sin que los agentes se desvíen |
| ✅ **G · Coste y cuota** (medición hecha 2026-10-29; topes por tarea/proyecto y formulario hechos en v1.0 (e)) | Medir gasto por tarea; mostrarlo en el dashboard | Necesario antes de multiplicar proyectos |
| ✅ **H · LLM por API** (API directa completada en F2, 2026-11-02) | OpenAI, Anthropic, Gemini y DeepSeek configurables por proyecto/agente; convive con CLI | La validación con cuentas reales requiere consentimiento |
| **I · Escala** | Revisores de seguridad y UX; filtro de riesgo fino; n8n; tareas en paralelo | Después de lo anterior |

## v1.0 vendible (PR #5, rama `feat/v1-vendible`; sustituye a #2 ya fusionado, issue #4)
**Usabilidad (2026-11-01):** retirada la altura fija de una pantalla y los límites de altura de las tarjetas principales; expansión con altura natural y scroll vertical. Estado de plegado estable ante cambios del contador y sin alternancias por repetición de teclado.
**Orden de trabajo (2026-10-31).** 🧑 = necesita acción humana (no lo puede cerrar la factory).
1. ✅ **(j) rsc-harness**: verificador de hallazgos en Review y plan con hash (detalle abajo).
2. ✅ **(e) Tope de cuota y formulario**: los topes por tarea/proyecto (llamadas y USD) ya eran duros (reserva previa persistente, pausa por presupuesto). Nuevo **Configuración → Límites de gasto** (`GET /api/proveedores/config` → `limites`, `POST /api/proveedores/limites`): valida, conserva comentarios del `factory.psd1`, no escribe nada si un valor no vale. Tests `proveedores-store.test.js`.
3. ✅ **(h) Documentos y paginación**: filtro `revisar` («Solo dudas») y paginación real de `/api/objetos` y Diseño, de 50 en 50. Specs/Tareas envían página, filtro, búsqueda y fase al servidor; sus contadores usan totales, y las operaciones masivas cargan la colección completa explícitamente. Diseño pagina cada colección visible y carga todos los registros solo al abrir formularios que dependen de ellos. El endpoint legacy `/api/objetos?project=…` conserva la respuesta completa para clientes anteriores. Tests: `server.test.js`, `objetos.test.js`, `methodology.test.js`.
4. ✅ **(i) Recuperación de disposiciones Git externas/no convencionales**: comando `inspect` de solo lectura y preflight de backup reportan disposiciones y acciones seguras; los layouts no portables se bloquean antes de escribir. No reescribe Git.
5. ✅ **(k) Multiproyecto, cola global y versionado**: se conserva un motor compartido y proyectos separados; `run.ps1` mantiene una cola de una tarea a la vez entre procesos/proyectos y las etapas directas se serializan. `engine/VERSION` debe coincidir con `engine/package.json`, se registra en estado/uso/bitácora y queda verificada dentro del paquete portable. No se habilita paralelismo.
6. ✅ **(f) Proveedor por API directa**: adaptadores HTTP locales con herramientas allowlist, claves/URLs protegidas con DPAPI, coste desconocido tratado por los topes actuales y pruebas con endpoints ficticios. No se ha usado cuota real; revisar términos y probar cuentas solo con consentimiento (F4).
7. ✅ **(g) Fase F, memoria controlada**: `lecciones_conocimiento.md` escribe conocimiento reutilizable solo en la bóveda del proyecto y propuestas anonimizadas en `_para_conocimiento/`; no promueve ni copia nada automáticamente a la bóveda general.
8. 🧑 **(a) Instalación/retirada portable en un Windows limpio** (la CI Windows/Node 24 remota ya está en verde).
9. 🧑 **(b) Distribución autenticada**: identidad de firma real, canal de entrega, rotación/revocación y actualización con rollback (la firma Ed25519 y la verificación están preparadas).
10. 🧑 **(c) Legal**: procedencia/derechos de componentes, términos de proveedores (OpenAI pendiente por 403), EULA y privacidad, aviso MIT.
11. 🧑 **(d) Pilotos consentidos** con volúmenes reales y revisión integral de decisiones/recuperaciones.

**Backlog posterior a v1.0:** carril rápido FTD, memoria entre sesiones, `gaps.md`, 01-TOOLS, rúbrica de prompts, hooks de reglas, revisores de seguridad/UX en paralelo, filtro de riesgo fino, n8n, tareas en paralelo, ejecutable (Electron/Tauri/SEA).
Ideas adaptadas (no copiadas) de [ericrisco/rsc-harness](https://github.com/ericrisco/rsc-harness) (MIT), evaluadas contra ODD→SDD→TDD y la puerta de fase:
- ✅ **Plan con hash antes de acciones masivas** (2026-10-31): `POST /api/plan {op, ids, motivo, altos}` simula la acción sin escribir (mismas funciones del servidor en modo simulación) y devuelve `efectos` + `planHash` (SHA-256 de acción, tareas, motivo, efectos y huella de los ficheros de esas tareas, sus filas del TEC y la tarea en curso). Con 2+ tareas, `descartar`, `restaurar`, `devolver`, `pausar`, `reanudar`, `cerrar` y `design/handoff` exigen `planHash`; si no coincide responden **409 `PLAN_CAMBIADO`** con el plan nuevo y no escriben nada. El panel muestra el plan exacto (aplicadas, omitidas y motivo, huella) y solo aplica ese; con una sola tarea sigue la confirmación de siempre. Tests: `objetos.test.js` (plan), `methodology.test.js` (`planTexto`).
- ✅ **Verificador de hallazgos en Review** (2026-11-01): `reviewer.md` 1.1.0 emite una línea `HALLAZGO: severidad | confianza | ubicación | defecto | evidencia | arreglo` por defecto, con pasadas ordenadas; bajo 80 % de confianza es `[pregunta]`. El motor deduplica, solo un `blocker` con confianza ≥ 80 y evidencia devuelve la tarea al builder (los `should-fix`/`nit` no bloquean) y sin líneas `HALLAZGO` respeta el `VEREDICTO` antiguo. Opcional `VerifyFindings = $true` (por defecto no, cuesta 1 llamada más): el agente `verifier` 1.0.0 intenta refutar cada blocker; sin respuesta clara se confirma. Resumen «N reportados → M únicos → K confirmados (R refutados)» en el estado, en `.factory/logs/<id>-hallazgos.json`, en la salida de la etapa y en la ficha de la tarea (tarjeta «Revisión: hallazgos»); el feedback al builder solo lleva los confirmados y los should-fix. Stubs por agente para tests: `FACTORY_AGENT_STUB_<AGENTE>`. Tests: `findings.tests.ps1` (7 casos), `objetos.test.js`, `methodology.test.js`. Pendiente: regresión con agentes reales (necesita cuota autorizada).
- 🗂️ **Backlog posterior a v1.0** (decisión del usuario, sin implementar):
  - **Carril rápido FTD**, variante (a) compatible: `tipo: rapida` + documento FTD como spec ligera que una persona pone en `estado: Aprobada`; respeta la puerta de fase y «Depende», solo riesgo bajo, TDD con un test por punto de la lista y botón «Promover a spec». Se descartan saltarse la puerta de fase (b) y la spec.
  - **Memoria entre sesiones**: punto de control observable (rama, HEAD, ficheros cambiados, estado; sin prompts, contenido ni secretos), ≤4 KB, local, 30 días, desactivable; se inyecta al reanudar tareas pausadas/interrumpidas.
  - `gaps.md` como formato de las «dudas» del wiki; carpeta por herramienta con `.env.example`, README y test de conexión de solo lectura; rúbrica objetiva antes de aceptar prompts/skills; hooks que hagan cumplir reglas (no commit en main, confirmar comandos destructivos, documentar antes del primer cambio); memoria/consejos de equipo compartidos.
  - No se adopta su instalador, su catálogo de skills ni la dependencia de Claude Code para las guardas.

## Hecho: independencia del revisor (2026-10-31, v1.0, idea de Foreman)
- Ampliación: comparación efectiva de rama/HEAD, índice y contenido del worktree antes/después del reviewer y verifier. Restaura cambios no autorizados preservando cambios previos, incluso archivos no versionados/ignorados, y bloquea con riesgo alto; una recuperación incompleta conserva la copia y avisa.
- Puerta `diff_matches_claims` (idea de disler/super-simple-software-factory): exige `FICHEROS:` igual al diff real y ningún cambio pendiente de commit. Diferencias/ausencia vuelven al builder con hallazgo, y bloquean al agotar vueltas. Renombrados declaran origen y destino. Activa por defecto, compatibilidad explícita con `DiffMatchesClaims = $false`.
- Prompts: builder 1.2.0, reviewer 1.1.2. Tests: `review-integrity.tests.ps1` (restauración, commits/rama, excepciones, verifier, declaraciones exactas/ausentes/diferentes, renombrados y cambios sin commit). Plan actualizado.
- El reviewer y el verifier reciben solo la tarea, la spec aprobada, el contexto del proyecto, el **diff real** que genera el motor (`git diff <base>...HEAD`, tope `MaxDiffChars` = 40 000) y el estado de los tests según el motor (la puerta de tests va después de la revisión).
- Nunca la salida, el razonamiento, el resumen, el feedback ni los mensajes de commit del builder: se retira `git log` de sus herramientas. El feedback del reviewer sigue yendo solo al builder.
- `reviewer.md` 1.1.1 (sección «Independencia»; ya no supone «tests en verde»). Hook de test `FACTORY_PROMPT_CAPTURE` (guarda el prompt que recibiría cada agente, sin llamar a la IA).
- Tests: `reviewer-independence.tests.ps1` (marcas únicas del builder en su salida, commit, feedback y log no aparecen en el prompt del reviewer ni del verifier; diff recortado), `methodology.test.js`.

## Hecho: editor Markdown único (2026-10-31)
- Todo `data-md` abre ahora `abrirDocumento()` en la vista Documentos, incluido el acceso desde fichas, tarjetas, Wiki/Dudas y REQ/FR/RF; se conserva `data-linea` para seleccionar la línea de destino y se reutiliza la pestaña abierta.
- Las notas nuevas creadas desde Wiki o Diseño también van a la pestaña Documentos. Al navegar desde una ficha o panel Wiki se cierra ese panel y se activa Documentos.
- Retirado el diálogo-editor simple de `editor.js` y la lógica auxiliar/CSS que solo servían para él. Se mantiene una sola interfaz con pestañas, modos Editar/Dividido/Leer, formato, guardado, duplicar, renombrar, copiar ruta y avisos de dudas.
- Tests: `editor-unico.test.js` verifica entradas `data-md`, REQ/FR/RF, Wiki/Dudas, notas nuevas, reutilización de pestaña, salto de línea y ausencia del editor antiguo.

## Hecho: Documentos, FR/RF y wiki enlazados, modo foco (2026-10-31, PR #2)
- **Títulos clicables:** documentos relacionados y seleccionados como `{ruta, rel, nombre, titulo, tipo}`; el título abre el editor (`data-md` relativo a la bóveda). Fuera los botones «Abrir»/«Abrir en el editor» de Diseño, Estado y fichas; se mantiene «Copiar ruta».
- **Causa del «enlace fuera de la bóveda»:** `realRutas` daba la ruta real de la unión y `mdstore.resolver` la rechazaba. Ahora el servidor añade `rel` y `resolver` traduce rutas absolutas de la bóveda real a la unión.
- **FR/RF:** «FR-001 · título» y «RF-nn · título» con salto a línea (`frDetalle`, `rfDefiniciones`); «no encontrado» y «sin título»; avisos en Diseño; plantillas REQ/SPEC y `spec_revision.md` piden título corto.
- **Wiki/Dudas:** chips a 0 atenuados con «+», pestaña Dudas, frontmatter en chips, wikilinks navegables o creables, Editar, «Marcar resuelta» (`POST /api/wiki/resolver-duda`, token + confirmación, mueve a `revisar/resueltas/`). Documentos: etiqueta *duda*, aviso y filtro «Solo dudas» (cierra el pendiente de filtro `revisar`); nombres largos alineados con tooltip.
- **Selector de fase** con el estilo del selector de proyecto (también formularios y consola).
- **Modo foco** de etapa (solo UI): vía animada, pulso a la tarjeta, Esc/clic fuera, «Siguiente» y «Bloqueada por …», `prefers-reduced-motion`.
- Tests: `ampliacion.test.js` (11), `server.test.js` y `objetos.test.js` ampliados; suite Node completa (22 ficheros) y `contract`/`core` PowerShell en verde. Sin cuota real.

## Hecho: Fases, navegación, Documentos y chat con IA (2026-10-31)
- **Puerta de fase:** `factory.ps1 next` no avanza a una tarea de otra fase mientras la anterior (diseño/desarrollo) no esté terminada, ni mientras falte alguna «Depende de». Excepción: `prioridad: urgente` o `tipo: hotfix`. `run.ps1` y el panel muestran el motivo de la espera. Tests en `shared.tests.ps1` y `objetos.test.js`.
- **Consola:** si el servidor no responde muestra un aviso claro con «Reintentar» y reintento automático cada 5 s (antes: «Failed to fetch»).
- **Navegación:** en Desarrollo, las tareas en cola y las ramas por revisar abren la vista Tareas con su ficha; en Diseño, los chips enlazan a la vista con los filtros adecuados (`nav.js`, `nav.test.js`).
- **Vista Documentos:** árbol, pestañas, edición/previa/dividida, wikilinks `[[x]]`, backlinks, esquema, crear/duplicar/renombrar (reescribe wikilinks), búsqueda y aviso de cambios sin guardar (`documentos.js`, `mdstore.js`, `/api/md/*`).
- **Obsidian:** los enlaces `obsidian://` se sustituyen por el editor; queda solo «Abrir la bóveda en Obsidian» en el menú «Más».
- **Chat con la IA** (pestaña en la consola): conversación con historial sobre el proyecto y su bóveda (agente de solo lectura, cwd = bóveda). Propone cambios a documentos que se muestran como diff y solo se aplican al confirmar (máx. 5 por respuesta, sin borrados, con copia en `.factory/md-backups`). Cuesta cuota: exige confirmar. Tests `chat.test.js` y `console.test.js`.
- Diagnóstico de CLI disponible en Configuración general. Chat y presupuestos probados con CLI falso. Los fallos de PR/publicación se reprodujeron: los fixtures bare no eran compatibles con `safe.bareRepository=explicit`; se corrigió el acceso de los tests, sin debilitar Git ni cambiar los remotos reales. Publicación evita además reutilizar un script falso aún bloqueado. El filtro de dudas (`revisar`) en Documentos quedó hecho en la ampliación siguiente.

## Agentes opcionales (2026-11-02)

- Implementados en PowerShell, sin migracion: `triaje`, `documentation`, `release_manager` y `knowledge_curator`, prompts 1.0.0 con frontmatter, contratos JSON y etapa `assist`. `OptionalAgents = @()` por defecto; no alteran automaticamente tareas, releases ni promocion de conocimiento.
- Guia para nuevas bovedas en `03_Arquitectura_y_Codigo/AGENTES_OPCIONALES.md`; prompts centrales reutilizados, ajustes aditivos locales. Las bovedas existentes no se modifican.
- Decision conservadora: Tiers son recomendaciones (0 texto, 1 local, 2 funcional/contratos, 3 critico/incertidumbre); no sustituyen las puertas actuales. La persona decide si adopta la clasificacion.
- Pendiente consentido: evaluar calidad con agentes reales y revisar propuestas/anonimato; los contratos locales no certifican decisiones de negocio. No se ha gastado cuota.
- Validado con stubs: `optional-agents`, `contract`, `core`, `providers`, `budget-integration` y `reviewer-independence` PowerShell; paquete offline 13/13, incluidos prompts, helper y guia nuevos. Un pase tuvo un bloqueo transitorio Windows EPERM al renombrar un fixture; la repeticion completa paso sin cambios.
- Publicacion de los bloques anteriores: commits `3a46283` y `18baf4e` enviados a la rama actual usando la identidad ya configurada del propietario tras el rechazo de la cuenta activa; sin cambiar `origin` ni la cuenta global.

## En curso: producto local, tutorial y almacenamiento

### Ampliación ODD/SDD/TDD + BDD (checkout del PR #2)

- REQ por fase con resultado/indicador/evidencia; formulario genera REQ-Fn-NN sin sobrescribir documentos previos. Spec/revisión requieren escenarios EA-NNN Dado/Cuando/Entonces trazables a FR/SC.
- Builder 1.1.0 pide tests antes del código y evidencia escenario → rojo/verde; no fabrica resultados de negocio ni rojos artificiales.
- Diseño por fase con contexto transversal explícito, resumen global compatible, grupo sin fase y enlaces/acciones masivas filtrados por incremento.
- Motivo obligatorio y confirmación expresa para todos los descartes (incluidas fases abiertas), con validación API previa al lote y rechazo de estado corrupto.
- Puertas del motor preservadas; pruebas dirigidas incluyen que urgente/hotfix NO permite ejecutar una spec sin aprobar. No se consume cuota real para validar prompts.
- Validación local completada: 7 archivos Node dirigidos (server, objetos, methodology, nav, document-index, newproject, offline-package), bridge/shared PowerShell y humo HTTP aislado en 5680 cerrado al finalizar; fixtures/proveedores falsos, sin cuota real. El caso nuevo de validación previa de descarte se repitió tras corregir el fixture de carpeta aún inexistente.
- Ampliación preparada en `feat/producto-local-beta` para el PR #2; el usuario ha autorizado incorporarla a su publicación. No fusionar automáticamente. La regresión de prompts con IA real y la certificación comercial siguen fuera de esta validación.

- **Tutorial interactivo implementado:** genera el proyecto `demo` (solo existe durante el tutorial), guía en 14 pasos sobre la UI real con comprobación automática, simula el motor sin cuota y borra la demo al terminar (una `demo` previa sin marcador se mueve a `demo.respaldo-*`). **Decisión tomada en autonomía (revisar):** la demo se elimina al terminar y se regenera limpia en cada inicio del tutorial. Tests: `tutorial.test.js` y `tutorial-demo.test.js`. Pendiente: recorrido visual completo en navegador por el usuario; la simulación bloquea el servidor ~30 s mientras corre.
- **Entorno:** en este equipo la protección DPAPI (`protect-provider-values.ps1`) tarda ~13 s, cerca del límite de 15 s de `proveedores-store.js`; un test de server falla de forma intermitente por ello.
- **Almacenamiento implementado:** Node 24 + SQLite integrado, base derivada `.factory\documents.sqlite`, FTS5, cambios externos y paginación de documentos/búsqueda/backlinks/chat. Ingestión incremental JSONL con checkpoints, BOM y líneas parciales; errores de datos terminados inválidos explícitos. Markdown/JSONL/estado siguen siendo autoritativos. Workers liberados tras inactividad.
- **Límites implementados:** reservas persistentes antes de cada llamada/reintento/fallback/chat; límites por tarea/proyecto, coste desconocido conservador y pausa por presupuesto. Configuración por `factory.psd1` y, desde v1.0 (e), formulario Configuración → Límites de gasto. El gasto monetario no es un tope duro para una llamada en curso.
- **Control y recuperación:** aplicar un diff exige la versión revisada; no sobrescribe cambios externos. Guardar mientras sigues escribiendo conserva el borrador posterior como pendiente. Copia offline SHA-256 y restauración en destino nuevo, incluidos worktrees normales de la factory y bóvedas adoptadas, sin alterar los punteros originales. Almacenes Git externos y enlaces no soportados se rechazan explícitamente. El índice se reconstruye desde las fuentes. No hay retención/borrado automático.
- **Revisión previa de ejecución:** consola/chat muestran configuración efectiva, proveedor/modelo, rutas, argumentos, efectos y límites sin ejecutar agentes; una configuración modificada invalida la revisión. Publicación distingue auto-merge de borrador, y tests avisa de los permisos del comando. Los asistentes respetan el proveedor configurado, sin cambiar `AutoPR`, `PrRemote` ni remotos.
- **Chat y escala reforzados:** aplicación de propuestas mediante un único registro indexado y control de historial obsoleto; no se concatenan colas JSONL incompletas. El motor obtiene el contexto leyendo hacia atrás hasta 13 mensajes. Benchmark sintético reproducible hasta 10.000 documentos y 100.000 registros, con memoria/disco/payload; se evita el borrado FTS de entradas aún inexistentes y se adapta la reconciliación a 2–60 s.
- **Metadatos y auditoría indexados:** esquema 2 con migración desde esquema 1, tareas/specs incrementales, trazabilidad/fichas/objetos desde SQLite y auditoría técnica con las tareas, fechas y TEC indexados; Git sigue siendo una consulta en vivo. Bóvedas compartidas excluyen tareas ajenas. Cambios autenticados invalidan cachés al terminar la respuesta; fuentes estructuradas demasiado grandes fallan explícitamente.
- **Resúmenes indexados:** Diseño obtiene requisitos/specs/TEC/tareas en el worker; Desarrollo obtiene la cola desde SQLite y excluye tareas en espera ajenas. Conserva las reglas para tareas sin propietario y rechaza `state.json` dañado. Adjuntos, logs y Git siguen siendo lecturas en vivo.
- **Paquete offline:** constructor por lista permitida, manifiesto SHA-256, verificación de archivos extra/rutas/enlaces y copia a destino nuevo sin ejecutar scripts. Excluye registro, credenciales y proyectos. Instalación aislada del código real (99 archivos) responde por HTTP con tutorial/editor/diagnóstico, sin IA. Requiere una huella confiable externa; todavía no autentica al distribuidor ni actualiza instalaciones.
- **Retirada portable conservadora:** comando offline que valida manifiesto y enlaces antes de borrar, elimina solo archivos declarados sin modificar y conserva datos, archivos modificados, carpetas y manifiesto. No usa borrado recursivo de la instalación ni retira accesos directos ajenos; fixtures prueban preservación y rechazo de enlaces.
- **Autenticidad preparada, no publicada:** firma separada Ed25519 y verificación con clave pública externa de confianza, seguida de comprobación de hashes. Tests con claves efímeras rechazan clave incorrecta y contenido alterado. No se ha creado una identidad real de firma, canal de entrega ni rotación/revocación; no es Authenticode.
- **Condiciones de proveedores inventariadas:** fuentes oficiales de Claude Code/Anthropic y GitHub consultadas; documentación de autenticación de Codex contrastada. Los contratos OpenAI devolvieron HTTP 403, por lo que su revisión queda explícitamente abierta. La guía separa CLI, suscripción, API, reventa y datos; no otorga permisos comerciales ni licencia al código propio.
- **Regresión de resúmenes y paquete:** 19 archivos Node verdes por separado con timeout, incluidos 11 casos de distribución/firma/retirada/actualización y arranque del código real actualizado. Las 14 suites PowerShell estaban verdes y no se modificó el motor PowerShell en este bloque. Smoke de la copia portable detenido en 5680 y fixtures eliminadas; sin commits, publicación ni consumo real.
- **Licencia elegida por el usuario:** MIT para código propio y documentación, `LICENSE` y metadatos del paquete; el constructor portable exige incluir el aviso. No licencia proyectos de clientes ni servicios externos. Sigue pendiente revisión de procedencia/derechos y obligaciones de terceros.
- **Plantilla y prompts incluidos:** el prompt adjunto de `Plantilla-Proyectos` coincide byte a byte con `template/vault/prompts/lecciones_conocimiento.md`, ya versionado. `AGENTS.md` del repositorio es la variante genérica de factory, no las instrucciones personales de la carpeta adjunta. El paquete incluye los diez prompts del flujo y los tres agentes base. Bóvedas adoptadas reciben instrucciones/prompts obligatorios ausentes sin sobrescribir los propios; 27 tests de creación y paquete verdes.
- **CI y seguimiento preparados:** regresión en PR/push a main/manual, check de issue abierta del mismo repo (`Closes` para resolución completa, `Refs` para parcial) y generación manual de ZIP candidato verificado tras extracción. Plantillas de issue/PR y `GUIA_DISTRIBUCION.md` incluidas; 15 pruebas de política y paquete verdes. Consulta remota: Issues habilitado, sin workflows publicados ni issues/PR abiertos; protección de rama no disponible por el plan privado (403), auto-merge desactivado. No se cambia privacidad ni se publica automáticamente.
- **Cierre de issue exacta:** helper compartido valida URL de issue y conserva `owner/repo#N`; publicación solo abrevia cuando coincide con el repositorio destino. Evita cerrar la issue equivocada con el mismo número y rechaza enlaces inválidos antes de publicar la tarea. Suites dirigidas de referencia/PR/publicación con Git local y gh falso, sin cambiar configuración ni remotos reales.
- **Publicación autorizada:** el usuario autorizó rama `feat/producto-local-beta`, commit/push e issue/PR hacia `main`, incluyendo el trabajo previo revisado sin datos privados. Issue de entrega funcional: https://github.com/littleGreen73/software-factory/issues/1. El alcance de cierre no incluye certificación comercial, Windows limpio, firma real, condiciones legales o pilotos. La cuenta integrada dio 404; uso explícito de gh con cuenta personal autorizado, sin cambiar login global ni remotos.
- **Regresión previa a publicación:** 20 archivos Node y las 15 suites PowerShell actuales pasan localmente con fixtures/CLI falsos. La salida stderr esperada del gh falso no es un fallo de suite; se verifica el código de salida. Checks remotos pendientes hasta abrir el PR, sin afirmar Windows limpio ni IA real.
- **Primer CI remoto:** enlace PR-issue correcto; empaquetado detectó plantillas presentes localmente pero ocultas por `vault/`. La exclusión se restringe a `/vault/` y se versionan CONVENCIONES, LEEME de tareas/partes y marcador de blocked. La prueba de empaquetado exige todos los archivos obligatorios y detecta la diferencia de checkout; no se omite el fallo.
- **Compatibilidad detectada en runner Windows:** rutas 8.3 y largas se canonizan con `realpathSync.native`; el backup conserva el alias de origen para reubicar estados sin necesitar el proyecto original. Fixtures canónicas evitan comparaciones falsas. La ejecución de suites PowerShell permite stderr esperado de CLI falso y falla según el código de salida, manteniendo errores de scripts explícitos.
- **Skill portable creada:** `sube-conocimiento` versionable e incluida en el paquete; copias idénticas instaladas en carpetas personales Claude/Copilot, sin afirmar que el cliente ya las recargó. Conserva documentación en el proyecto y transfiere únicamente síntesis reutilizable anonimizada a la general, sin secretos, duplicados, commits o pushes. ChatGPT requiere herramientas/conector autorizado para guardar, no tiene acceso local por adjuntar instrucciones. Fuente y nota de arquitectura anonimizadas añadidas a Knowledge, con índice/log actualizados, sin commit ni datos de cliente.
- **Escala HTTP medida:** fixture del esquema actual con 10.000 documentos/1.000 tareas/500 specs/100.000 mensajes; cantidades, paginación sin duplicados y edición externa verificadas. Indexación inicial 50,28 s, reconciliación sin cambios 11,71 s; paginación completa 488 ms. Búsqueda/chat calientes acotados; objetos 590.261 bytes y Diseño 149.215 bytes siguen sin paginar. Base 184.373.248 bytes, RSS muestreado 196.194.304 bytes; no capacidad garantizada ni pico aislado por worker. Servidor temporal cerrado, datos sintéticos eliminados; artefacto de medición conservado en la sesión.
- **Actualización offline preparada:** nueva carpeta con aplicación verificada y archivos locales conservados, sin alterar ni activar la instalación anterior. Rechaza aplicación modificada, colisiones y enlaces; comprueba cambios durante copia y limpia solo su staging ante fallo. Registro mantiene rutas y DPAPI el mismo perfil. No copia/migra proyectos externos ni ofrece rollback de cambios posteriores; eso requiere copias de proyectos y validación adicional.
- **Actualización y migración comprobadas:** 11 casos de paquete, incluido construir/instalar/actualizar el código real y arrancar su dashboard con registro y configuración ficticios conservados. Comprobación en navegador de Diseño, árbol de Documentos y migración DPAPI: cancelar no envía la mutación; aceptar protege el valor ficticio sin mostrarlo. Preview aislada detenida en 5680; no se invocan agentes ni se usan credenciales reales. No certifica Windows limpio ni rollback de proyectos.
- **Recuperación previa reforzada:** antes de publicar la copia se comprueban de nuevo raíces, inventario y hashes de todas las fuentes; rechaza ediciones tardías, altas y bajas. 17 pruebas dirigidas verdes: 5 de copia/restauración y 12 de paquete/actualización. El ensayo con código real y dos versiones de metadatos restaura documentos, historial y presupuesto en destino nuevo tras cambios incompatibles simulados; el motor anterior abre la copia recuperada sin borrar el proyecto alterado. Rechaza downgrade y versiones incoherentes del manifiesto. No certifica migraciones reales ni bloqueo transaccional; exige escritores detenidos.
- **Credenciales locales protegidas:** variables de proveedores personalizados cifradas con Windows DPAPI para el usuario actual, migración explícita del legado, sin devolver claves/URL al navegador ni sobrescribir archivos corruptos. El motor rechaza errores de configuración/descifrado antes de invocar IA. No es portable a otro perfil/equipo ni protege frente a procesos de la misma cuenta. Configuración, revisión y ejecución comparten la ruta de proveedores.
- **Validación del esquema 2 y DPAPI:** 18 archivos Node y 14 suites PowerShell verdes con fixtures/CLI falsos. Smoke HTTP de migración y auditoría sobre fixture aislada en 5680, servidor detenido y temporales eliminados. La revisión visual de DPAPI, antes bloqueada por el canvas, se comprobó durante la actualización portable; la auditoría conserva validación API, no revisión visual integral. Se corrigieron la validación de arrays JSON en PowerShell y la precisión de fechas de cierre; la revisión previa permite hasta 30 s para el arranque de PowerShell bajo carga.
- **Arranque y soporte:** versión `0.2.0-beta.1`, comprobación de Node/puerto/readiness, acceso directo opcional, diagnóstico saneado con vista previa y descarga local. CI Windows/Node 24 preparada con proveedores falsos; no se ha ejecutado remotamente.
- **Evidencia local:** 18 archivos de tests Node y 14 suites PowerShell en verde con fixtures y CLI falsos; benchmark hasta 10.000 documentos/100.000 registros, restauración de fuentes/estado/worktrees y límites concurrentes. Recorrido de las 16 lecciones sin peticiones, preferencias y errores de persistencia, editor con escritura durante guardado y paginación visual sin duplicados. PR/publicación locales corregidos. La regresión detectó y corrigió una carrera de cierre de procesos/log al agotar un timeout. No equivale a certificar una instalación Windows limpia ni compatibilidad comercial de proveedores.
- **No cerrado antes de vender:** instalación/retirada portable aún sin prueba en Windows limpio; distribución autenticada y actualización/rollback; validación del diagnóstico Git con layouts reales consentidos; rendimiento HTTP completo y validación de volúmenes reales consentidos; revisión integral de todas las decisiones y recuperaciones; procedencia/derechos de componentes, términos de proveedores, textos legales y pilotos consentidos. Algunos detalles conservan lectores de archivos; las ejecuciones de fichas ya usan el índice y muestran hasta 100 con total explícito. La migración DPAPI no acredita privacidad total. Un tutorial terminado no significa producto listo para vender.

## Hecho: Capa Apple del panel y proveedor visible (2026-10-30)
- **Diseño:** capa al final de `factory.css` (sin cambiar tokens de color, contraste AA intacto): materiales translúcidos (`saturate+blur`) en barra lateral, ficha, diálogos, consola y toast con fallback sólido (`@supports`, `prefers-contrast`, `prefers-reduced-transparency`); fuente SF primero; foco de 2 px; `:active` en botones; 44 px con puntero táctil; iconos SVG de trazo en la navegación y el logo. Prototipo completo (menú «Más», señales, anillos de cuota, desvío por cuota, vía de chevrones) en `/prototipo/apple`.
- **Proveedor:** la actividad en vivo y la ficha de tarea muestran `proveedor · modelo` por llamada.
- Pendiente del rediseño: panel de señales, anillos de cuota y desvío en la línea de montaje real, píldora deslizante en las pestañas, quitar los `style=` inline. (Hecho: menú «Más» en la cabecera con Tema, Nuevo proyecto y Guía.)

## Hecho: Proveedores de IA intercambiables, parte B (2026-10-30)
- Adaptadores `copilot` (GitHub Copilot CLI, el primero), `codex` y `claude` en `agent-runner.ps1`; `Provider`/`Providers` por rol, `ProviderFallback` (respaldo por cuota) y `ProviderModels` en `factory.psd1`. El proveedor se anota en `usage.jsonl` (con `premiumRequests` en Copilot), logs y actividad en vivo. Tests con CLI falsos en `engine\tests\providers.tests.ps1`. Ver `GUIA_CONFIGURACION.md` §3.
- Estado histórico: el proveedor/modelo por llamada ya se muestra en el panel; API directa se implementa en F2; siguen pendientes solo pruebas reales consentidas y revisión legal en F4.

## Hecho: Auto-merge en riesgo bajo (2026-10-30)
- `publish.ps1` lee el riesgo de la bitácora (corregida la regex: cabecera y «Riesgo:» están en líneas distintas) y, con `AutoMergeBajo = $true` en `factory.psd1` (apagado por defecto), abre el PR listo y activa `gh pr merge --auto --squash`. Riesgo alto o desconocido: borrador. Tests en `publish.tests.ps1` (4 nuevos). Plan completo en `PLAN_MVP_HODIE_Y_PROVEEDORES.md`.
- Pendiente: activarlo en Hodie tras fusionar Hodie#55 y marcar `tests` como obligatorio; decidir si `run.ps1` publica solo al cerrar; mostrar el riesgo en `console.js`/`salida.js`; **Parte B** (adaptadores de proveedor de IA: `codex` primero, `Provider` por rol, respaldo por cuota).

## Hecho: Descartar y restaurar tareas del backlog (2026-10-30)
- **Qué faltaba:** no había forma de quitar de la lista de envío (ni de la cola) las tareas que ya no se querían mandar a la factory.
- **Cómo:** carpeta `tasks/discarded/` en la bóveda (el motor no la mira). Descartar una tarea de la cola la mueve ahí marcándola (`estado: descartada`, `descartada:` y `motivo:`); descartar una del TEC que nunca se envió deja un fichero de marca (`stub: true`) para que no vuelva a ofrecerse; restaurar mueve de vuelta a `pending/` (o borra la marca). El TEC no se toca. Se rechaza descartar una tarea hecha o en ejecución.
- **Servidor:** `POST /api/tareas/descartar` y `/api/tareas/restaurar` (token, Host y Origin; ids `T-nnn`). **Panel:** «Descartar las marcadas» (con motivo) en Enviar a Desarrollo, botones Descartar / Restaurar en la ficha de la tarea y filtro **Descartadas** en Tareas. Las descartadas no cuentan en specs, fases, huecos ni en el contador de la barra lateral.
- Tests: 4 nuevos en `objetos.test.js` (14 en total). **Engranajes:** ahora giran rápido si la etapa trabaja, lento si está pausada o con fallo y quedan parados si no hacen nada.
- **Ruedas que no se movían:** el panel solo se refrescaba si ya había una tarea en curso al cargar; si lanzabas la factory desde la consola seguía mostrándola parada. Ahora se refresca al lanzar y una consulta ligera cada 8 s detecta arranques externos (probado con un proyecto de prueba: las ruedas cambiaron en 5 s).
- **Salida de la consola como panel** (`salida.js`): parser del texto de `run.ps1` (tarea, etapas, cierre, pausa, bloqueo, avisos), estado del motor como ficha y prompts de bóveda como documento; «Ver salida en bruto». Test `salida.test.js` (6).
- **Marcar como hecha a mano** (`POST /api/tareas/cerrar`): T-005 (limpiar Spec Kit) ya estaba hecha por el commit `0776259` del 26/10 y la factory la bloqueó en el spec_writer ($0,2 de lista). Ahora la ficha avisa si hay commits que citan la tarea y ofrece «Marcar como hecha» (y «Marcar como hechas» en Enviar a Desarrollo): pasa a `done/` con `cierre: manual` (stub si nunca se envió). Test en `objetos.test.js` (21).
- Pendiente: que la factory compruebe sola, antes de llamar al spec_writer, si el STATUS/BITACORA de la bóveda dicen que la tarea ya está hecha.
- **Tareas manuales por entorno (🍎):** el TEC ya traía la columna Entorno; T-002 (Atajo de iOS, solo Mac) llegó a un agente, que la bloqueó con razón (spec_writer, $0,33 de lista). Ahora: la lista de envío las deja sin marcar con etiqueta «manual», `handoff` escribe `entorno:` en el fichero y `next` salta las no-Windows (`manuales` en su salida y en `run.ps1`). Tests en `objetos.test.js` (20) y `shared.tests.ps1`.
- **En espera también para las «Sin enviar»:** marca en `tasks/waiting/` (stub); sale sin marcar en «Enviar a Desarrollo»; enviarla la reanuda; descartarla borra la marca. Botón «Poner en espera todas» también con el filtro «Sin enviar».
- Pendiente: el spec_writer y los prompts de bóveda no pueden hacer `git commit` en la bóveda (el agente informó de que no tenía permiso aunque `Bash(git commit:*)` está permitido); revisar cómo se concede (¿`git -C`?) y que la bóveda no quede con cambios sin confirmar.
- **En espera** (`POST /api/tareas/pausar` y `/reanudar`): la tarea sigue en `pending/` con `en_espera: true` y `en_espera_motivo:`; `next` la salta y `run.ps1` la nombra; etapa «En espera» (chevrón ámbar) con filtro, ficha (Poner en espera / Reanudar) y botones «Poner en espera todas» / «Reanudar todas». El aviso «la factory no está en marcha» no cuenta las que están en espera. Tests: `objetos.test.js` (17) y `shared.tests.ps1` (cola de `next`).
- **Devolver al backlog** (`POST /api/tareas/devolver`): saca de la cola una tarea del TEC aún no ejecutada y vuelve a «Sin enviar»; el fichero se archiva en `archivo/` con la fecha. Botón en la ficha y «Devolver todas al backlog (N)» con el filtro «En cola». Las que no vienen del TEC se rechazan (usar Descartar). Test añadido (16 en `objetos.test.js`).
- **Restaurar todas** (botón junto a los filtros de Tareas, con el número de descartadas y confirmación): llama a `/api/tareas/restaurar` con todos los ids; test añadido (15 en `objetos.test.js`).
- Pendiente: marcar tareas de infraestructura manual (p. ej. «crear el proyecto Supabase») como «manuales» en vez de descartarlas, y reordenar a mano el orden sugerido.

## Hecho: Aviso «la factory no está en marcha» (2026-10-30)
- **Qué pasaba:** «Enviar a Desarrollo» solo deja las tareas en `tasks/pending/`; el motor no arranca solo y el panel no lo decía (con 4 tareas en la cola parecía que «no arrancaba el desarrollo»).
- **Ahora:** en Desarrollo y en Tareas, si hay tareas en la cola y no hay estado de motor, sale un aviso con el botón «Preparar la consola para ejecutar» (abre la consola con «Ejecutar la factory» seleccionada; por defecto procesa 1 tarea, hasta 5). No la lanza: gasta cuota.
- **Pendiente:** decidir si debe haber una opción de arranque automático por proyecto (hoy no, por la cuota) y que `next` respete «Depende» al elegir la siguiente tarea (hoy solo ordena por nombre de fichero). Las tareas de infraestructura manual (p. ej. «crear el proyecto Supabase») no deberían ir a un agente: marcarlas como manuales.

## Hecho: Enviar a Desarrollo con prioridad, consola acoplada y tarjetas plegables (2026-10-30)
- **Enviar a Desarrollo** (`design.js`, `ordenPrioridad()` en `status-lib.js`): lista agrupada por fase con casillas «Seleccionar todas» (estado intermedio y contador), «solo con spec aprobada o sin spec» y una casilla por fase; orden de ejecución sugerido (fase, luego dependencias por topología, luego número; los ciclos se rompen por el número menor) con `#n` y «depende de…»; las tareas con spec sin aprobar vienen sin marcar; «Enviar» se desactiva sin selección. Título y detalle ya no salen pegados.
- **Consola acoplada** (`consola.js`, `#codock`): panel fijo abajo que ya no flota en cada vista; entrada «Consola» en la barra lateral; los botones «Ejecutar en la consola» la abren con el prompt preparado; el estado sobrevive a los repintados y al cambio de vista; `Esc` o ✕ la cierran.
- **Publicar en GitHub:** acción de la consola (`publish.ps1`, tests `publish.tests.ps1` con `gh` y remoto falsos + Node): PR en borrador apilados por tarea, `Closes #N`, simulación por defecto y confirmación para publicar. Salida como panel (`publicarHTML`).
- **Tarjetas plegables** (`plegables.js`): pulsar el título contrae la tarjeta a una línea; «Contraer todo / Expandir todo»; recordado por proyecto, vista y título; en rejillas de altura fija una tarjeta contraída no deja hueco.
- Tests: `objetos.test.js` (10, con el orden de prioridad y los ciclos). Verificado en el navegador con Hodie (50 tareas por enviar en 3 fases).
- Pendiente: probar «Enviar» de verdad con un subconjunto (no se envió nada en la verificación) y decidir si el orden sugerido se puede reordenar a mano (hoy solo se calcula).

## Hecho: Rediseño, etapa 2 · fichas de spec y tarea (2026-10-30)
- **`/api/ficha`** (`ficha()` en `status-lib.js`): una tarea devuelve sus ejecuciones (de `usage.jsonl`), sus commits (`git log --all --grep`, filtrados para que `T-001` no coja `T-0012`), su entrada de la bitácora, la nota de bloqueo y su fichero; una spec devuelve su resumen («Por qué»), sus FR con y sin tarea, las tareas y los REQ/TEC que la citan. Los identificadores se validan (`T-nnn` / `SPEC-nnn`) y las rutas son las reales de la bóveda (Obsidian).
- **Ficha lateral** (`ficha.js`): path de chevrones, avisos, datos y tarjetas plegables; enlaces entre registros, migas, `Esc`, foco devuelto al cerrar y enlace profundo `#proyecto/vista/ID`. Los botones «Revisar con IA» cierran la ficha y dejan la consola preparada.
- Estilos de path, tarjetas plegables (`.acc`) y ficha en `factory.css`.
- Tests: `objetos.test.js` (9: 6 de objetos y 3 de fichas, con un repo git temporal para los commits). Verificado en el navegador con Hodie: la ficha de T-901 muestra sus 4 ejecuciones (incluida la del cierre falso corregido), sus 2 commits y el path completo.
- La ficha tarda unos segundos la primera vez por el cálculo de la trazabilidad (Git lento en esta máquina); luego usa la caché de 2 s.
- **Siguiente (etapa 3):** Actividad y Consumo como vistas del menú lateral, el Resumen con tarjetas plegables por grupos (Proceso, Trabajo, Calidad, Coste y cuota, Conocimiento) y retirar las vistas actuales (Diseño, Desarrollo, Estado) cuando todo su contenido esté en objetos.

## Hecho: Rediseño, etapa 1 · estructura y tablas (2026-10-30)
- **Barra lateral ocultable** en el panel real (`index.html`, `app.js`, `factory.css`): selector de proyecto, grupo «Objetos» (Specs, Tareas) y «Vistas actuales» (Diseño, Desarrollo, Estado); `[` o el botón `«` la oculta; en móvil pasa a franja horizontal.
- **`/api/objetos`** (`objetos()` en `status-lib.js`): Specs y Tareas unidas desde la trazabilidad, la cola, el estado del motor y el consumo: etapa del proceso (En cola, Spec, Build, Review, Tests, Cierre, Hecha, Bloqueada, Sin enviar), pausada, vuelta, riesgo, coste, espera por spec sin aprobar y filtrado por proyecto en bóvedas compartidas.
- **Tablas** (`objetos.js`) con filtros y recuento, búsqueda, agrupar por fase y vía de chevrones por fila; la línea de montaje de engranajes pasa a vía con chevrones (`assembly.js`).
- Tests: `objetos.test.js` (6). Verificado en el navegador con Hodie (52 tareas, 6 specs).
- **Siguiente (etapa 2):** ficha lateral de spec y tarea (path, datos y listas relacionadas plegables), enlaces entre registros y migas. Después: Actividad y Consumo, Resumen con tarjetas plegables por grupos, y retirar las vistas actuales.

## Hecho: Bóveda compartida y prototipo del rediseño (2026-10-30)
- **Bóveda compartida** (un engine y su app, dos repos, una bóveda): `proyecto: <nombre>` en las tareas; `next` salta las de otro proyecto y no ejecuta las que no lo dicen (`ajenas` / `sinProyecto`); `factory.psd1` con `ProjectName` y `SharedVault`; `new-project.ps1 -SharedVault` (rechaza compartir sin marcarlo, marca el proyecto previo y le anota sus tareas pendientes); casilla en «Nuevo proyecto» con aviso en la comprobación; el panel filtra la cola por proyecto; `import-issues` y el puente escriben `proyecto:`. Tests: `shared.tests.ps1` (7) y un caso de extremo a extremo en `newproject.test.js`.
- **Prototipo navegable del rediseño** (opción A estilo Twenty con el path de B): `/prototipo` en el panel (`engine/dashboard/prototipo/index.html`, datos de ejemplo): barra lateral por objetos (Resumen, Specs, Tareas, Documentos, Actividad, Consumo, Wiki), tablas con filtros y «agrupar por fase», ficha lateral con path de estados y listas relacionadas (spec → tareas → commits y ejecuciones), migas navegables, barra de actividad en vivo y consola acoplada con prompts. Pendiente: decidir qué cambiar y pasarlo al panel real por etapas (estructura y tablas, fichas, actividad y consumo, retirar las pestañas viejas).

## Hecho: Correcciones tras la primera tarea real en Hodie (2026-10-30)
- **Fallo del motor, corregido:** el builder no recibía el texto de la tarea (solo la spec) y una rama sin cambios se daba por buena (T-901 se «cerró» sin hacer nada). Ahora builder y reviewer reciben la tarea junto a la spec, y la etapa `review` bloquea con motivo si no hay ningún cambio respecto a la rama base. Tests: `taskcontext.tests.ps1`. T-901 se rehízo y terminó bien (commit propio, 18 tests en verde).
- **«Abrir» en Obsidian** daba «Vault not found» con una bóveda adoptada: las rutas pasaban por la unión `<proyecto>/vault`. Ahora el servidor entrega las rutas reales de la bóveda (`/api/design` y `/api/estado`).
- **Consola:** nueva acción «Ejecutar un prompt de la bóveda» (`-Stage vaultprompt`, lista sacada del disco, indicación opcional) y botones «Ejecutar en la consola» donde el panel decía «ejecuta prompts/…». La consola ya está en las tres pestañas.
- Pendiente: usar `Models.vault_prompt` para elegir modelo de estos prompts; conectar `git` de solo lectura para que `status_update` verifique commits; rediseño homogéneo del panel (opciones tipo CRM y trazabilidad spec → tareas) pendiente de decisión.

## Hecho: Barra de actividad en vivo y consola de acciones (2026-10-30)
- **Actividad en vivo (S2):** `agent-runner.ps1` usa `--output-format stream-json --verbose` y lee la salida línea a línea; anota en `.factory/live.jsonl` cada herramienta (lee, edita, ejecuta…), el texto del agente y la cuota (`rate_limit_event`), y sigue entregando `result` y el consumo como antes. `factory.ps1` anota las etapas sin agente (tests, cierre) con `Write-Live`. `liveSummary()` + `GET /api/live`; barra en Desarrollo (`live.js`) con cronómetro, chips y últimas acciones; sondeo cada 2 s solo con la pestaña a la vista.
- **Consola (C2):** `console.js` con lista cerrada de acciones (`run`, `status`, `context`, `prompt`, `tests`, `import-issues`), argumentos validados, `spawn` sin shell, un trabajo a la vez, registro en `.factory/console.log`, `run` solo con confirmación; `POST /api/console/start|stop` (token, Host, Origin) y `GET /api/console/job` (sondeo incremental). Tarjeta plegable «Consola» (`consola.js`) que conserva su estado entre repintados.
- Tests: `live.test.js` (6), `console.test.js` (8) y un caso de `stream-json` en `usage.tests.ps1`.
- Pendiente: C1 (botón «Abrir Claude aquí» en una terminal real), C3 (chat de solo lectura con `claude -p`), línea de tiempo por tarea (S3), y mostrar la cuota en la cabecera aunque no haya tarea en curso.

## Hecho: Conectar proyectos existentes y «Nuevo proyecto» (2026-10-30)
- `new-project.ps1` con modo **adoptar**: `-Vault <carpeta>` (unión de directorio; solo crea lo que falte según `engine/vault-required.json`, nunca sobrescribe), `-LinkRepo` (enlaza el repo local en vez de clonar), `-BaseBranch`; valida nombre, comando de tests y rama; escapa el comando en `factory.psd1`; respeta `FACTORY_REGISTRY`.
- `engine/dashboard/newproject.js`: **comprobación en seco** (`checkNew`: git/claude, nombre, repo local o remoto y rama base, bóveda y estructura que falta, bóveda ya usada, comando de tests, línea base opcional) y `createProject` (lanza `new-project.ps1`). Endpoints `POST /api/projects/check` y `/api/projects/new` (token, Host y Origin como las demás escrituras; crear repite la comprobación y rechaza con 409 si hay errores). Botón **Nuevo proyecto** en la cabecera con el formulario en `nuevo.js` (Crear solo tras una comprobación sin errores).
- Botón **Wiki** (panel con índice, glosario, temas, contexto, lecciones y reuniones, solo lectura, `/api/wiki`) y botón **Obsidian** junto a Bitácora; `/api/status` incluye la ruta real de la bóveda.
- Tests: `engine/tests/newproject.test.js` (13, el último crea un proyecto de verdad con bóveda y repo existentes).
- Pendiente: probar con Hodie real (tarea de prueba), `doctor` sobre proyectos ya creados (hoy la comprobación solo se usa al crear), editar la configuración de un proyecto desde el panel, tope de cuota por tarea, y los modelos por rol + escalado con los datos de la fase G.

## Hecho: Fase G · Medición de consumo (2026-10-29)
- Cada llamada a `claude -p` usa `--output-format json` (`agent-runner.ps1`): el texto sigue yendo al contrato del agente y el consumo (tokens de entrada, salida y caché, coste de lista, duración, vueltas internas) se anota en `.factory/usage.jsonl` (una línea por llamada, con tarea, agente, modelo y si fue reintento). Si algo falla al medir, queda en `usage.err` y la tarea no se rompe.
- `usageSummary()` en `status-lib.js` y `consumo` en `/api/estado`; tarjeta «Consumo de los agentes» en la pestaña Estado (por agente+modelo y por tarea, reintentos, timeouts y llamadas sin medir). `regress.ps1` añade la sección «Consumo medido» al informe para comparar combinaciones de modelos.
- Tests: `engine/tests/usage.tests.ps1` (4 casos) y `engine/tests/usage.test.js` (4). El coste es precio de lista de la API: con suscripción solo sirve como medida relativa.
- Siguiente: acumular datos (regresión + tareas reales) y aplicar **rol + escalado** (decidido por el usuario): spec_writer y reviewer fuertes, builder en Sonnet, reintento en Haiku, subir de modelo por riesgo alto y vueltas agotadas.
- Pendiente nuevo (pedido por el usuario): **conectar proyectos existentes** (Hodie: repo y bóveda ya hechos): modo *adoptar* en `new-project.ps1` (bóveda existente, clon dedicado del repo, completar solo lo que falte), `doctor` por proyecto (comprobación en seco), línea base de tests, y «Nuevo proyecto» en el dashboard (opción C: formulario con comprobación en seco y botón Crear), además del tope de cuota por tarea.

## Hecho: Trazabilidad por fase (2026-10-29)
- `traceability()` en `status-lib.js` (determinista, de solo lectura): Fase → RF (REQ) → Spec (cabecera `Requisito` y `Fase`) → FR → Tarea (TEC, columna RF `SPEC-NNN/FR-xxx`, y tareas solo de la cola con `spec:`). Las specs autogeneradas por la factory se cuentan aparte.
- 11 tipos de hueco con nivel (error / aviso / nota): spec o FR inexistentes, RF sin spec, spec sin RF, spec aprobada sin tareas, tarea en fase distinta de su spec, tarea sin RF ni spec, FR sin tarea, spec sin fase…
- `/api/estado` incluye `traza`; en la pestaña Estado: chips «N RF · X/Y specs · X/Y tareas» en cada fase, árbol de trazabilidad y tarjeta de huecos.
- Tests: `engine/tests/traza.test.js` (9). Verificado en el navegador con un proyecto temporal. Fallo cazado en la verificación: el árbol leía `specs` como lista y el panel mostraba «Sin conexión» al fallar el pintado; ahora el error se dice como es.
- Pendiente: la carpeta temporal `%TEMP%\factory-visual4` quedó sin borrar (el sistema bloqueó la limpieza); se puede borrar a mano.

## Hecho: Rediseño moderado del dashboard (2026-10-29)
- **Paleta propia** (acento índigo; verde = hecho, ámbar = aviso/pausa, rojo = fallo) con tokens solo en dos bloques de `factory.css` (claro y oscuro) y selector de tema Auto / Claro / Oscuro (tema aplicado antes de pintar, sin parpadeo). Tipografía del sistema, números tabulares, tamaño mínimo 12 px.
- **Contraste WCAG AA comprobado por test** (`engine/tests/contrast.test.js`, 12 comprobaciones): detectó el ámbar y el gris del modo claro por debajo de 3:1 y se corrigieron.
- **Accesibilidad no solo por color:** insignias con glifo (✓ hecho, ⏸ pausada, ! fallos) y chips de estado con símbolo.
- **Estructura:** cabecera única con selector de proyecto, indicador «actualizado a las…» y botones Tema/Guía/Actualizar; sin fila de tarjetas de proyecto, sin KPIs ni pie (solapaba las tarjetas). Tarjetas con scroll vertical interno que ocupan el alto restante (también en Diseño).
- **Menos ruido:** actividad de los agentes agrupada por ejecución con una etiqueta por paso; «Ramas por revisar» (solo las sin fusionar); la bitácora, el STATUS y el registro pasan a un panel lateral con botón (como la guía; `GET /api/doc`, lista blanca).
- **Carga:** esqueletos con brillo, pintado progresivo y caché de 2 s del estado de proyecto en el servidor.
- Línea de montaje con etiquetas de 16/13 px reales y leyenda de ayuda.
- Verificado en el navegador (claro/oscuro, 1280×760, 1440×900 y móvil 375): sin desbordamiento horizontal; en Desarrollo y Estado sin scroll de página a 1280×760; en Diseño ~50 px a ese tamaño (cabe a partir de ~810 px de alto).
- **Pendiente (acordado):** modo Presentación para el cliente (solo Estado, sin jerga ni botones de carga).

## Hecho: Pestaña Estado y auditoría dual (2026-10-29)
- Nueva pestaña **Estado** y **franja fija** sobre las pestañas (fase activa, % declarado y real, horas, semáforo).
- `engine/dashboard/status-lib.js`: `parseStatus` (lee el STATUS en sus dos variantes de tabla, por cabeceras), `technicalAudit` (TEC + cola + commits de `target/` con `T-xxx`, ramas sin fusionar, incoherencias; sin TEC usa la cola), `compare` (desvío ≥10 aviso, ≥25 rojo, STATUS desactualizado, deadline vencido, plantilla sin rellenar), `listPartes` y `parteMarkdown`.
- Línea de fases con engranajes (reutiliza la línea de montaje), tarjetas por fase con barra declarada vs real y horas separadas (TEC / declaradas / anotadas), tarjeta de auditoría dual, bloqueos, pendientes, riesgos.
- **Parte de avance** (`POST /api/estado/parte`, solo-añadir, mismas protecciones que Diseño): crea `partes/AAAA-MM-DD-parte[-N].md` con notas de negocio, horas, foto técnica y cambios propuestos. El panel **no edita el STATUS**; `status_update.md` (plantilla y `demo`) usa los partes sin aplicar, verifica los commits y marca `**Aplicado**: fecha`.
- Tests: `engine/tests/estado.test.js` (9) y `server.test.js` (13). Verificado en el navegador con un proyecto temporal (franja, línea de fases, desvío +20, registrar un parte y ver el fichero).
- Bug cazado por los tests: el texto de ayuda del parte contenía el marcador «Aplicado» y todos parecían aplicados.
- **Ideas pendientes (acordadas en conversación):**
  - **Modelos por agente**: hoy los tres usan Sonnet; propuesta por rol (spec_writer y reviewer en Opus, builder en Sonnet, reintento en Haiku), escalado por riesgo y por vueltas, y medirlo con la fase G + la regresión.
  - **Modelo de cola**: campos opcionales `prioridad: urgente`, `fase: F1` y `tipo: hotfix`; elegibilidad = spec aprobada y dependencias (`Depende` del TEC) hechas; orden = urgente, luego fase activa, luego número.
  - Pasos 6–7 de la bóveda (entregables y lecciones) como pestaña Cierre.

## Hecho: Panel Diseño / Desarrollo (2026-10-29)
- Dashboard dividido en `index.html`, `factory.css`, `app.js`, `stages.js`, `assembly.js`, `design.js`, `guide.js`, `md.js`, `ui.js` y `server.js` (exportable, con `FACTORY_PORT` y `FACTORY_REGISTRY` para pruebas).
- Dos pestañas por proyecto: **Diseño** (6 etapas leídas de la bóveda) y **Desarrollo** (5 etapas del motor). Línea de montaje SVG con engranajes: verde con ✓ = hecho, azul girando = en curso, naranja = pausada, rojo = fallos. Tooltips por etapa (ratón, teclado y toque). Respeta `prefers-reduced-motion`; claro/oscuro y móvil comprobados.
- Cargador de Diseño **solo-añadir**: subir material, nueva propuesta/REQ/spec/tarea desde las plantillas de la bóveda y «Enviar a Desarrollo» desde el TEC-01. Escrituras solo desde 127.0.0.1, con token por arranque, comprobación de Host/Origin, rutas dentro del proyecto, sin sobrescribir.
- Botón **Guía**: panel lateral con `GUIA_DE_USO.md` y `GUIA_CONFIGURACION.md` (mini-renderer de markdown sin dependencias, HTML escapado).
- **Puente Diseño→Desarrollo** en el motor: `spec: SPEC-NNN` en la tarea; si está Aprobada/Implementada se salta el spec_writer, si no la tarea espera y se toma la siguiente.
- Tests: `engine/tests/server.test.js` (13, Node) y `engine/tests/bridge.tests.ps1`.
- Arreglado en la verificación visual: con Intro el diálogo se cerraba (el primer botón era «Cancelar»).
- **No incluido (siguientes pasos):** generar documentos de diseño con IA desde el panel (agentes de diseño con contrato, tests y regresión), pestaña Cierre/entregables/lecciones, marcar la spec como `Implementada` al cerrar la tarea, aprobar specs desde el panel.
- **Verificado con agentes reales** el puente de extremo a extremo: `T-005` (con `spec: SPEC-005` aprobada en Diseño) se saltó el spec_writer, no se creó ninguna spec nueva, builder y reviewer trabajaron contra la spec aprobada y cerró con merge en 118 s (la bitácora solo anota builder y reviewer).
- **Idea pendiente (vía rápida / hotfix):** campo `prioridad: urgente` (hoy la cola va por orden alfabético del nombre, sin prioridades) y marca `tipo: hotfix` que deje constancia y recuerde regularizar después (spec/DEC/REQ).

## Hecho: Fase E · Guía de uso (2026-10-29)
- `README.md` reescrito (estaba desactualizado y con rutas corruptas): empezar en 5 minutos, mapa de documentos y reglas de la casa.
- `GUIA_DE_USO.md`: rutina diaria, cómo escribir una buena tarea, qué hacer según cómo termine (merge, riesgo alto, pausada, bloqueada), qué vigila la factory, costes y límites, preguntas rápidas y chuleta de comandos.
- `template/vault/03_Arquitectura_y_Codigo/tasks/LEEME.md`: cómo crear tareas dentro de la cola (también copiado a `demo`).
- Dashboard: ahora muestra el estado **pausada/interrumpida** con su motivo, la etapa pausada en naranja y las tareas **bloqueadas** (cierra un hueco de la fase B que había quedado sin hacer).
- Verificado en el navegador con un estado simulado (retirado después).
- `GUIA_DE_USO.md` es técnica-operativa; no hay manual de cliente final (la plantilla `GUIA_DE_USO_CLIENTE.md` de la bóveda sigue siendo la de entregables de cada proyecto).

## Hecho: Fase D · Prompts versionados y regresión (2026-10-29)
- Prompts base de los agentes en `engine/prompts/` con `<!-- prompt-version: X.Y.Z -->` y `CHANGELOG.md`; igual para todos los proyectos. Cada proyecto solo puede **añadir** ajustes con `vault/prompts/<agente>.override.md` (nunca quitar reglas). Plantilla de bóveda sin copias de prompts de agentes; en `demo` se archivaron en `vault/archivo/prompts-agentes-v0/`.
- Cada llamada registra versión, hash del prompt y modelo: en el log, en `state.json` y en la bitácora («Agentes: …»). `factory.ps1 -Stage prompt -Agent <a>` muestra el prompt resuelto.
- Harness de regresión `engine/regression/regress.ps1` (agentes reales, proyecto temporal, 3 tareas de referencia R-001…R-003, informe en `reports/`). **Gasta cuota (~12 min)**: ejecutar al cambiar prompts, modelo o motor. Última ejecución: OK (701 s, 3/3, prompts v1.0.0).
- `engine/tests/core.tests.ps1` (cola, prompts, versión/modelo, gate, timeout del gate, cierre) y `pr.tests.ps1` ya existentes: 5 suites en verde (core 109 s).
- Fallo real hallado y corregido gracias a la regresión: con la salida redirigida (`2>&1`) el stderr informativo de git abortaba la tarea; ahora `Invoke-Git` lo aísla (con test).
- Observado: lanzar un proceso tarda segundos en esta máquina (EDR/antivirus); los tests usan márgenes amplios.

## Hecho: Fase C · PR automático (2026-10-29)
- En riesgo alto, si el proyecto pone `AutoPR = $true` en `factory.psd1`: empuja `factory/<id>` al remoto (`PrRemote`, por defecto `origin`; nunca force) y abre un PR **en borrador** con `gh pr create` (`PrDraft`). Nunca fusiona ni cierra issues.
- Por defecto `AutoPR = $false`: igual que antes (rama conservada, `pr-pendiente`).
- Si no hay remoto o `gh` falla, la tarea no falla: queda `pr-pendiente` con el motivo en la bitácora; la rama se conserva.
- El cuerpo del PR es mínimo (id, motivo del riesgo, vueltas, aviso de revisión humana); no incluye el contenido de la bóveda.
- `engine/tests/pr.tests.ps1` (5 casos, remoto git local y gh falso): en verde.
- **Sin probar contra GitHub real**: falta crear el remoto (sesión «Conexión con GitHub»), activar `AutoPR` y lanzar una tarea de riesgo alto.

## Hecho: Fase B · Recuperación de fallos (2026-10-29)
- (El estado pausada/interrumpida en el dashboard se completó en la fase E.)
- Máquina de estados: cada etapa guarda `nextStage` y `status` en `state.json`; `run.ps1` reanuda solo donde se quedó (código de salida 2 si queda pausada).
- Tiempo máximo por agente (`AgentTimeoutSec`) y por los tests (`GateTimeoutSec`); al pasarse se mata todo el árbol de procesos (`Stop-Tree`) y la tarea queda `interrumpida`.
- Cuota agotada o sesión caducada: se detectan por patrón (`QuotaPatterns`, `AuthPatterns`) y la tarea queda `pausada` sin gastar vueltas; el reintento de formato no se usa en estos casos.
- Tarea bloqueada: sale de la cola a `tasks/blocked/` con nota en `revisar/` (antes se reintentaba en bucle). El builder que no termina también reintenta y agota vueltas.
- Worktree idempotente al reanudar.
- Etapas en proceso (sin lanzar un `powershell` por etapa) y `engine/tests/resilience.tests.ps1`. Tres suites en verde: resilience 97 s, guard 55 s, contract 80 s.
- Verificado con agente real: `T-004` (spec, build, review, tests y merge en 244 s con el bucle nuevo).
- Pendiente de verificar con un caso real: la pausa por cuota/sesión (solo probada con simulaciones; los patrones de mensaje de claude son una suposición).
- Observado: ~100 `git.exe` colgados de otras herramientas (VS Code/gh/app de Claude) ralentizan la máquina; no son de la factory.

## Hecho: Fase A · Consistencia de agentes (2026-10-29)
- Modelo fijado por agente en `factory.psd1` (`Models`, hoy `claude-sonnet-5-5`); cada log registra el modelo.
- Aislamiento: `--setting-sources project`, `--no-session-persistence`, `--strict-mcp-config` (no entran ajustes de usuario; verificado con OAuth).
- `CONVENCIONES.md` por proyecto y paquete de contexto determinista (`factory.ps1 -Stage context` lo muestra): convenciones, principios, glosario y DEC, con tope `MaxContextChars` y exclusiones.
- Contrato de salida: un reintento pidiendo solo el formato, con valor seguro por defecto (spec bloqueada, builder bloqueado, reviewer FALLOS/alto); la spec debe existir en disco.
- `engine/tests/`: `guard.tests.ps1` y `contract.tests.ps1` (29 comprobaciones en verde) con `helpers.ps1` compartido.
- Verificado con un agente real: `T-003` (7 tests en verde, merge), sin necesitar reintentos.

## Hecho: «Entrada y seguridad» (2026-10-29)
- `engine/scripts/import-issues.ps1`: issues abiertas con etiqueta `factory` → tareas (`riesgo:alto` → riesgo alto); solo lee de GitHub. Dry-run probado (`-WhatIf`); falta probarlo con issues reales.
- Agentes sin acceso a la bóveda (spec y principios van en el prompt); Bash limitado al comando de tests; denegaciones explícitas (push, merge, curl, etc.); avisos anti-inyección en los prompts.
- Guardia determinista en `review`: secreto en el diff → bloquea; `ProtectedPaths` → riesgo alto (PR humano).
- `engine/tests/guard.tests.ps1` (11 comprobaciones en verde) usa `FACTORY_AGENT_STUB` para no llamar a claude.
- Arreglado: ruta del worktree en `build` (`$Root` inexistente).
- Verificado con un agente real (T-002 en demo): builder y reviewer trabajan con los permisos acotados; tests en verde y merge.
- Corregida la codificación: lectura de ficheros como UTF-8 y entrada a claude en UTF-8 (antes `¡` llegaba como `??` al builder). Comprobado con puntos de código Unicode.

## Resto de huecos del MVP (histórico: 3–6 y 8 resueltos por las fases B, C, D, E y G; 7 sigue abierto solo para API directa, ver F2)
3. **PR automático en riesgo alto**: hoy solo deja la rama `factory/<id>`. Hace falta remoto de GitHub y `gh pr create` (el remoto se gestiona en la sesión «Conexión con GitHub»).
4. **Recuperación de fallos**: comando `resume` y tiempo máximo por agente; hoy `state.json` queda a medias si un agente se cuelga o se agota la cuota.
5. **Coste y cuota**: medir el gasto de suscripción por tarea y mostrarlo en el dashboard.
6. **Pruebas del motor**: ampliar `engine/tests/` (ya cubre la guardia) a las demás etapas (gate, finish, block, next).

7. **Configuración de LLM por API** (añadido 2026-10-29): hoy los agentes solo usan `claude -p` con OAuth. Añadir proveedor configurable por proyecto y por agente en `factory.psd1`: **DeepSeek, Gemini, ChatGPT (OpenAI) y Claude (API)**. Pendiente decidir: capa de abstracción en `Invoke-Agent`; claves fuera del repo (variables de entorno o gestor de credenciales, nunca en `factory.psd1`); cómo dar herramientas (leer/escribir/tests) a modelos sin agente de código propio; coste y cuota por proveedor (enlaza con el punto 5).
8. **Guía de uso de la Software Factory** (añadido 2026-10-29): revisar y redactar cómo se usa de principio a fin (instalar, `claude login`, `new-project.ps1`, escribir tareas o importar issues, `run.ps1`, dashboard, qué hacer con tareas bloqueadas o en PR). Ubicación sugerida: `README.md` + una guía en `template/vault/04_Entregables_y_Cliente/`.

## Contexto y memoria de la factory (añadido 2026-10-29)
**Hoy:** cada agente es una llamada nueva a `claude -p`, sin memoria de conversación. Contexto = su prompt (`vault/prompts/`) + lo que inyecta el motor (builder y reviewer: spec y `PRINCIPIOS.md`; spec_writer: la bóveda entera vía `CLAUDE.md` → `AGENTS.md`). La memoria entre tareas solo existe en ficheros (spec, DEC, bitácora, wiki).

**Riesgos de deriva:** modelo sin fijar; ajustes de usuario (CLAUDE.md global, hooks, MCP) que pueden colarse; el builder no ve DEC, glosario ni convenciones; prompts copiados por proyecto (las mejoras de la plantilla no se propagan); sin reintento si falta el marcador `RESULTADO:`/`VEREDICTO:`; sin registro de versión de prompt ni modelo; sin pruebas de regresión.

**Mejoras (cubiertas por las fases A, D y F):**
1. `--model` por agente en `factory.psd1`; `--setting-sources project`; `--no-session-persistence`; `--strict-mcp-config`. No usar `--bare` sin verificar: parece no leer OAuth.
2. `CONVENCIONES.md` por proyecto (stack, estructura, estilo, cómo se testea) y paquete de contexto armado por el motor (reglas + principios + DEC relevantes + glosario, con límite de tamaño); el agente no decide qué leer.
3. Prompts base versionados en el motor, con ajustes por proyecto; registrar versión y modelo en cada log y en la bitácora.
4. Contrato de salida validado: un reintento pidiendo solo el formato; si falla, bloquear con motivo.
5. Memoria con control: lecciones propuestas en `wiki/lecciones/`, promovidas por la persona. Sin memoria libre ni conversaciones largas para los agentes.
6. Regresión: reejecutar `T-001` y `T-002` al cambiar prompts o modelo.

## Fases siguientes (previstas en el traspaso; histórico, hoy backlog F9)
- Revisores de seguridad y UX en paralelo al de código.
- Filtro de riesgo más fino que «core, BBDD o infra».
- n8n: pospuesto; `npm install n8n` falla con npm 12 (`EALLOWREMOTE`, dependencia `xlsx` desde cdn.sheetjs.com). Opciones: `--allow-remote` o Docker. `engine/workflows/factory.json` ya está listo.
- Varias tareas en paralelo.

## Detalles menores
- El motor no marca `[x]` en el backlog de `BITACORA.md` al cerrar una tarea (solo añade la entrada del registro); `T-001` sigue como `[ ]` en `demo`.
- La bóveda de `demo` tiene su propio repo git en `factory-projects\demo\vault` (creado al sacarla del repo principal).
- `engine/projects.json` se escribe con BOM al registrar proyectos con `new-project.ps1`; el dashboard lo tolera, Python necesita `utf-8-sig`.

## Decisión de arquitectura (resuelta 2026-10-31)
- **¿Mono proyecto o multiproyecto? ¿Y cómo se haría? ¿Interesa o no?**
  - Estado actual: ya es **multiproyecto** (un motor compartido en `engine/`; cada proyecto en `factory-projects\<nombre>\` con su bóveda, repo objetivo, worktrees, estado/logs y `factory.psd1`; registro en `engine/projects.json`; el dashboard los lista todos). Se crea con `new-project.ps1`.
  - A favor: una sola mejora del motor beneficia a todos; las bóvedas siguen separadas (NDA); un único dashboard.
  - Decisión: se conserva multiproyecto, con cola global de una tarea a la vez y versión explícita del motor; no se habilita ejecución paralela.
  - La cola/versionado se implementan en el punto (k). El versionado no sustituye la firma autenticada ni demuestra que una actualización sea confiable.

## Pendiente de portar al motor nuevo (Python P2-P6): cambios del motor actual (rama feat/web-tutorial-ux)
Solo documentado aquí; no se toca factory-piloto. Al portar, reproducir el comportamiento y los tests:
- Quitar proyecto de la factoría: `POST /api/projects/quitar` (solo del registro, copia previa, confirmación, 409 si el motor trabaja en él); diálogo con nombre escrito. Test `quitar-proyecto.test.js`.
- Motor: confirmación en línea (sin `confirm()`), aviso de cambios sin guardar y diff por líneas; réplica cacheada por mtime/tamaño; el estado de `/api/status` sin cambios no repinta; el refresco de 5 s se detiene con la pestaña oculta. R2: un único bucle (`engine/dashboard/poll.js`) ejecuta el refresco de 5 s, la vigilancia de 8 s y la barra en vivo de 2 s; sin solapes, en pausa con la pestaña oculta (`poll.test.js`, 5 tests). Verificado visualmente en el navegador (Motor, «sin guardar», diálogo de quitar, tarjeta «Ahora», tutorial flotante).
- API de ficha: `POST /api/specs/estado` (Borrador/Aprobada, con confirmación y backup) y `POST /api/tareas/campo` (prioridad urgente, tipo hotfix); campo `dependencias` en las tareas.
- Backlog como subpestaña de Diseño (tareas del TEC por fase) y botón «Enviar a Desarrollo».
- Reanudar tarea pausada: el estado queda `en curso` con `resumed:true` (no se borra); nueva etapa de demo `todo` (simular hasta el cierre).
- Avisos en el menú lateral (⚠ + número) para Desarrollo, Estado y Diseño; tarjeta «Ahora» en Desarrollo.
- Configuración del motor (`/api/motor/*`): editar prompts de agentes, skills y plantilla de bóveda; replicar la plantilla a proyectos con manifiesto de hashes (`.factory/template-manifest.json`): nuevo/igual/actualizable/personalizado, backup y confirmación. Skills y prompts son globales (override por proyecto).
- Tutorial: panel flotante (arrastrable), consola flotante con toggle, cierre del wiki al resolver dudas.
