# Guía de uso de la Software Factory

> Para el día a día: cómo darle trabajo a la factory, cómo seguirla y qué hacer cuando algo no sale solo. La instalación y la conexión de proyectos están en [GUIA_CONFIGURACION.md](GUIA_CONFIGURACION.md).

**Rendimiento local (2026-11-03):** Tareas/Specs no esperan la auditoría Git,
las cargas de objetos y estado se inician en paralelo y el monitor usa
`/api/watch` en lugar de recalcular el proyecto periódicamente. La auditoría
de Estado ejecuta sus lecturas Git en paralelo dentro del worker y conserva
la caché de 30 s. Un cambio de archivos sin `git add` puede tardar hasta ese
límite en reflejarse. Las mediciones en `demo` no certifican los demás proyectos.

**Migracion aprobada (P1-P5 integrados en `integracion/python-engine`):** se prepara un nucleo Python con
FastAPI/PydanticAI, conservando el motor PowerShell y el dashboard actuales
hasta superar la paridad. `engine\python` contiene contratos y prototipos
offline, no un motor alternativo: no cambies `factory.psd1` ni intentes
`Engine=py` todavia. Pruebas, riesgos y empaquetado Windows en
[P0: contratos y viabilidad](https://github.com/littleGreen73/software-factory/blob/integracion/python-engine/engine/python/README.md); fases P1-P6 en
[PENDIENTES.md](PENDIENTES.md). No se han usado proveedores reales en P0/P1.
P6 registra equivalencias parciales/completas para 49 de 49 suites legacy
(28 verificadas; 520 de 606 comprobaciones enlazadas; 87 diferencias
explicitas y ninguna suite sin registro); esto no acredita paridad global ni habilita `Engine=py`.
La aplicacion de propuestas del chat queda ligada al hash del historial
completo revisado y se rechaza si cambia antes de confirmar, incluso si al
cambiar mensajes el mismo ordinal apunta a otra propuesta.
P0 cerrado por decision del usuario con Windows limpio/wheelhouse/paridad
nativa en limpio diferidos al corte. P1 tiene modelos y seleccion offline;
no cambia los comandos de uso ni habilita `Engine=py`. Solo la integracion
Python recibe estos cambios, nunca `main` sin orden explicita.
El nucleo offline conserva `.factory/state.json` y `.factory/budget.json`.
Una tarea activa debe reanudarse, no sustituirse con `next`; la pausa conserva
etapa/ronda y el presupuesto. Los locks comparten exclusividad con PowerShell.
Esto es una biblioteca de pruebas, no un comando nuevo de produccion.
P1 verificado localmente: 88 casos nativos (incluidos presupuesto compartido
con PS y recuperacion al morir un proceso). Lote conjunto P0+P1: 135 aprobados;
las 48 suites legacy, su replay y el symlink local sin privilegios se omiten
explicitamente en ese comando. El presupuesto desconocido no se cuenta como
cero, y reanudar no devuelve cuota. API/CLI/proveedores vendran en P2-P5.
La orden actual autoriza implementar automaticamente P2-P6 e integrar sus
PR solo en `integracion/python-engine` con CI verde. P1 ya esta integrado;
el motor PS sigue productivo. No hay consentimiento para proveedores reales
ni para un corte a main. Pendientes humanos: `PENDIENTES.md`, Requiere usuario.
P2 implementa una biblioteca de proveedores PydanticAI (OpenAI, Anthropic,
Google, DeepSeek y Ollama local) y CLI, todavia sin conectar al dashboard.
Se activa solo explicitamente, con modelos declarados y registro DPAPI;
no interpreta la presencia de credenciales como permiso de gasto.
Cada llamada de herramientas, retry y fallback cuenta en el presupuesto;
timeout/auth/cuota son pausas, no respuestas validas. Los roles de revision
y chat son de lectura. CLI Windows requiere binario nativo (no shims shell).
El timeout API limita toda la conversacion, incluidos rounds de herramientas;
un fallo de canal anterior al deadline no se disfraza de timeout.
Validacion offline conjunta P0-P2: 217 aprobados / 50 omisiones explicitas;
no habilita `Engine=py` ni acredita Windows limpio/piloto consentido.
P2 ya integrado con CI verde solo en la rama Python. P3 incorpora worktrees
recuperables y restauracion del repositorio ante cambios del reviewer.
Su pipeline nativo ya tiene E2E offline y recuperacion de cierre comprobados;
P3 integrado por PR #25 con CI verde; paridad global pendiente.
Los comandos productivos no cambian.
BootstrapCommand opcional y vacio por defecto prepara dependencias antes de
TestCmd: si falla o vence el timeout, no se ejecutan ni certifican tests.
Si un directorio de trabajo es huerfano o pertenece a otra rama, se conserva
y se exige recuperacion explicita en vez de borrarlo o adoptarlo.
P4 tiene una API experimental con arranque explicito
`python -m factory_api --experimental --registry <registro-de-pruebas.json>`.
Su consola nativa experimental ofrece Estado, Contexto y
Prompt de agente (lectura, sin llamada de IA), Tests y ejecucion revisada del
pipeline; la pestana Chat usa el runtime propio descrito abajo. Permite un trabajo a la vez, sondeo
incremental y Parar; al cerrar el servidor se termina su worker propio.
Retiene 20 trabajos en memoria, 2000 lineas de 500 unidades UTF-16 y limita
salida a 4 MB y duracion a 60 s. Reiniciar pierde los trabajos consultables,
no su registro de inicio/final en `.factory/console.log`, sin argumentos.
Contexto rechaza enlaces internos y notas mayores de 1.6 MB en vez de
ignorarlas o leerlas sin limite. Esta misma proteccion se aplica al contexto P3.
La accion experimental «Tests del proyecto» ejecuta exclusivamente `TestCmd`
de `factory.psd1` en `target`, tras mostrar comando/rutas/efectos y confirmar.
No acepta comandos enviados por el navegador. Usa tus permisos: los tests
pueden modificar archivos o usar red, no son un sandbox. Respeta
`GateTimeoutSec`, conserva el codigo de fallo y Parar termina su arbol propio.
Se serializa con el motor, sin consumir IA ni cambiar state.json, aprobar una
revision o certificar una puerta del pipeline. No correr tests reales durante
la migracion sin revisar antes su comando; las comprobaciones usan fixtures.
El nucleo Python incorpora parada cooperativa entre etapas y durante llamadas
API/CLI y comandos de tests: detiene la llamada propia y deja salir a las
guardas de integridad antes de guardar una pausa por `cancelado`. No reinicia
cuota ni certifica respuestas incompletas. La parada tambien interrumpe la
espera del cerrojo global o de proyecto, sin apropiarse del proceso ajeno.
La consola experimental incorpora «Ejecutar la factory» con revision y
confirmacion por ejecucion: muestra proveedores/modelos por rol y fallback,
comando de tests, limites y efectos. Procesa entre una y cinco tareas y
reanuda la tarea pausada sin reiniciar contadores. El motor puede crear
worktrees, commits y merges locales de riesgo bajo tras revision y tests;
no publica PR ni hace push, aunque la configuracion conserve AutoPR.
«Parar», timeout, exceso de salida y cierre del servidor solicitan parada
cooperativa; esperan que terminen las guardas antes de liberar el trabajo.
La parada no es inmediata durante operaciones Git/restauracion. El cierre
puede esperar; no fuerza la muerte del worker ni declara terminada una
tarea bloqueada. Esto no resuelve un cierre forzado del sistema ni sustituye
un sandbox: los agentes CLI y TestCmd conservan tus permisos.
Cada etapa deja una marca `.factory/pipeline-step.pending.json` hasta cerrar
normalmente. Si permanece por fallo inesperado o cierre forzado, el modo
Python bloquea nuevas ejecuciones: conserva la marca y las copias temporales,
revisa/restaura la integridad y no cambies al motor PS como atajo. Una
restauracion fallida conserva su ruta de copia en esa marca y en la salida.
No se elimina automaticamente ni se declara recuperada la tarea.
«Diagnostico local» ya tiene API Python nativa: descubre herramientas en
PATH sin ejecutar proveedores ni PowerShell y muestra Python como runtime
real. No comprueba inicio de sesion ni cuota ni exporta rutas, credenciales
o contenido de prompts; solo sus versiones y hashes. Un prompt ilegible o
excesivo produce un error visible. La confirmacion de `run` muestra tambien
el TestCmd exacto, como la accion de tests.
La salida nativa de `run` usa las mismas fichas de tarea/etapa que el motor
anterior: muestra revision, tests, cierre, pausa y reanudacion. Un trabajo
parado o fallido sin cierre no deja una ficha diciendo «en marcha» ni lo
convierte en una tarea terminada.
«Nuevo proyecto» incorpora comprobacion y alta Python nativas: repo nuevo,
clon dedicado o enlace local, boveda nueva o adopcion y propiedad compartida.
No llama a proveedores ni a PowerShell/Node. La comprobacion no escribe
en proyectos/bovedas; «Probar los tests» es la excepcion expresa: ejecuta
el comando indicado con tus permisos y puede modificar el repo o usar red.
Crear revalida las opciones sin ejecutar esos tests y registra el proyecto
solo despues de preparar sus archivos. Conserva las notas existentes,
AutoPR, PrRemote y origin del repo original. No usar ambos servidores como
escritores simultaneos.
Para probar altas aisladas, usa `--registry <registro-de-pruebas.json>
--projects-root <carpeta-de-pruebas>` al arrancar la API experimental; omitir
la segunda opcion usa `factory-projects` junto al checkout.
El alta deja `.factory/project-create.json` en el motor y una marca global
compatible con la guarda PS mientras esta incompleta. Si falla durante la
aplicacion, repetir exactamente la solicitud reanuda los cambios pendientes;
un conflicto externo se conserva y bloquea, nunca se sobrescribe. Si falla
durante la preparacion del repo/carpeta, conserva carpeta, journal y marca:
requiere recuperacion manual antes de ejecutar el motor; no borres las
uniones de directorio recursivamente ni cambies a PS para saltarte la marca.
No hay limpieza destructiva ni garantia de atomicidad de todos los archivos.
La consola Python ya incorpora «Preguntar a la IA» y «Generar un documento».
Ambas acciones revisan proveedor/modelo/fallback, argumentos y efectos, y
requieren confirmar antes de llamar. Solo leen la boveda mediante las mismas
herramientas y contabilidad del asistente; no guardan conversaciones ni
documentos. «Generar» ofrece los cuatro tipos de borrador del panel anterior
y devuelve Markdown en la salida acotada de la consola: guardarlo en el editor
es una accion distinta. La pregunta admite 600 unidades UTF-16 y la indicacion
del borrador 300. Configuracion/proveedores/prompt cambiados invalidan la
revision; el worker vuelve a comprobarla tras esperar al motor.
Si falta autenticacion, termina con error antes de reservar presupuesto o
usar red. Esto no elimina el coste de una llamada ya iniciada ni acredita
exactitud del borrador; las comprobaciones de migracion usan agentes falsos.
La configuracion experimental de proveedores ya tiene lectura enmascarada y
guardar/borrar/proteger nativos, sin subprocess PowerShell para DPAPI.
Guardar cifra los valores nuevos y los heredados en texto; un valor vacio al
editar conserva el anterior. Un fallo de cifrado no guarda cambios, y una
edicion externa detectada durante el cifrado devuelve 409 sin sobrescribirla.
No se devuelven claves al navegador ni se crean backups en texto de ellas.
Python admite tambien Ollama local y solo variables de credenciales/endpoints
compatibles con su runtime (no PATH ni opciones del interprete); endpoints
HTTPS salvo loopback y sin usuario, query ni fragmento. Guardar no activa
proveedores ni autoriza gasto. No editar proveedores simultaneamente desde
los servidores Node y Python: solo los escritores Python comparten este lock.
La asignacion por rol y el guardado de limites ya tienen endpoints nativos.
Solo cambian `Providers`, `ProviderFallback` o los limites solicitados: conservan
comentarios, BOM/CRLF, otros ajustes y copia previa de `factory.psd1`.
Un motor ocupado o una recuperacion pendiente bloquea el cambio; una edicion
externa detectada devuelve 409. Asignar no prueba conexiones, ejecuta agentes
ni modifica `AutoPR`/`PrRemote`. Los limites guardados se aplican al presupuesto
Python antes de la siguiente llamada; no devuelven cuota ya consumida.
El historial del chat ya se puede consultar desde Python: conversaciones
paginadas y mensajes anteriores con sus indices originales, diffs de hasta
cinco propuestas y marcas de cambios aplicados. Consultar no llama a la IA
ni modifica documentos. Un registro final incompleto se conserva y se muestra
como aviso; un registro completo corrupto da error, sin ocultarlo.
Cada pagina admite hasta 100 mensajes y un contenido conjunto de 4 millones
de unidades UTF-16; si es demasiado grande, solicita una pagina menor.
Aplicar una propuesta desde Python ya funciona tras confirmar en el panel:
el contenido sale del historial guardado, nunca de lo enviado por el navegador.
Comprueba la version del diff, conserva copia del documento existente y registra
el cambio una sola vez. No permite borrar ni escribir fuera de la boveda.
Si se interrumpe, el boton «Recuperar aplicacion» conserva la referencia original,
incluso tras recargar; revisa y confirma de nuevo. Solo completa esa operacion:
si el documento o el historial cambiaron, conserva el conflicto y el journal
`.factory/chat-apply.json`. No borres ese journal para forzar otra aplicacion.
Consultar paginas sigue siendo incremental; confirmar una propuesta calcula
el hash del historial fuente completo, en bloques de memoria acotada, para poder
detectar cambios externos durante una recuperacion.
El envio de chat ya tiene runtime Python nativo: revisa proyecto, mensaje,
proveedor/modelo, respaldo y limites antes de confirmar. La revision queda
ligada al mensaje y a los archivos de configuracion/proveedores/prompt:
si cambian, hay que revisar de nuevo. No llama a IA al mostrar esa revision.
En Configuracion, el servidor Python muestra «Chat / asistente»: puedes asignar
un proveedor propio con modelo explicito. No hereda a escondidas el modelo
del builder; si falta el del asistente, informa antes de arrancar.
El asistente solo tiene herramientas de lectura de la boveda, con el contexto
del proyecto y los ultimos doce mensajes (3000 unidades UTF-16 por mensaje).
Guarda usuario/respuesta/error en JSONL; las propuestas siguen necesitando
su confirmacion independiente. Chat y respaldos consumen el limite global del
proyecto, no reinician contadores y no consumen el limite de tareas del pipeline.
Parar/cerrar termina solo el worker propio: puede quedar una reserva con coste
desconocido y un mensaje sin respuesta. No se simula exito ni se devuelve cuota.
El timeout de chat sigue AgentTimeoutSec y sus respaldos, mas 15 s, con tope
total de una hora; los trabajos informativos conservan su limite de 60 s.
No usar Node y Python como escritores simultaneos de los mismos historiales.
Esta conexion experimental se valida con modelos simulados y sin credenciales;
no autoriza llamadas reales durante la migracion ni habilita aun la ejecucion
completa del pipeline desde el dashboard.
Solo escucha en 127.0.0.1:5680; todas las llamadas API, incluidas lecturas,
requieren token y Host/Origin validos. La UI envia ese token solo a rutas
locales /api/ y rechaza redirecciones. No sustituir aun el servidor Node:
estan probados seguridad/configuracion y los endpoints de lectura, guardado,
creacion/duplicado e indice de Documentos. Conserva BOM/CRLF y versiones del
editor; guarda copia previa y rechaza cambios externos con 409. El indice
SQLite sigue siendo derivado: una base corrupta se conserva para diagnostico,
no se reinicia silenciosamente.
Renombrar/mover conserva alias y anclas de wikilinks, guarda copias y registra
un journal antes de modificar documentos. Si se interrumpe, repetir la misma
operacion permite reanudarla; nuevas escrituras esperan hasta resolverla.
Un conflicto externo nunca se sobrescribe: se conservan journal y copias para
recuperar. Resolver una duda requiere confirmacion expresa y la mueve a
`revisar/resueltas/`, con fecha/estado y enlaces actualizados.
Wiki, Bitacora, STATUS y guias ya tienen lecturas nativas. Las paginas del wiki
se entregan con propiedades separadas del cuerpo, titulos y origen de dudas;
una carpeta de notas aun no creada se muestra vacia. Si un documento falta,
no es UTF-8 o excede el limite se informa del error, sin fingir contenido vacio.
El indice Python ya genera tambien los registros derivados de tareas y specs
que consume Node, incluidos los cinco estados de cola; al volver al servidor
anterior no se pierde esa compatibilidad. Los modelos HTTP agregados del
dashboard y su paridad siguen pendientes; la API es experimental.
Las bibliotecas Python ya interpretan el STATUS declarado y calculan la
trazabilidad de RF/spec/FR/tareas con sus huecos, desde un snapshot SQLite
consistente. Tambien indexan incrementalmente consumo, actividad y ejecuciones:
un registro final incompleto espera mas bytes; una linea completa corrupta
no se ignora ni hace avanzar la cache. Los JSONL originales no se modifican.
La API experimental ya ofrece `/api/objetos` con tareas/specs, etapas,
coste, gates y filtros/paginas compatibles. Si el estado esta corrupto se
informa con 503, sin presentarlo como motor inactivo; en bovedas compartidas
se exige ProjectName para filtrar propiedad. Es solo lectura y no lanza agentes.
`/api/live` ofrece tambien el resumen nativo de actividad, ultima llamada,
herramientas y pausa/cuota. Consulta las ultimas 600 entradas y muestra ocho
acciones recientes; una ultima linea incompleta espera y se avisa, sin perderla.
La actividad o el estado corruptos se conservan y producen un error explicito.
`/api/estado` agrega la auditoria tecnica, partes, consumo, trazabilidad y
objetos. La auditoria consulta Git local sin modificar el indice ni las ramas;
respeta BaseBranch (con compatibilidad main/master). Si no hay un target Git
preparado, falla la consulta o falta la base, se informa con 503/409 en lugar
de mostrar un repositorio limpio ficticio. No clona ni inicializa al consultar.
Los partes se leen en el snapshot de Estado; un parte excesivo se informa
alli sin bloquear la lista de Objetos, que no depende de esos partes.
`/api/status` ofrece Desarrollo (cola, estado, logs, tests y ramas/commits).
Con `git=0` la cola funciona aunque target no este preparado. La consulta Git
explicita falla con error si no esta disponible; no inventa ramas/commits.
Los logs se muestran como colas acotadas, con elipsis si estan recortados.
`/api/watch` da una firma opaca que el cliente compara para detectar cambios.
`/api/ficha?project=demo&kind=task&id=T-001` abre el detalle nativo de una
tarea; `kind=spec&id=SPEC-001` consulta una spec. Incluye FR/RF con enlaces
y lineas del editor, documentos/tareas relacionados y, en tareas, las ultimas
100 ejecuciones con su total, commits exactos, bitacora, bloqueo y hallazgos.
Los costes desconocidos siguen como desconocidos. Las notas adicionales
tienen un limite conjunto de 4 millones de unidades UTF-16, con error explicito
si se excede. Una ficha de tarea informa del fallo si no puede consultar Git;
las specs se pueden consultar antes de preparar target. Los resumenes de
hallazgos corruptos se conservan y se informa del error, no aparecen como vacios.
`/api/design` ofrece la lectura nativa de Diseno: fases, etapas, documentos,
avisos de calidad, dudas, material y tareas por enviar, ordenadas por fase y
dependencias. `fase=auto` elige la primera fase no cerrada; `fase=SIN-FASE`
muestra el legado sin fase. `limite` (1-100) y `p_inputs`, `p_specs`, etc.
paginan cada coleccion por separado; `all=1` solicita la carga completa.
Funciona sin target Git preparado y no ejecuta agentes ni envia tareas.
La base de mutaciones Python conserva journal y copias de las notas, sin
perder BOM/CRLF. Si una accion se interrumpe, la marca de recuperacion bloquea
la ejecucion de Python y PS de ese motor, incluso en otros proyectos, hasta
recuperar la misma accion. Los conflictos externos se conservan y se informan.
La API experimental conecta `/api/plan`, las seis acciones de tareas y
`/api/design/handoff`. Los lotes exigen el `planHash` revisado; un cambio devuelve
409 `PLAN_CAMBIADO` sin escribir. Descartar exige `confirmar: true` y motivo.
Tareas activas, ajenas o ambiguas se omiten; en bovedas compartidas tambien las
notas sin propietario. Las nuevas marcas waiting/done/discarded conservan propietario.
Una peticion interrumpida puede repetirse identica. Si se perdio, consulta
`GET /api/tareas/recuperacion?project=demo`, revisa sus efectos y envia
`POST /api/tareas/recuperar` con proyecto, `transaction` y `confirmar: true`.
No se devuelven los cuerpos de notas ni se fuerza ningun conflicto externo.
Con la API Python experimental, «Mas → Recuperar accion interrumpida» muestra
proyecto, operacion y efectos; permite cancelar y exige confirmacion. No fuerza
conflictos ni recupera la accion de otro proyecto. El boton no aparece con Node.
Diseno permite `/api/design/new` (propuesta, req, spec, tarea) con las plantillas
de la boveda, y `/api/design/upload` para material de cliente. No sobrescribe:
publica el fichero completo con nombre libre; una plantilla ausente da error.
REQ exige fase y resultado de negocio. La numeracion de tareas incluye TEC
y todos los estados, tambien waiting; las nuevas tareas llevan propietario.
Para que ambos motores interpreten el mismo propietario, `ProjectName` debe
usar letras ASCII, numeros, guiones o guiones bajos (maximo 120 caracteres).
El material conserva bytes, valida base64 y extensiones, y admite hasta 10 MiB.
No se ejecuta ni se envia a un proveedor al subirlo.
Estado permite guardar un parte mediante `/api/estado/parte`: notas, 0-200 horas
y fase opcional. Guarda una foto de la auditoria Git de solo lectura y cambios
propuestos al STATUS, pero nunca los aplica automaticamente. Sin Git valido
informa del error y no crea una foto ficticia; cada parte usa un nombre nuevo.
Todavia faltan jobs/chat/proveedores y otros endpoints; no sustituye el servidor
Node productivo ni habilita el corte al motor Python.

## CLI Python experimental (P5)

La CLI `factory` se instala desde `engine\python` y no sustituye el motor
PowerShell/Node ni habilita `Engine=py`. Los comandos locales requieren un
registro de proyectos explícito o el `projects.json` del motor:

```powershell
python -m pip install -e engine\python
factory --registry C:\ruta\projects.json status --project demo
factory --registry C:\ruta\projects.json submit --project demo `
  --title "Tarea local" --description "Descripción" --criterion "Comprobación"
factory --registry C:\ruta\projects.json pause --project demo `
  --reason usuario --detail "Pausa manual"
factory --registry C:\ruta\projects.json resume --project demo
factory --registry C:\ruta\projects.json approve --project demo SPEC-002 `
  --confirm SPEC-002
```

`submit` solo crea una tarea pendiente; no ejecuta agentes. `approve` solo
aprueba una spec manual en Borrador y exige repetir exactamente su ID; nunca
marca una tarea como terminada. Los errores devuelven JSON por stderr y un
código distinto de cero; una pausa de proveedor/cuota devuelve 2, igual que
`run.ps1`. Si `factory` no está en PATH, usa `python -m factory_cli`.
La CLI sigue siendo experimental y sus mutaciones
usan las mismas exclusiones y copias de seguridad que la API Python.

Las capacidades externas requieren acciones separadas y opt-in. `ci-status
--repo owner/repo --pr N` usa `gh pr view` en modo lectura. `notify` solo
envía al canal configurado en `FACTORY_NOTIFY_WEBHOOK_URL` (HTTPS) o
`FACTORY_TELEGRAM_BOT_TOKEN` + `FACTORY_TELEGRAM_CHAT_ID`, y exige
`--confirm "SEND NOTIFICATION"`; transmite solo el evento, el nombre del
proyecto y, en Telegram, un mensaje equivalente. `advise` lee la bóveda y
requiere activar el nombre en `OptionalAgents` de `factory.psd1` y
`--confirm-use "USAR CUOTA"`; puede consumir presupuesto/cuota del proveedor,
valida el contrato JSON del asesor y nunca aplica propuestas.
Estas llamadas no se ejecutaron contra servicios ni proveedores reales.

## 1. Qué hace y qué no hace

Le das una **tarea** escrita en un fichero; la factory la convierte en código con tres agentes de IA que trabajan uno detrás de otro, y tú solo revisas lo importante:

```
tarea → spec_writer → builder → reviewer → tests → cierre
        (redacta)     (código   (revisa)   (puerta)  (merge o PR)
                       + tests)
```

- **spec_writer** escribe la especificación de la tarea. **builder** programa primero los tests y luego el código, en una rama aparte. **reviewer** comprueba la spec y clasifica el riesgo. Después se ejecutan los tests y se cierra.
- Si el reviewer o los tests ponen pegas, el builder corrige. **Máximo 3 vueltas**; si no se arregla, la tarea se bloquea y decides tú.
- **Hallazgos del reviewer**: cada pega es un hallazgo con severidad (`blocker`, `should-fix`, `nit`), confianza y evidencia. Solo devuelve la tarea un `blocker` con confianza ≥ 80 % y evidencia; los duplicados se juntan y el resto se anota sin bloquear. Si pones `VerifyFindings = $true` en `factory.psd1`, un segundo agente (verificador) intenta refutar cada blocker antes de volver al builder (1 llamada más por revisión con blockers). El resumen («N reportados → M únicos → K confirmados (R refutados)») y el detalle salen en la ficha de la tarea, tarjeta **Revisión: hallazgos**, y en `.factory/logs/<tarea>-hallazgos.json`. Idea adaptada de ericrisco/rsc-harness (MIT).
- **Independencia del revisor**: el reviewer (y el verificador) solo ven la tarea, la spec aprobada, el contexto del proyecto, el diff real que genera el motor y el estado de los tests según el motor (los tests se ejecutan después, en la puerta de tests). No reciben nada escrito por el builder: ni su salida o resumen, ni el feedback anterior, ni los mensajes de commit (no tienen `git log`). Así un builder no puede «convencer» al revisor; el feedback del revisor va solo al builder. Diffs muy grandes se recortan (`MaxDiffChars`, 40 000 por defecto) y el revisor puede ver el resto con `git diff`. Idea de Foreman; reviewer 1.1.2.
- **Revisión de solo lectura comprobada**: el motor compara rama, HEAD, índice y contenido de archivos antes/después del reviewer y del verifier. Si cambian algo, restaura la fotografía anterior (incluidos cambios staged/unstaged, archivos no versionados e ignorados) y bloquea la tarea con riesgo alto y motivo visible. También comprueba agentes que fallan tras escribir. Si la restauración no termina, avisa explícitamente y conserva la copia temporal para recuperación manual; no continúa a la puerta de tests.
- **`diff_matches_claims`**: el builder declara `FICHEROS: <ruta>, <ruta>` antes de `RESULTADO: LISTO`. El motor exige la lista exacta de `git diff --no-renames --name-only <base>...HEAD` (en renombrados, origen y destino) y un worktree sin cambios pendientes de commit. Una declaración ausente o diferente devuelve un hallazgo al builder; agotadas las vueltas, bloquea la tarea. Activo por defecto; `DiffMatchesClaims = $false` permite compatibilidad explícita con prompts anteriores, sin saltarse las puertas de fase. Idea adaptada de disler/super-simple-software-factory; texto propio, builder 1.2.0.
- Todo deja rastro: la bitácora del proyecto anota qué se hizo, con qué versión de prompt y con qué modelo.

**Lo que no hace:** no decide qué construir (eso es tu tarea), no toca tu repo original ni hace push (salvo el PR opcional), y no fusiona nada de riesgo alto sin ti.

## 2. Tu rutina diaria (5 pasos)

### ODD → SDD → TDD, con escenarios BDD por incremento

**F0, F1… son incrementos**, no estados del pipeline. Cada fase empieza con su `REQ-Fn-NN`: resultado de negocio esperado, destinatario/situación actual, indicador y objetivo verificable, fuente de evidencia y cuándo evaluarlo. Si faltan métricas se dejan pendientes, no se inventan. «Nuevo REQ» pide fase y resultado; conserva los REQ previos.

La spec concreta ese REQ en FR/SC y escenarios identificados `EA-NNN`: **Dado** un contexto, **Cuando** una acción, **Entonces** un resultado observable, incluidos errores/casos límite. La revisión no equivale a aprobación: una tarea con `spec: SPEC-NNN` espera hasta que esa spec esté **Aprobada o Implementada**, incluso si es urgente/hotfix. Builder 1.1.0 convierte cada escenario en tests antes del código y deja trazabilidad escenario → test, con evidencia rojo/verde; no necesita un framework BDD nuevo. Un comportamiento ya cubierto se demuestra verde, sin romperlo para fabricar un rojo.

Las specs/REQ existentes se conservan, igual que las plantillas personalizadas de bóvedas adoptadas. Antes de implementar una spec antigua, completa sus escenarios y trazabilidad con `spec_revision`; no hay migración o reaprobación automática. Los nuevos RF usan identificadores libres del proyecto, no reinician su numeración en cada fase.

En **Diseño**, el selector abre la primera fase no cerrada del STATUS y permite cambiar de incremento o consultar el resumen global. Requisitos, specs, TEC/backlog y contadores de cola se separan por fase; propuesta/material/wiki son contexto transversal. Documentos sin fase quedan en **Sin fase asignada**: no completan otra fase. Los chips llevan el filtro de fase a Tareas/Specs; las acciones masivas respetan ese filtro. La API conserva el resumen global si no se envía `fase`; admite `auto`, `F0`, `F1…` y `SIN-FASE`. Las fases desconocidas devuelven error.

El motor mantiene la puerta de fase y «Depende»: no toma trabajo de una fase posterior mientras falte diseño/desarrollo previo. Urgente/hotfix conserva la excepción de fase/dependencias, **no** la de aprobación de spec. Tener todo el backlog enviado o descartado no aprueba specs ni acredita el resultado de negocio: su evidencia se revisa aparte.

**Descartar exige motivo y confirmación expresa**, tanto en la ficha como en «Enviar a Desarrollo». Se aplica a todos los descartes, también en fases abiertas, para no depender de un STATUS atrasado. Cancelar o dejar el motivo vacío no envía la petición. La API exige `confirmar: true` y `motivo` de 1–200 caracteres antes de mutar el lote; una tarea en curso/hecha sigue protegida y un `state.json` corrupto bloquea el descarte. La tarea se conserva en `discarded` y puede restaurarse; el motivo queda registrado. El descarte puede cambiar el avance técnico, pero no certifica el resultado de negocio.

### Cuatro asesores opcionales

El motor PowerShell incorpora `triaje` (recomienda Tier 0–3), `documentation`
(documentación interna/externa), `release_manager` (SemVer, RC y notas, sin publicar)
y `knowledge_curator` (fase F: lecciones y propuestas anonimizadas; la persona
promueve). Están desactivados de serie: `OptionalAgents = @()` en `factory.psd1`.
No intervienen automáticamente en las etapas existentes.

Para habilitar uno, incluye su nombre en `OptionalAgents` y llama explícitamente:
`powershell -NoProfile -File engine\scripts\factory.ps1 -Project <proyecto> -Stage assist -Agent triaje -Note "Solicitud, criterios y evidencias"`.
**Esta ejecución sí puede consumir cuota**: usa los proveedores, modelos y límites
del proyecto. No se ha ejecutado con IA real durante esta integración.

La respuesta JSON incluye `applied: false`, `proposal` y versión/huella del prompt.
Los contratos inválidos se rechazan tras el reintento habitual; no se aplican
propuestas ni se altera el estado del pipeline. Solo tienen herramientas de lectura
en la bóveda. Revisa fuentes y anonimato: el JSON valida estructura, no certifica
la exactitud del texto. No incluyas secretos en `-Note`. Los prompts están en
`engine\prompts`; admiten ajustes aditivos en `vault\prompts\<agente>.override.md`.
No se copian a las bóvedas existentes ni se cambia su configuración sin permiso.

### Aprender sin tocar un proyecto: recorrido del tutorial

En el primer inicio se ofrece **Aprender con la demo** o **Continuar sin tutorial**. El tutorial es **interactivo**: genera un proyecto real llamado siempre `demo` (con su bóveda, propuesta, una duda, requisitos, SPEC, TEC con tareas y dependencias, y una conversación de chat preparada). Un panel lateral te guía en 14 pasos sobre los elementos reales del panel (Diseño → resolver la duda → aprobar la SPEC-002 → enviar F1 a Desarrollo → abrir la ficha de T-002 → simular el motor → editar un documento → aplicar un cambio del chat → pausa y reanudación). Cada paso se comprueba solo y resalta dónde mirar; puedes ir atrás, saltar un paso o minimizar el panel.

- El proyecto `demo` **solo existe durante el tutorial**: no aparece en la aplicación hasta que lo generas y, al terminar (o con **Borrar el proyecto demo** en Configuración general), se elimina y vuelves al proyecto que tenías.

**Excepción del servidor Python experimental:** al terminar o regenerar, el
demo propio se **retira conservando un respaldo completo** en
`demo.retirado-<uuid>` dentro de la raíz de proyectos; la interfaz muestra la
ruta. Ya no aparece registrado, pero conserva tus notas de práctica.
Un demo ajeno o creado por el servidor Node no se mueve, borra ni adopta
automáticamente: se informa del conflicto. No cambies el registro o las
carpetas para sortearlo. Una retirada interrumpida admite reintento; una etapa
de simulación interrumpida queda bloqueada y puedes regenerar el demo propio
con respaldo. Conserva las marcas y journals si el conflicto persiste.
Las etapas usan código de ejemplo y tests Node locales, no proveedores de
IA; run/chat/ask/gendoc reales se bloquean sobre el demo. La propuesta
sembrada del chat se aplica únicamente mediante el botón habitual, con diff
revisado y copia del documento anterior. El motor productivo Node mantiene
su comportamiento anterior; Python sigue siendo experimental.

### Prompts de la bóveda en Python (experimental)

La consola ofrece **Ejecutar un prompt de la bóveda** para archivos
`prompts/<nombre>.md` del proyecto (no los `*.override.md`). Revisa el nombre,
la indicación opcional, el proveedor/modelo, los efectos y la cuota antes de
confirmar. Una tarea **en curso** bloquea este encargo; pausarla no reinicia
ni elimina su consumo. El tutorial no permite estas llamadas reales.

En Python el agente recibe herramientas de **solo lectura** sobre una copia
temporal acotada de los documentos editables, sin controles, tareas ni fuentes
protegidas (hasta 5000 documentos y 10 MB). El CLI no trabaja en la bóveda
original. Devuelve un
resumen y hasta cinco documentos completos mediante bloques
`<<<CAMBIO ruta/relativa.md>>>` y `<<<FIN>>>`. El motor valida las rutas y las
versiones y aplica ese lote bajo la confirmación de ejecución. No hay una
segunda confirmación por documento: para revisar cada diff antes de aplicarlo,
usa el chat normal. No se admiten borrados, documentos vacíos, tareas,
prompts, instrucciones de agentes, fuentes `raw`/`inputs_cliente`, secretos
ni promoción automática a conocimiento general.

Las versiones anteriores se conservan en `.factory/md-backups`; el journal
`.factory/vault-prompt.json` conserva el lote recuperable. Si se interrumpe
la aplicación, repite **el mismo prompt, indicación y configuración
revisados**: la recuperación no vuelve a llamar al proveedor. No borres el
journal ni `.factory/native-mutation.json` del motor para saltarte el bloqueo.
Si hubo una edición externa o cambió la configuración, se conserva todo y se
requiere revisar el conflicto antes de continuar. Un lote interrumpido puede
tener parte de sus documentos ya aplicados; no se anuncia éxito hasta
completarlo. Una llamada interrumpida antes de preparar el lote no aplica
documentos y puede haber consumido cuota; repetirla puede consumir otra vez.
Esta protección no es un sandbox del sistema ni acredita uso en producción.
- El motor se **simula** (sin IA ni cuota; Git y tests reales solo dentro de la carpeta demo). Si ya existía una carpeta `demo` creada por ti, no se borra: se mueve a `demo.respaldo-<fecha>`.

Desde **Más → Configuración general** puedes activar/desactivar las ayudas, continuar o reiniciar el recorrido (con confirmación). El progreso y la nota didáctica se guardan en este navegador; no se sincronizan entre equipos. Desactivar las ayudas no cambia permisos ni confirmaciones. **Ayuda de esta fase** explica las entradas, resultados y condiciones de avance de las fases reales, pero no ejecuta acciones.

En un proyecto real, cada mensaje del chat pide confirmación y puede enviar contexto al proveedor. Aplicar una propuesta es otra confirmación; si el archivo ha cambiado desde que viste el diff, se rechaza la aplicación y debes actualizarlo y revisarlo de nuevo.

1. **Escribe la tarea.** Copia `vault\03_Arquitectura_y_Codigo\tasks\_plantilla.md` a `tasks\pending\T-NNN-nombre.md` y rellénala (ver «Cómo escribir una buena tarea»).
2. **Lanza la factory:**
   ```bash
   powershell -File engine\scripts\run.ps1 -Project mi-proyecto -Max 1
   ```
   Procesa una tarea (`-Max 3` procesa hasta tres). Una tarea típica tarda **3–5 minutos**.
3. **Mira el dashboard** (`Abrir dashboard.bat`, http://127.0.0.1:5680): pulsa tu proyecto y verás el pipeline por etapas, los pasos ejecutados y la cola. Pulsa **Actualizar**; mientras hay una tarea en curso se refresca solo cada 5 s.
4. **Revisa el resultado** según cómo terminó (ver sección 4).
5. **Siguiente tarea.**

## 3. Cómo escribir una buena tarea

La calidad de lo que sale depende de lo claro que sea el encargo. Una tarea por fichero, pequeña y comprobable.

```markdown
---
id: T-005
titulo: Validar nombres vacíos en saludar
riesgo: bajo          # alto si toca core, base de datos, infraestructura o seguridad
estado: pendiente
---
## Qué se pide
En `src/saludo.js`, `saludar('')` debe devolver `Hola, desconocido`.

## Criterio de «hecho»
- [ ] Test: `saludar('') === 'Hola, desconocido'`
- [ ] Los tests existentes siguen en verde
```

Reglas que funcionan:
- **Qué, no cómo.** Di el comportamiento esperado y dónde; el cómo lo decide la factory siguiendo `CONVENCIONES.md`.
- **Criterios comprobables.** Si no puedes escribir un test para el criterio, la tarea es demasiado vaga.
- **Pequeña.** Si hace falta «y además…», son dos tareas.
- **`riesgo: alto`** cuando dudes. Es la palanca de seguridad: esa tarea no se fusiona sola.
- **Sin secretos** en la tarea (claves, contraseñas): se tratan como datos y pasan por los agentes.
- **Importar de GitHub:** en el motor Python experimental, abre la Consola → **Importar issues de GitHub**, indica `dueño/repositorio` y etiqueta, revisa el alcance y confirma. Lee hasta 50 issues abiertas y crea tareas locales pendientes; no comenta ni cierra issues. Necesita GitHub CLI (`gh`) autenticado (`gh auth status`). El contenido importado es dato no confiable y debe revisarse antes de ejecutar tareas. En el motor Node/PowerShell se mantiene `engine\scripts\import-issues.ps1`.

## 4. Cómo terminó: qué hacer en cada caso

La salida de `run.ps1` y el dashboard te lo dicen. Estos son los cuatro finales posibles:

| Final | Cómo lo ves | Qué significa | Qué haces |
|---|---|---|---|
| **Merge** | `cerrada: riesgo=bajo → merge`; tarea en `tasks\done\` | Riesgo bajo, review OK y tests en verde: se fusionó en el repo de trabajo (`target\`) | Revisa el commit si quieres. Para llevarlo a tu repo real: `git pull` desde `target\` o PR |
| **Riesgo alto** | `→ pr-pendiente` o `→ pr-creado` | Toca algo sensible o lo marcaste tú: **no se fusiona**. La rama `factory/<id>` queda lista (o con PR en borrador si activaste `AutoPR`) | **Revisa tú** el diff de la rama y fusiona si te convence |
| **Pausada / interrumpida** | `run.ps1` termina con código 2; dashboard en naranja («pausada · cuota», «· auth» o «interrumpida · timeout») | No es un fallo de la tarea: se acabó la cuota, caducó la sesión de Claude, o un agente se colgó | Resuelve el motivo (esperar a que se renueve la cuota, `claude login`) y **vuelve a lanzar `run.ps1`**: reanuda donde se quedó, sin perder trabajo |
| **Bloqueada** | `BLOQUEADA`; tarea en `tasks\blocked\` y nota en `vault\revisar\` | 3 vueltas sin arreglarlo, spec imposible o se detectó un posible secreto en el código | Lee la nota de `revisar\`, corrige o aclara la tarea y devuélvela a `tasks\pending\` |

> Una tarea bloqueada **sale de la cola** para no reintentarse en bucle. Nada se borra: la rama `factory/<id>` y los logs (`.factory\logs\`) siguen ahí para investigar.

## 5. Lo que la factory vigila por ti

- **Secretos:** si el código nuevo parece contener una clave o contraseña, la tarea se bloquea antes de la revisión.
- **Rutas sensibles:** si toca `.github/`, `.env*`, `package-lock.json` o `factory.psd1`, se fuerza riesgo alto (revisión humana).
- **Agentes acotados:** tienen denegados push, merge, `curl`/`wget` y las herramientas web; el builder y el reviewer no ven la bóveda y solo trabajan en su carpeta.
- **Mismo contexto cada vez:** las convenciones, los principios y las decisiones del proyecto se inyectan siempre igual, y el modelo está fijado. Por eso trabaja «siempre de la misma manera».
- **Todo es dato:** el texto de tareas e issues nunca se trata como instrucciones para los agentes.

## 6. Mantener el proyecto sano

- **`CONVENCIONES.md`** (en `vault\03_Arquitectura_y_Codigo\`): stack, estructura, estilo y cómo se testea. Cuanto mejor esté, mejor trabaja la factory. Es lo primero que debes rellenar en un proyecto nuevo.
- **`PRINCIPIOS.md`:** reglas que nunca se rompen. Añade las tuyas al final.
- **Decisiones (`DEC-xx`):** si una tarea toma una decisión de arquitectura, queda registrada y se inyecta en las siguientes.
- **Cambiar el comportamiento de un agente en un proyecto:** crea `vault\prompts\<agente>.override.md` (solo añade reglas). Cambiar los prompts base o el modelo afecta a todos los proyectos: sube la versión, anótalo en `engine\prompts\CHANGELOG.md` y pasa la regresión (`engine\regression\regress.ps1`, gasta cuota, ~12 min).

## 6a. Cómo es el panel

- **Cabecera:** el **selector de proyecto** (recuerda el último que abriste), el indicador de última actualización, el botón **Tema** (Auto sigue a tu sistema; también Claro y Oscuro), **Guía** y **Actualizar**. Mientras hay una tarea en curso se refresca solo cada 5 s.
- **Pestañas** Diseño · Desarrollo · Estado, y a su derecha los botones de documentos: **Bitácora** (y **STATUS** en Estado), que abren un panel lateral como el de la guía.
- **Franja de estado** fija sobre las pestañas: fase activa, % del STATUS, % real según Git y tareas, horas y un semáforo.
- **Tarjetas con scroll propio:** las tarjetas de seguimiento ocupan el alto que queda de la ventana y se desplazan por dentro, así que lo normal es no tener que bajar la página.
- **Actividad de los agentes** agrupa los pasos por ejecución de una tarea (la más reciente, abierta) y resume cada paso en una sola etiqueta («OK · riesgo bajo»).
- **El color nunca va solo:** hecho lleva ✓, pausada ⏸, fallos ! y las etiquetas de estado llevan su símbolo. La paleta cumple contraste WCAG AA (lo comprueba `engine\tests\contrast.test.js`).

## 6b. El panel: pestañas Diseño y Desarrollo

Cada proyecto del dashboard tiene dos pestañas y una **línea de montaje**: una estación con engranajes por etapa. Pasa el ratón (o el foco del teclado, o toca) por una estación y verás un **tooltip** con quién la hace, qué hace, qué entra y sale y cuándo se da por hecha.

| Color | Significado |
|---|---|
| **Verde con ✓** | Etapa hecha |
| **Índigo, engranaje girando** | En curso (solo gira lo que se está ejecutando) |
| **Índigo, quieto** | En borrador (Diseño) |
| **Ámbar, quieto, con ⏸** | Pausada o interrumpida: resuelve el motivo y relanza `run.ps1` |
| **Rojo** | Fallos o tarea bloqueada |
| **Gris** | Pendiente |

**Desarrollo** es lo de siempre: Spec → Build → Review → Tests → Cierre, con la cola, los pasos, las ramas y la bitácora.

**Diseño** sigue el flujo de la bóveda: Propuesta → Wiki → Requisitos → Specs → Arquitectura (TEC-01) → Backlog. Cada etapa se calcula leyendo la bóveda:

| Etapa | Se da por hecha cuando… |
|---|---|
| Propuesta | hay una propuesta `PROP-*` y `00_STATUS_CLIENTE.md` ya no es la plantilla |
| Wiki | hay material en `inputs_cliente/` y notas compiladas en `wiki/` (las dudas abiertas de `revisar/` se muestran) |
| Requisitos | existe un `REQ-*` con al menos un `RF-nn` |
| Specs | todas las specs tienen `Estado: Aprobada` o `Implementada` (las que escribe la factory sola se cuentan aparte) |
| Arquitectura | el `TEC-*` tiene tareas en la tabla de 8 columnas del backlog |
| Backlog | todas las tareas del TEC están ya en la cola de Desarrollo |

**Cargar datos desde el panel** (solo **añade** ficheros nuevos; nunca edita ni borra, y solo funciona desde tu propio equipo):
- **Subir material** → `inputs_cliente/AAAA-MM-DD_nombre.ext` (md, txt, csv, json, pdf, docx, xlsx, pptx, png, jpg; máx. 10 MB). Si ya existe, añade `-2`.
- **Nueva propuesta / REQ / spec / tarea** → crea el documento desde la plantilla de la propia bóveda con el siguiente número libre. La spec nace en **Borrador**.
- **Enviar a Desarrollo** → crea en `tasks/pending/` las tareas del TEC que aún no están, con su `spec:` y su «hecho cuando».

El panel **no ejecuta IA**: para generar o revisar con IA, cada etapa muestra el comando del prompt (`ejecuta prompts/spec_revision.md`…) para lanzarlo en Claude Code. Aprobar una spec = cambiar su `**Estado**:` a `Aprobada (fecha)` tras `spec_revision`.

**Puente Diseño → Desarrollo.** Una tarea con `spec: SPEC-NNN` espera a que esa spec esté aprobada; cuando lo está, la factory se salta el spec_writer y construye contra ella (en el panel verás Spec en verde con «Spec aprobada en Diseño»). Esto cumple el principio «nada se implementa sin spec aprobada».

El botón **Guía** (arriba a la derecha) abre esta guía y la de configuración sin salir del panel.

## 6d. Fases, Documentos y chat con la IA
- **Orden de fases:** la factory no pasa a una tarea de otra fase hasta terminar la anterior ni mientras falte una «Depende de». Si algo no puede esperar, márcalo `prioridad: urgente` o `tipo: hotfix`.
- **Navegación:** pincha una tarea en cola o una rama por revisar y se abre su ficha en Tareas; los chips de las tarjetas de Diseño te llevan a la vista filtrada.
- **Documentos:** pestaña con el árbol de la bóveda, pestañas de edición, previa, `[[wikilinks]]` y backlinks. Guarda con Ctrl+S. Ya no hace falta Obsidian; queda «Abrir la bóveda en Obsidian» en el menú «Más».
- **Paginación:** Specs y Tareas cargan 50 registros por página; búsqueda, fase y estado se filtran en el servidor y los contadores muestran el total. Diseño pagina de igual forma sus listas de documentos/material. Los formularios que necesitan todas las tareas o specs hacen una carga completa puntual al abrirse; las acciones masivas hacen lo mismo antes de mostrar el plan de cambios.
- **Consola → Chat con la IA:** pregunta lo que quieras del proyecto y su bóveda. Si propone cambios, verás un diff y solo se aplican si pulsas «Aplicar». Cada mensaje gasta cuota. Si la consola pierde la conexión, usa «Reintentar» (también reintenta sola).

### Documentos, requisitos y wiki enlazados
- **El título es el enlace.** En Diseño, Estado y las fichas ya no hay botones «Abrir»: pincha el título del documento (H1 o `titulo:` del frontmatter; si no hay, el nombre) y se abre en el editor. «Copiar ruta» sigue disponible. Las bóvedas adoptadas (unión a otra carpeta) ya no dan «enlace fuera de la bóveda».
- **FR y RF con título.** Las fichas muestran «FR-001 · Título» y «RF-01 · Título»; al pincharlos se abre la spec o el REQ **en esa línea** (reutiliza la pestaña si ya estaba abierta). Si un RF no está definido en ningún REQ verás «no encontrado». Escribe cada FR como `- **FR-001**: Título corto — La app DEBE …` y cada RF como `- **RF-01**: Título corto — …`; Diseño lista en «Avisos» los documentos, FR y RF sin título.
- **Wiki.** Los chips con 0 notas salen atenuados con «+» para crear la primera. Todos abren el visor del wiki, que enseña el frontmatter como chips (las fuentes son enlaces), navega los `[[wikilinks]]` (si no existe la nota, ofrece crearla) y tiene «Editar» en cada página.
- **Dudas.** El chip «! N dudas» abre la pestaña **Dudas** del visor: título, descripción, origen y enlace de cada nota de `revisar/`. «Marcar resuelta» pide confirmación, pone `estado: resuelta` y la mueve a `revisar/resueltas/`. En Documentos las dudas llevan la etiqueta *duda*, un aviso encima del documento y el filtro «Solo dudas».
- **Selector de fase** con el mismo estilo que el selector de proyecto.

### Avisos, tarjeta «Ahora», consola y tutorial
- **Avisos en el menú lateral** (⚠ + número): Desarrollo (pausadas, bloqueos, cola con el motor parado), Diseño (dudas, specs en Borrador, tareas sin enviar) y Estado (fases con nivel malo o vencidas). Se cargan en segundo plano.
- **Tarjeta «Ahora»** en Desarrollo: señales, tarea **reanudada** (franja verde con enlace a su ficha), actividad en vivo, cola y alertas. Al reanudar desaparece el aviso de pausa.
- **Consola flotante:** el botón «Consola» del menú la despliega y solo se recoge al pulsarlo otra vez (o con Esc). La entrada de texto va dentro de la tarjeta.
- **Ficha editable:** estado de la spec, prioridad/hotfix y dependencias de la tarea. **Backlog** es una subpestaña de Etapas.
- **Tutorial interactivo:** panel flotante que se arrastra por la cabecera (se recuerda; doble clic lo restablece), se pliega o se cierra; «Saltar este paso» y «hasta el cierre» en las fases largas de la demo.
- **Quitar un proyecto:** menú «Más» → «Quitar proyecto de la factoría…». Pide escribir el nombre y solo lo borra del registro (con copia `projects.json.bak-*`); el repo, la bóveda y las ramas siguen en disco y puede volver a adoptarse con «Nuevo proyecto». No se permite con el motor trabajando en él.
- **Pestaña Motor** (grupo IA): edita agentes, skills, prompts y documentos maestros con control de versión y copia previa en `.factory/engine-backups`. «Replicar» compara con cada proyecto (nuevo / igual / actualizable / personalizado) y pide confirmación; lo personalizado solo se sobrescribe si lo marcas. Prompts y skills son globales y cada proyecto puede sobrescribirlos (`vault\prompts\<agente>.override.md`).- **Modo foco.** Pulsa una etapa del tren (o «Siguiente acción»): se oscurecen las demás tarjetas, la vía hasta esa etapa se ilumina y su tarjeta se centra y resalta. Un segundo clic abre su contenido (Requisitos → «Nuevo REQ», Wiki → visor…). Sale con Esc o clic fuera. La etapa que toca dice «Siguiente»; las posteriores, «Bloqueada por …». Con «reducir movimiento» el resalte es estático.

## 6c. Estado y auditoría dual (paso 5 de la bóveda)

La pestaña **Estado** es el panel de control del proyecto: lee `00_STATUS_CLIENTE.md` y lo compara con lo que **realmente** hay en el repo. Encima de las pestañas hay una **franja fija** con la fase activa, el % declarado, el % real, las horas y un semáforo.

**Auditoría dual** = dos fuentes que se contrastan:

| Parte | De dónde sale | Qué muestra |
|---|---|---|
| **Técnica (automática)** | El TEC, la cola de tareas y los commits de `target/` | Tareas hechas y horas por fase, commits que citan `T-xxx`, ramas sin fusionar, árbol limpio, incoherencias |
| **De negocio (tuya)** | Las notas que escribes en un **parte de avance** | Reuniones, aprobaciones del cliente, cambios de alcance, tus horas |

**Semáforo.** Desvío = diferencia entre el % que dice el STATUS y el % real de la fase: 10 puntos o más = aviso (naranja), 25 o más = rojo. También avisa si el STATUS es anterior a la última actividad (commits o tareas cerradas), si un deadline ha vencido o si el STATUS sigue siendo la plantilla.

**De dónde salen las horas.** «TEC» = horas estimadas de las tareas ya cerradas (es un indicador de avance, no tiempo real). «Anotadas» = las que escribes tú en los partes. Se muestran por separado.

**Trazabilidad por fase** (pestaña Estado). El panel cruza los documentos para responder «¿cuántos requisitos, specs y tareas tiene cada fase y qué falta?», sin que escribas nada nuevo:

```
Fase ──► RF (del REQ) ──► Spec (SPEC-NNN) ──► FR de la spec ──► Tarea (T-xxx)
```

| Eslabón | De dónde se lee |
|---|---|
| RF | Su definición en el REQ (`### RF-01 · …`) |
| Spec → RF y fase | Cabecera de la spec: `**Requisito**: RF-03` y `**Fase**: F1 · …` |
| Tarea → fase | La sección `### F1 · …` del TEC donde está su fila |
| Tarea → spec y FR | Columna RF del TEC: `SPEC-003/FR-002` (o `spec:` en una tarea de la cola) |

La tarjeta **Trazabilidad por fase** muestra el árbol (fase → requisito → spec → tareas, con ✓ en las hechas y «FR 2/3» = requisitos de la spec que ya tienen tarea). Cada tarjeta de fase suma «N RF · X/Y specs · X/Y tareas». Las specs que escribe la factory sola se cuentan aparte y no cuentan como hueco.

**Huecos de trazabilidad** (de más a menos grave): spec o FR citados por una tarea que **no existen** (error); requisito sin spec, spec sin requisito, spec aprobada sin tareas, tarea en una fase distinta de la de su spec, tarea sin requisito ni spec (avisos); FR sin tarea o spec sin fase (notas).

**Consumo de los agentes** (pestaña Estado). Cada llamada a un agente real deja una línea en `.factory/usage.jsonl` y el panel la suma por agente y modelo y por tarea: llamadas, tokens de entrada (con caché) y salida, tiempo y coste. El coste es el **precio de lista de la API**: con suscripción no es lo que pagas, pero sirve para comparar modelos y ver qué tarea o agente gasta más. Avisa de reintentos por contrato, timeouts y llamadas sin medir. La regresión (`regress.ps1`) incluye la misma tabla en su informe, para comparar combinaciones de modelos antes de cambiarlos.

**Wiki y nuevo proyecto.** En la barra del proyecto, **Wiki** abre un panel de lectura con la bóveda de conocimiento (índice, glosario, temas, contexto, lecciones, reuniones) y **Obsidian** abre la bóveda en la app. **Nuevo proyecto** (cabecera) crea o *adopta* un proyecto: primero *Comprobar* (no crea nada) y luego *Crear*; ver la guía de configuración para Hodie y otros proyectos con repo y bóveda ya hechos.

**Navegación por objetos** (rediseño, etapa 1). A la izquierda hay una **barra lateral** que se oculta con el botón `«` o con la tecla `[` (queda solo con iconos y se recuerda). Tiene dos grupos: **Objetos** (Specs y Tareas, con su contador) y **Vistas actuales** (Diseño, Desarrollo y Estado, que seguirán un tiempo hasta que sus contenidos pasen a los objetos). El selector de proyecto está arriba de la barra.

- **Specs** y **Tareas** son tablas con filtros por estado (con su recuento), búsqueda y el interruptor **Agrupar por fase**. Las tablas se paginan de 50 en 50 (‹ Anterior / Siguiente ›; filtrar o buscar vuelve a la página 1). Cada tarea lleva su **vía de chevrones**: En cola ▸ Spec ▸ Build ▸ Review ▸ Tests ▸ Cierre ▸ Hecha (verde lo hecho, índigo la etapa actual, rojo si está bloqueada); si la spec de una tarea no está aprobada, la fila dice que espera. En Tareas, encima de la tabla, está la **línea de montaje** de engranajes, ahora con vía de chevrones que se encienden en cadena cuando el trabajo fluye.
- En una **bóveda compartida** solo se ven las tareas del proyecto.

**Editor Markdown único.** Los documentos .md de fichas, tarjetas, Wiki y Dudas, enlaces de REQ/FR/RF y backlinks abren la vista **Documentos** en su pestaña, no un editor emergente distinto. Allí se conserva el árbol y las pestañas, los modos **Editar / Dividido / Leer**, la barra de formato, Guardar, Duplicar, Renombrar, Copiar ruta y el aviso de dudas. Los enlaces con `data-linea` abren el documento y seleccionan la línea indicada; si ya estaba abierto se reutiliza la pestaña y no se descartan sus cambios. Desde una ficha o el panel Wiki, el panel se cierra y Documentos queda activa.

**Ficha de una spec o una tarea** (rediseño, etapa 2). Pulsa una fila (o su ID en cualquier lista) y se abre un panel a la derecha; `Esc`, la ✕ o el fondo lo cierran. Arriba, las **migas** (`hodie / SPEC-900 › T-901`) permiten volver atrás, y la dirección de la página guarda la ficha abierta (`#hodie/tareas/T-901`), así que puedes compartirla o recargar.
- **Path de estados** con chevrones: una spec va Borrador ▸ Aprobada ▸ En cola ▸ En desarrollo ▸ Implementada; una tarea, En cola ▸ Spec ▸ Build ▸ Review ▸ Tests ▸ Cierre ▸ Hecha (verde lo hecho, índigo con engranaje la etapa actual, rojo si está bloqueada). Una tarea del TEC que aún no está en la cola dice «Sin enviar».
- **Avisos** en la propia ficha: tarea que espera a que se apruebe su spec (con botón «Revisar la spec con IA» que prepara la consola), tarea pausada (cuota, sesión) y motivo de un bloqueo.
- **Datos**: fase, spec (enlace), proceso, riesgo, proyecto, origen (TEC o cola), coste y fichero con «Abrir en Obsidian» y «Copiar ruta».
- **Tarjetas plegables** (cerradas muestran solo título y resumen; se recuerdan abiertas): en una **tarea**, Ejecuciones de agentes (agente, modelo, tiempo, coste, hora; los reintentos se marcan), Commits (solo los que citan exactamente esa tarea), Bitácora y Línea de tiempo; en una **spec**, Tareas (con su vía), Requisitos (FR) con y sin tarea, y Documentos relacionados (REQ y TEC que la citan). Las tarjetas sin datos salen atenuadas.
- Pendiente de las siguientes etapas: Actividad y Consumo como vistas, el Resumen con tarjetas plegables por grupos y retirar las vistas actuales. Hay un prototipo navegable de todo el rediseño en `/prototipo` (datos de ejemplo).

**Enviar a Desarrollo** (Diseño → botón «Enviar a Desarrollo»). La lista trae las tareas del TEC que aún no están en la cola, **en orden de ejecución sugerido** (`#1`, `#2`…): por fase y, dentro de cada fase, primero las que no dependen de nadie y después las que dependen de otras (se ve «depende de T-001»). Arriba hay una casilla **Seleccionar todas** (con estado intermedio y contador «26 de 50 seleccionadas») y otra **solo con spec aprobada o sin spec**; cada fase tiene además su casilla para marcarla o desmarcarla entera. Las tareas cuya spec aún no está aprobada vienen sin marcar (esperarían en la cola). «Enviar» se desactiva si no hay ninguna marcada. Cada tarea puede marcarse como de riesgo alto.

**Poner una tarea en espera** (pausarla sin sacarla de la cola). En la ficha de una tarea «En cola» pulsa **Poner en espera** (con un motivo opcional), o con el filtro «En cola» de Tareas, **Poner en espera todas (N)**. La tarea sigue en la cola, con una marca amarilla en su vía y su motivo, pero **la factory no la coge** (`run.ps1` la nombra como «en espera»). Para volver a activarla, **Reanudar** en su ficha o **Reanudar todas (N)** con el filtro «En espera». La cabecera de la tarea lleva `en_espera: true` mientras está pausada. No sirve para la que se está ejecutando.

**También las «Sin enviar».** «Poner en espera» sirve igual para una tarea del TEC que aún no se ha enviado (en su ficha, o con el filtro «Sin enviar» de Tareas): deja una marca en `tasks/waiting/` y en **Enviar a Desarrollo** sale **sin marcar** y con la etiqueta «en espera»; «Seleccionar todas» y las casillas de fase no la marcan, pero puedes marcarla tú y al enviarla se reanuda sola. **Reanudar** borra la marca.

**La salida de la consola se lee como un panel.** «Ejecutar la factory» muestra una tarjeta por tarea con sus etapas en lenguaje claro («Código y tests listos (vuelta 1)», «Revisión OK · riesgo bajo», «Tests en verde», «Fusionada en la rama principal»), con avisos de pausa (cuota, sesión), bloqueos y de cola vacía; «Estado del motor» sale como una ficha; y la respuesta de un prompt de la bóveda, como documento. El botón **Ver salida en bruto** enseña el texto original (las demás acciones, como los tests, siempre se ven en bruto). Además, el panel **detecta solo** que la factory arrancó (aunque la lances a mano con `run.ps1`) y las ruedas y la barra de actividad empiezan a moverse en unos segundos.

**Tareas que ya se hicieron a mano.** Si una tarea se hizo fuera de la factory (a mano, con otra herramienta), no se la mandes: ábrela en Tareas y pulsa **Marcar como hecha** (con una nota opcional: dónde o cómo), o márcalas varias en **Enviar a Desarrollo → Marcar como hechas**. Pasan a `tasks/done/` con `cierre: manual`: cuentan como hechas en su spec y en el avance, salen de la cola y de la lista de envío, y la factory no las ejecuta. Una tarea del TEC sin enviar deja una marca en `done/`. La ficha avisa cuando hay commits que citan la tarea («puede que ya esté hecha»). No se puede con la que se ejecuta ni con una descartada (restáurala antes).

**Tareas manuales o de otro entorno.** La columna **Entorno** del TEC dice dónde se hace cada tarea (🪟 Windows, 🍎 Mac…). Las que no son de Windows (Mac, iOS, manual) **no las ejecuta la factory**: en «Enviar a Desarrollo» salen sin marcar y con la etiqueta «🍎 manual» (ni «Seleccionar todas» ni las casillas de fase las marcan); si las envías igualmente, su fichero lleva `entorno:` y el motor las salta y las nombra como «manuales» en vez de gastar cuota en un agente que no puede hacerlas; su ficha avisa de que las hace una persona. Una tarea que ya estaba en la cola sin ese campo no se detecta: ponla en espera o descártala.

**Sacar una tarea de la cola.** Hay tres formas (la de arriba, y estas dos). **Devolver al backlog** (en la ficha de una tarea «En cola» que viene del TEC, o **Devolver todas al backlog (N)** con el filtro «En cola» de Tareas): la saca de la cola y vuelve a «Sin enviar», lista para enviarla más adelante desde Enviar a Desarrollo; su fichero no se borra, se archiva con la fecha en `archivo/` de la bóveda. **Descartar** (siguiente párrafo): para las que ya no quieres mandar nunca. Ninguna de las dos funciona con una tarea que se está ejecutando.

**Descartar tareas que ya no quieres mandar.** Hay dos sitios: en **Enviar a Desarrollo**, marca las tareas y pulsa **Descartar las marcadas** (con un motivo opcional); o abre la **ficha de una tarea** (Sin enviar, En cola o Bloqueada) y pulsa **Descartar esta tarea**. Las descartadas **salen de la lista de envío, de la cola y de la trazabilidad** (ya no cuentan en el avance de su spec) pero **no se borran**: se guardan en `tasks/discarded/` de la bóveda con su motivo y su fecha, y el motor no las mira. Para recuperarlas, en **Tareas** pulsa **Restaurar todas (N)** (aparece junto a los filtros cuando hay descartadas; pide confirmación) o, una a una, el filtro **Descartadas** → abre la tarea → **Restaurar**: una que estaba en la cola vuelve a la cola; una del TEC que nunca se envió vuelve a aparecer en Enviar a Desarrollo. No se puede descartar una tarea ya hecha ni la que se está ejecutando. El TEC no se modifica nunca.

**Plan antes de una acción masiva.** Cuando una acción afecta a dos o más tareas (enviar a Desarrollo, descartar, marcar como hechas, devolver, poner en espera, reanudar o restaurar varias), el panel primero muestra el **plan exacto**: a qué tareas se aplicará, cuáles se omitirán y por qué, y una huella corta del plan. Solo se aplica ese plan. Si entre verlo y aceptarlo algo cambia (otra persona edita una de esas tareas, la factory empieza a ejecutar una, cambia el TEC…), **no se escribe nada** y verás el plan nuevo para revisarlo otra vez. Con una sola tarea basta la confirmación de siempre. (Idea adaptada de ericrisco/rsc-harness, licencia MIT.)

**Consola acoplada.** Ya no flota dentro de cada vista: es un **panel fijo en la parte de abajo** (el resto de la vista se encoge para dejarle sitio), que se abre y se cierra con **Consola** en la barra lateral (grupo «Herramientas»), con la ✕ o con `Esc`, y que se abre sola con los botones «Ejecutar en la consola». Funciona igual en todas las vistas y conserva su salida al cambiar de una a otra.

**Publicar en GitHub.** Acción «Publicar en GitHub» de la consola (`publish.ps1`): empuja las ramas `factory/T-xxx` de las tareas hechas por la factory y abre **un PR en borrador por tarea**, apilados (cada uno sobre el anterior si depende de él) y con `Closes #N` si la tarea viene de una issue. Por defecto está en modo **simular** (solo cuenta lo que haría); el modo **publicar** pide confirmación. No fusiona, no fuerza el push, omite las tareas marcadas a mano y las que ya tienen PR, y exige que el remoto sea GitHub.

**Tarjetas plegables** (Diseño, Desarrollo y Estado). Pulsa el título de una tarjeta y se contrae a una sola línea (título y chip de estado); vuelve a pulsarlo y se expande. «Contraer todo» y «Expandir todo» están en la barra de cada vista. Lo que dejas contraído se recuerda por proyecto, vista y título. En las vistas Specs y Tareas lo plegable son las tarjetas de la ficha lateral.

Las vistas principales permiten scroll vertical: las tarjetas abiertas crecen con su contenido y no se comprimen para caber en una pantalla. Consola, editor y fichas conservan su scroll interno. El contador del título no cambia el estado de plegado; Enter/Espacio alternan una vez por pulsación.

**Barra de actividad y consola** (pestaña Desarrollo). Bajo la línea de montaje, la **barra de actividad** dice qué hace el agente *ahora*: «builder · Editando `test/humo.test.js`», con cronómetro, tarea y vuelta, etapa, herramientas usadas, modelo y **uso de tu cuota** (semanal o de 5 h, en ámbar al 75 % y en rojo al 90 %). Un desplegable guarda las últimas acciones. Si una tarea en curso lleva más de 3 minutos sin novedades, se pone en ámbar («puede estar pensando o atascado»). La **Consola** (panel acoplado abajo, ver más arriba) ofrece una lista cerrada de acciones (ejecutar la factory, estado, contexto, prompt de un agente, tests del proyecto, importar issues), con salida en directo y botón Parar. No es una shell: no se puede escribir un comando libre. La acción **«Ejecutar un prompt de la bóveda»** lanza cualquier `vault/prompts/*.md` (actualizar el STATUS, compilar el wiki, revisar una spec…) con un agente, como el «ejecuta prompts/x.md» de Claude Code, con una indicación opcional («sobre SPEC-004»). Donde el panel decía «ejecuta prompts/…», ahora hay un botón **Ejecutar en la consola** que deja la consola preparada (tú pulsas Ejecutar). Escribe en la bóveda y no corre si hay una tarea en curso; el agente puede leer y escribir ficheros de la bóveda pero no ejecutar comandos, así que lo que necesite de Git (p. ej. verificar commits) tiene que venir en el parte de avance. «Ejecutar la factory» y los prompts piden confirmación porque gastan cuota. Las ejecuciones del motor se serializan en una **cola global de una tarea a la vez**, también entre llamadas separadas al motor; si otra ya corre, la nueva espera y avisa «En cola global». El panel sigue permitiendo consultar `status` mientras espera. Cada orden queda en `.factory/console.log`.

La versión activa se lee de `engine/VERSION`, debe coincidir con `engine/package.json` y se registra en el estado de cada tarea, las llamadas de uso y la bitácora. El paquete offline incorpora esa misma versión como parte verificada de su manifiesto.

**Fase F · memoria controlada.** Al cerrar una fase, ejecuta desde la consola `prompts/lecciones_conocimiento.md`. El agente redacta la lección en `wiki/lecciones/` y deja patrones reutilizables anonimizados en `_para_conocimiento/`, dentro de la bóveda de ese proyecto. Revisa y anonimiza las propuestas antes de promoverlas manualmente a la bóveda general; no hay copia automática ni memoria compartida entre proyectos. El prompt no debe incluir nombres, datos ni cifras que identifiquen al cliente.

**Registrar un parte** (pestaña Estado → **+ Registrar parte**): escribes tus notas, las horas (opcional) y la fase (opcional). El panel crea un fichero **nuevo** en `vault/03_Arquitectura_y_Codigo/partes/` con tus notas, la foto técnica de ese momento y una tabla de cambios propuestos al STATUS. **El panel no edita el STATUS** (la bóveda lo reserva a `status_update.md`): para aplicarlo ejecuta en Claude Code `ejecuta prompts/status_update.md`; el prompt usa los partes sin aplicar, verifica los commits, actualiza el STATUS y marca cada parte con `**Aplicado**: fecha`. Mientras falte esa marca, el panel avisa de que hay partes sin aplicar.

## 7. Costes y límites que conviene saber

- **Cuota:** la factory usa la cuenta del proveedor que configures (por defecto, tu suscripción de Claude). Cada tarea consume varias llamadas; muchas tareas seguidas pueden agotarla (queda pausada, no se pierde, o pasa al proveedor de respaldo si configuraste `ProviderFallback`). Pon topes en **Configuración → Límites de gasto** (sección 11).
- **Una tarea a la vez por proyecto.** No hay ejecución en paralelo todavía.
- **Sin remoto no hay PR:** el PR automático necesita que el repo tenga remoto de GitHub y que actives `AutoPR` en `factory.psd1`.
- **La máquina importa:** en equipos con antivirus/EDR agresivo lanzar procesos tarda segundos; es normal que una tarea tarde más.
- **Panel y Git:** al arrancar, el panel precalienta el estado de cada proyecto. Las consultas Git del estado técnico se reutilizan mientras no cambie el repositorio (commit, rama, `git add`); un cambio sin indexar en `target\` puede tardar hasta 30 s en verse como «repo no limpio».
- **Guardar claves de proveedores** cifra con DPAPI mediante PowerShell: la primera vez puede tardar ~15 s (hasta 60 s en equipos cargados). Si se supera, el panel lo indica sin dar la clave por guardada.
- **Tutorial:** mientras se crea, simula o borra el proyecto demo, otra acción sobre él responde «El demo está ocupado»; espera a que termine.

## 8. Preguntas rápidas

**¿Puedo editar el código mientras la factory trabaja?** Sí en tu repo original; la factory trabaja en `target\` (un clon) y en una rama aparte. Evita tocar `target\` a mano mientras corre.

**¿Cómo veo qué hizo exactamente un agente?** En `.factory\logs\` hay un log por agente y por tarea (con versión de prompt y modelo en la primera línea), y el log de tests `T-xxx-tests.log`.

**La factory entendió mal mi tarea.** Mira la spec que escribió (`vault\02_Requisitos_y_Consultoria\specs\SPEC-NNN-*.md`): si está mal, el fallo está en cómo se pidió; aclara la tarea y vuelve a lanzarla.

**¿Qué pasa si cierro la ventana a mitad?** Nada grave: el estado queda guardado; al volver a lanzar `run.ps1` reanuda.

**¿Puedo probar un cambio de prompt sin riesgo?** Sí: `regress.ps1` crea un proyecto temporal, ejecuta 3 tareas de referencia con agentes reales y deja un informe; no toca tus proyectos.

## 9. Chuleta de comandos

| Quiero… | Comando |
|---|---|
| Crear un proyecto | `engine\scripts\new-project.ps1 -Name x [-TargetRepo <ruta>]` |
| Procesar tareas | `engine\scripts\run.ps1 -Project x -Max 1` |
| Importar issues (Node/PowerShell) | `engine\scripts\import-issues.ps1 -Project x -Repo owner/repo -Label factory` |
| Ver el panel | `Abrir dashboard.bat` |
| Ver el contexto que reciben los agentes | `engine\scripts\factory.ps1 -Project x -Stage context` |
| Ver el prompt resuelto de un agente | `engine\scripts\factory.ps1 -Project x -Stage prompt -Agent reviewer` |
| Ver el estado de la tarea en curso | `engine\scripts\factory.ps1 -Project x -Stage status` |
| Probar el motor | `powershell -File engine\tests\<suite>.tests.ps1` y `node --test engine\tests\<suite>.test.js`, de una en una (todas: ver README, «Probar el motor») |
| Regresión con agentes reales | `engine\regression\regress.ps1` |

## 10. Datos locales, búsquedas e historial

**Markdown y JSONL siguen siendo la fuente de verdad.** El panel crea un índice derivado por proyecto en `.factory\documents.sqlite` mediante SQLite integrado en Node 24. No sustituye `state.json`, el registro de proyectos ni los escritores PowerShell. No es un servidor ni una solución multiusuario.

El esquema 2 añade metadatos estructurados de tareas/specs, compartiendo las reglas del lector original. Estado, fichas, objetos y trazabilidad consultan esa proyección; la auditoría técnica usa también tareas, fechas y TEC del índice, manteniendo las consultas Git en vivo. En bóvedas compartidas se excluyen tareas de otros proyectos sin ocultar el conocimiento compartido. La migración desde esquema 1 completa los registros que falten sin editar los Markdown. Un documento estructurado demasiado grande causa un error explícito: no se presenta como una cola o trazabilidad vacía.

Las escrituras confirmadas por la API invalidan las cachés después de terminar la respuesta; los cambios externos convergen al reconciliar. Diseño consulta requisitos, specs, TEC y tareas del índice; Desarrollo obtiene la cola indexada y no muestra como propias las tareas en espera de otro proyecto. Los adjuntos, logs, Git, estado del motor y algunos detalles siguen consultándose en archivos; no se ha eliminado toda lectura del sistema de archivos ni se ha paginado el modelo completo de tareas. Un `state.json` dañado produce un aviso también en Desarrollo.

Documentos, búsquedas, backlinks, conversaciones y mensajes se cargan por páginas, con botones para cargar más. Los wikilinks se resuelven contra el índice completo aunque el documento no esté cargado en el árbol. Si un nombre es ambiguo, se indica: no se elige un archivo arbitrariamente. El orden documental es estable mientras no cambien los archivos; si hay altas/bajas durante la paginación, vuelve a actualizar y recorrer las páginas.

La primera consulta indexa la bóveda; después se reconcilian cambios externos al consultar. El intervalo se adapta al coste del escaneo, entre 2 y 60 segundos, para no recorrer continuamente una bóveda grande. **Actualizar índice**, en Documentos, fuerza una reconciliación inmediata y muestra fecha, cambios y archivos demasiado grandes para indexar su contenido. Estos últimos sí aparecen en el listado. La indexación trabaja fuera del hilo HTTP. No se ofrece una capacidad máxima garantizada: depende del disco, los tamaños y el número de proyectos.

Los chats conservan los índices originales de mensajes y propuestas. Las líneas JSONL finales incompletas se reintentan; una línea ya terminada pero inválida genera un error visible, no se descarta silenciosamente. Corrige o recupera el archivo fuente antes de reintentar. No borres el historial para arreglar el índice.

Aplicar una propuesta consulta solo su registro indexado y comprueba que tanto el historial como el documento siguen en la versión revisada. Enviar otro mensaje rechaza un registro final incompleto; si el registro final está completo pero no tiene salto de línea, añade el separador sin fusionarlo con el nuevo. Para preparar el contexto del agente se leen hacia atrás los últimos 13 mensajes de usuario/asistente, no todo el historial; cada registro tiene un límite de 4 MiB.

Si el índice está dañado: detén el panel y los escritores, conserva una copia del proyecto, aparta **solo** `.factory\documents.sqlite` y su posible `-journal`, y abre de nuevo el panel para reconstruirlo. Nunca borres `vault`, JSONL, `state.json`, `budget.json` o los backups para reconstruir una caché. Los errores de versión, bloqueo o permisos se muestran; no se reinician datos silenciosamente.

Una versión anterior del motor puede rechazar un esquema más nuevo. No fuerces el número de esquema: restaura una copia compatible o reconstruye únicamente el índice derivado con la versión elegida, conservando siempre las fuentes. Esto no equivale a un actualizador con rollback automático.

Para una copia nueva del motor existe un paquete offline con manifiesto y comprobación SHA-256, descrito en `GUIA_CONFIGURACION.md`. No incluye proyectos ni credenciales y no sustituye tu instalación actual. Requiere una huella obtenida por un canal de confianza; no equivale a una distribución firmada.

La retirada offline de una copia portable solo elimina archivos de aplicación sin modificar que consten en su manifiesto. Conserva datos, archivos modificados y carpetas, y exige declarar que has detenido los escritores. No borres recursivamente la carpeta instalada para intentar desinstalarla: puede contener tu registro y credenciales.

La actualización offline puede prepararse en una carpeta nueva conservando registro y credenciales y dejando intacta la instalación anterior. No activa versiones ni migra proyectos: consulta `GUIA_CONFIGURACION.md`. Antes de usar el motor nuevo, conserva copias offline de los proyectos externos. Volver al lanzador anterior no revierte cambios posteriores en esos proyectos ni publicaciones.

La regresión local construye el paquete del código real, instala dos copias y abre el dashboard actualizado con un proyecto ficticio externo. Comprueba el registro, la configuración, el editor y el aviso MIT sin lanzar IA. Esta prueba no sustituye instalar en un Windows limpio ni recuperar proyectos modificados por una versión nueva.

La plantilla distribuida está en `template\vault`: incluye `AGENTS.md` y los diez prompts del flujo en `prompts`. Los tres agentes base se distribuyen en `engine\prompts`. Al crear un proyecto nuevo se copia la plantilla; al adoptar una bóveda existente se añaden únicamente los archivos obligatorios que falten, sin sobrescribir instrucciones o prompts personalizados.

### Documentación en bruto, wiki y entregables

Deposita el material del proyecto en `02_Requisitos_y_Consultoria\inputs_cliente`; conserva los originales y añade una fuente nueva para correcciones. Ejecuta `prompts\wiki_compilar.md` para crear o actualizar notas por concepto en `wiki`, con `fuentes`, wikilinks, índice y registro. Los documentos oficiales (propuesta, REQ, specs y TEC) se enlazan, no se duplican en el wiki. Contradicciones y requisitos pendientes van a revisión, no se convierten automáticamente en decisiones aprobadas.

Antes de generar un documento consolidado, revisa fuentes nuevas y versiones posteriores, completa la compilación y resuelve o identifica contradicciones. Que una fuente aparezca en `fuentes` no demuestra que se haya procesado íntegramente ni que su última versión esté incorporada. Solicita el entregable con tema, público, fuentes vigentes, destino y estado de borrador; conserva los documentos existentes. `manual_usuario.md` parte de la bitácora y requisitos completados: incorpora explícitamente wiki, specs y decisiones vigentes si quieres un manual integral.

La skill portable **sube-conocimiento** está en `.github\skills\sube-conocimiento`, incluida en el paquete. Primero conserva la documentación solicitada en la bóveda del proyecto y después transfiere solo una síntesis reutilizable anonimizada a la general. No sustituye compilar el wiki ni autoriza compartir originales confidenciales. Su README explica instalación en Claude/Copilot y uso como instrucciones en ChatGPT; sin acceso autorizado a archivos, ChatGPT solo puede preparar la salida, no guardarla en carpetas locales.

Las tareas enlazadas a issues conservan su URL completa en `issue:`. El motor identifica el cierre con `owner/repo#N`; la publicación abrevia a `#N` solo cuando corresponde al mismo repositorio destino. Así evita cerrar otra issue con igual número. El cierre sucede al integrar en la rama por defecto, no al abrir el PR; el enlace no concede permisos sobre repositorios ajenos. Consulta `GUIA_DISTRIBUCION.md` para CI, trabajo parcial y reapertura explícita.

También ensaya la recuperación ante datos incompatibles simulados: restaura documentos, historial y presupuesto en otro destino y abre esa copia con el motor anterior, conservando el proyecto alterado. Debes seleccionar explícitamente la ruta restaurada y mantener detenidos los escritores; no basta cambiar el lanzador. La actualización rechaza versiones inferiores, y la copia previa comprueba todo el inventario y sus hashes antes de publicarse. No deshace publicaciones ni certifica migraciones de versiones futuras.

La base debe estar en disco local, fuera de carpetas sincronizadas y unidades de red. Se rechazan rutas UNC y enlaces para la base, pero no se garantiza detectar todos los discos mapeados ni proveedores de sincronización. Una bóveda adoptada puede seguir enlazada; su índice no debe sincronizarse. No hay limpieza automática de historiales ni de `.factory\md-backups`: revisa su crecimiento y conserva copias antes de una retención manual.

### Medición reproducible de crecimiento

`node engine\scripts\benchmark-storage.mjs` crea y elimina proyectos temporales sintéticos con 721, 2.500 y 10.000 documentos, más diez registros de chat por documento. No consulta proyectos registrados, Git ni proveedores. También admite cantidades explícitas: `node engine\scripts\benchmark-storage.mjs 721 2500`. Devuelve JSON con latencias, lecturas lógicas de Markdown, memoria del proceso, tamaño de base y respuestas paginadas.

Medición local con Node 24.21.0/Windows x64, documentos de unos 3,8 KB y diez búsquedas por caso, anterior a añadir los metadatos estructurados del esquema 2:

| Documentos | Indexación inicial | Diez escaneos | Diez búsquedas indexadas |
|---|---|---|---|
| 721 | 2,67 s | 3,28 s | 25,68 ms |
| 2.500 | 9,10 s | 17,50 s | 58,17 ms |
| 10.000 | 59,41 s | 47,82 s | 45,64 ms |

El caso mayor incluye 100.000 registros de chat: base de 219,4 MiB y pico de memoria del proceso de 263,1 MiB. Una página de 200 rutas ocupó unos 3,5 KB; una de 40 mensajes, unos 14,7 KB. Reconciliar sin cambios todavía recorrió metadatos y tardó unos 7 s: de ahí el intervalo adaptativo y la actualización manual.

Medición HTTP posterior con el esquema actual: `node engine\scripts\benchmark-http.mjs 10000` crea exclusivamente una fixture temporal (10.000 documentos, 1.000 tareas, 500 specs y 100.000 mensajes), sirve en un puerto libre y cierra servidor/worker al terminar. Verifica paginación sin duplicados, cantidades de objetos, chat acotado y actualización de una edición externa. No toca el registro real ni ejecuta proveedores.

En este equipo, la primera indexación HTTP tardó 50,28 s y reconciliar sin cambios 11,71 s; listar las 10.000 rutas paginadas tardó 488 ms. Las búsquedas calientes tardaron 7,93–38,41 ms; las páginas de chat, 5,93–8,80 ms. La respuesta completa de objetos en esa medición histórica ocupó 590.261 bytes y Diseño 149.215 bytes. Ahora el dashboard solicita páginas de 50 para Specs/Tareas y para cada colección de Diseño; el endpoint legado `/api/objetos?project=…` mantiene la respuesta completa y las cargas completas del panel se reservan para formularios y operaciones masivas. Base de 184.373.248 bytes y RSS muestreado de 196.194.304 bytes, no un pico aislado por worker. Es una prueba sintética con cachés y carga variable del equipo, no una garantía de capacidad ni instalación limpia. El coste de reconciliar metadatos sigue siendo una limitación visible.

Son consultas directas al índice, no latencias HTTP completas ni garantías de capacidad. La caché del sistema y la carga del equipo afectan al resultado. Las lecturas medidas excluyen E/S nativa de SQLite y operaciones de metadatos; cero bytes Markdown no significa cero acceso al disco. La base incluye tanto documentos como historial, no solo el índice textual.

## 11. Límites de llamadas y gasto

Desde **Configuración → Límites de gasto** (o a mano en `factory.psd1` de cada proyecto) fijas los límites siguientes y las vueltas builder ↔ reviewer (`MaxRounds`); **0 los desactiva** y los proyectos existentes mantienen su comportamiento:

```powershell
MaxCallsPerTask = 10
MaxCallsPerProject = 100
MaxCostUSDPerTask = 2
MaxCostUSDPerProject = 20
```

Cada intento real reserva una llamada **antes** de lanzar el proveedor; cuentan reintentos, respaldo, chat y asistentes. Los límites de tarea cubren spec/build/review; chat y asistentes cuentan a nivel de proyecto. Los contadores se conservan en `.factory\budget.json` con bloqueo y copia `.previous`, también al reiniciar. Empiezan con esta funcionalidad; no importan automáticamente el consumo anterior de `usage.jsonl`.

El límite de llamadas es determinista. El monetario impide **nuevas** llamadas cuando se alcanzó el gasto conocido o hay coste desconocido: una llamada ya autorizada puede superar el saldo. No es un límite duro de facturación. Codex/Copilot sin USD, errores sin medición y reservas interrumpidas no se interpretan como gratuitos. El panel distingue USD conocidos de llamadas con coste desconocido; el precio de lista no es tu factura ni tu cuota disponible. No hay consulta automática de tu saldo al proveedor.

Al alcanzar un límite la tarea se pausa por `presupuesto`; el chat deja un mensaje de error. Revisa la configuración y las reservas antes de reanudar. No borres contadores ni restaures `.previous` para eludir el límite: una reserva pendiente puede corresponder a una llamada realmente cobrada. Recuperar un contador dañado requiere reconciliar también los intentos posteriores.

## 12. Copias sin escritores y diagnóstico

La utilidad de copia es **offline**: detén el dashboard, el motor, los agentes y cualquier editor que escriba en el proyecto. `--offline` es tu declaración, no una garantía de que se hayan detectado todos los escritores:

```powershell
node engine\dashboard\project-backup.js inspect "C:\proyectos\mi-proyecto"
node engine\dashboard\project-backup.js backup "C:\proyectos\mi-proyecto" "D:\copias\mi-proyecto-01" --offline
node engine\dashboard\project-backup.js restore "D:\copias\mi-proyecto-01" "C:\proyectos\mi-proyecto-restaurado" --offline
```

`inspect` es de solo lectura y devuelve JSON con compatibilidad, rama, nombres de remotos y hallazgos con acciones seguras; no muestra sus URL ni cambia HEAD, ramas, remotos o punteros. Sale con código 2 si encuentra un bloqueo. Antes de respaldar, la copia ejecuta el mismo preflight y falla antes de escribir ante disposiciones no portables. Detached HEAD y remotos configurados generan avisos: se conservan tal cual en la copia, así que revisa el destino antes de publicar desde una restauración.

El directorio padre del destino debe existir; el destino no puede existir ni quedar dentro del origen. Se verifican tamaños y SHA-256, se conserva configuración, bóveda, historiales y contadores, y se excluye la base derivada para reconstruirla. La bóveda adoptada se copia como documentos independientes. Las rutas de tarea/worktree guardadas en un estado pausado se trasladan cuando pertenecen al proyecto o su bóveda. El proyecto restaurado **no se registra automáticamente**.

Los worktrees normales de la factory (`work\T-…` vinculados a `target\.git\worktrees`) se copian y sus punteros se trasladan al destino nuevo, junto con las rutas del estado pausado. No se ejecuta `git repair` ni se cambian punteros del proyecto original. La copia conserva también los cambios sin confirmar.

**Límites:** `inspect` identifica y explica almacenes Git externos, alternates, worktrees ausentes o externos al proyecto, `core.worktree` explícito, submódulos inicializados/anidados, credenciales en URL, repositorios bare, HEAD inválido y rutas enlazadas; no intenta repararlos. El backup bloquea antes de escribir los layouts no compatibles. No es una restauración universal de cualquier disposición Git: no retires el original mientras no hayas probado la recuperación. Tampoco copia archivos arbitrarios fuera de `vault`, `.factory`, `target`, `work` y `factory.psd1`, ni el registro global o las credenciales del proveedor.

Las copias contienen conocimiento, código, prompts e historial privados: elige un destino protegido y no las envíes a soporte. Para soporte usa **Más → Configuración general → Diagnóstico local**: muestra versión del motor, esquema del índice, versiones/hashes de prompts base, Node y disponibilidad de herramientas, sin ejecutar proveedores ni comprobar login/cuota. Puedes revisar todos sus datos y descargarlos; la descarga no envía nada.

## 13. Revisar una ejecución antes de autorizarla

La consola y el chat consultan la configuración local antes de pedir confirmación de una llamada con coste, publicación, importación de issues o ejecución de tests. La revisión muestra proyecto, rutas de repositorio/bóveda, argumentos, proveedor/modelo por rol, posibles escrituras/commits/fusiones/publicación, límites y valores actuales de `AutoPR`, `AutoMergeBajo` y `PrRemote`. **La revisión no ejecuta agentes ni cambia esos ajustes.** Si cambia `factory.psd1` o la configuración de proveedores entre revisión y arranque, se rechaza el inicio y debes revisar de nuevo.

Configuración, revisión y proceso hijo usan el mismo archivo de proveedores, incluso cuando se configura una ruta alternativa. Las claves personalizadas se protegen con DPAPI de Windows; la migración del legado y sus limitaciones de portabilidad están explicadas en `GUIA_CONFIGURACION.md`. El gasto sin medición USD se muestra como desconocido también en la vista Proveedores, no como una llamada gratuita.

Los proveedores marcados `API directa` consumen la cuenta/facturación API (OpenAI, Anthropic, Gemini o DeepSeek), no la suscripción del CLI. La revisión previa muestra esa modalidad por rol. Sus herramientas se limitan a funciones locales permitidas, sin shell general; tokens y rondas se registran, pero USD queda desconocido. Las pruebas automáticas usan endpoints locales ficticios y no prueban claves ni cuota real.

Una consulta o chat pide solo lectura; un prompt de bóveda sí puede escribir sin un diff previo por archivo. El pipeline puede crear commits y fusionar cambios de riesgo bajo en `target`. Publicar no significa siempre «borrador»: con `AutoMergeBajo` activo, el riesgo bajo puede pedir auto-merge en GitHub. El comando de tests corre con tus permisos y puede tener efectos secundarios. Los permisos traducidos de cada CLI **no son un sandbox del sistema operativo**. Parar una acción no deshace archivos, commits o publicaciones ya realizados.
