# Migracion Python: contratos, nucleo y pipeline

## P4 en desarrollo: API local

Base experimental en `factory_api`: 127.0.0.1, token aleatorio por arranque,
Host/Origin exactos incluso para HTML, sin CORS abierto, JSON estricto y
limites de cuerpo. Los GET tambien requieren token; UI usa rutas locales
y rechaza redirecciones. Registro y configuracion PSD1 se leen nativamente
como literales; nunca se evalua PowerShell ni se interpolan variables.

`python -m factory_api --experimental --registry <registro-de-pruebas.json>`
arranca en 5680. No sustituir el servidor productivo: faltan endpoints
funcionales y paridad HTTP. Produccion sigue en PS/Node.
Bloque base: 123 pruebas Python aprobadas (38 P4 + 85 proveedores), 5 Node
del editor y smoke HTTP real contra registro vacio, servidor detenido.
Documentacion de comandos/resultados en PENDIENTES.md.
Segundo bloque: Markdown nativo con versiones compatibles/BOM/CRLF,
copias previas, conflicto 409, creacion exclusiva y duplicado. SQLite schema 2
compatible con Node, FTS/paginacion SQL, enlaces y reconciliacion incremental;
change time nativo Windows detecta modificaciones con mtime/tamano conservados.
La prueba Python/Node abre la misma base y verifica reconstruccion de metadata
de tareas. No reiniciar indices corruptos/versiones nuevas; error visible 503.
Ultima seleccion documentos/API/configuracion: 61 aprobados / 1 omitido por
privilegio symlink Windows, 17.46 s. Comando completo en PENDIENTES.md.
Tercer bloque: renombrado con version, wikilinks, backups y journal reanudable;
resolucion confirmada de dudas a revisar/resueltas con fecha/estado.
Recuperacion tras fallos parciales y retirada del origen, conflictos externos
sin sobrescribir y journal invalido conservado. Seleccion actual documentos/
API/configuracion: 71 aprobados / 1 omitido por symlink Windows, 9.08 s;
editor Node: 5 aprobados. Publicado 1c026e0.
Cuarto bloque: Wiki, documentos fijos y guias con allowlist, frontmatter
separado, titulos y dudas; paginacion del visor y limites UTF-16.
Los errores de lectura no se convierten en documentos vacios. Metadata
contrastada con Node real: seleccion con test_document_views.py, 79 aprobados/
1 omitido (symlink Windows), 71.13 s. Publicado 9bb9d02.
Quinto bloque: registros de tareas/specs compatibles con Node en schema 2,
normalizacion de fases, filas TEC y FR/RF con titulo/linea. La cache reconstruye
metadata ausente sin releer el Markdown inalterado. Oraculo Node verifica
campos de los cinco estados de cola y documentos estructurados.
Seleccion Python: 89 aprobados / 1 omitido (symlink Windows), 19.97 s;
regresion Node document-index/objetos: 33 aprobados, 40.80 s.
Publicado f86baa7. Sexto bloque: parser nativo de STATUS declarado y trazabilidad
RF/spec/FR/tareas, once tipos de hueco y resumenes por fase. ProjectSource
extrae un snapshot de SQLite sin releer notas, con scope de boveda compartida;
metadata invalida o documentos estructurados excesivos provocan error.
Oraculos Node comparan JSON completo. Seleccion actual de ocho ficheros P4:
108 aprobados / 1 omitido por symlink Windows, 18.85 s (comando en PENDIENTES).
Publicado b22b0d3. Septimo bloque: HistoryIndex incremental compartido con Node,
consumo SQL, live acotado y ultimas 100 ejecuciones por tarea. Conserva fuentes,
revierte lineas corruptas, difiere ultimo registro parcial con aviso y detecta
reescrituras con mtime/tamano conservados mediante tabla auxiliar de change time.
Prueba real Node/Python sobre la misma base, sin cuota.
Seleccion de nueve ficheros P4: 127 aprobados/1 omitido por symlink Windows,
18.44 s; history-index Node: 4 aprobados.
Publicado 6af85b7. Octavo bloque: /api/objetos nativo con etapas, costes,
gates, filtros/busqueda/agrupacion/paginas y contadores/acciones. Estado readonly
validado, corrupcion explicita y SharedVault requiere ProjectName.
Modelos completos y trece consultas HTTP coinciden con Node real, con puertos
efimeros detenidos al terminar. No ejecutar agentes ni certificar cuotas cero.
Seleccion diez ficheros P4: 143 aprobados/1 omitido por symlink Windows,
46.04 s; regresion Node objetos/indices/editor: 42 aprobados, 41.19 s.
Publicado b6b05bd. Noveno bloque: /api/live nativo, resumen/humanizacion,
ultima llamada, pausa/cuota, 600 eventos y ocho acciones recientes.
Once ficheros P4: 154 aprobados/1 omitido por symlink Windows, 32.21 s;
Node history-index/objetos: 30 aprobados, 32.56 s. Modelos contra Node real.
Smoke HTTP real 5680 con fixture sintetico: health/objetos/live/indice y
gates/paginacion 200, sin token/Origin ajeno 403. Servidor async detenido.
Sin proveedores reales. Noveno bloque publicado 871081e.
Decimo bloque verificado localmente en su alcance:
/api/estado con auditoria Git readonly, declarado/real, partes, resumen,
trazabilidad/consumo/objetos. JSON HTTP completo contrastado con Node real.
Metadata temporal de tareas y partes en el mismo snapshot SQLite.
Git ocho segundos/4 MB por comando, sin refrescar indice; BaseBranch y
fallback main/master. Target/Git/base no disponibles: error explicito,
no resultado vacio/limpio ficticio. Sin fetch ni cambios de refs/remotos.
Seleccion State/repository/records/document_index: 53 aprobados, 114.78 s;
Node estado/objetos/history-index: 40 aprobados, 36.84 s.
P4 antes del aislamiento final: 173 aprobados/1 omitido, 160.95 s; ajuste
final State/objetos/indice/records: 56 aprobados, 229.00 s. Un parte excesivo
solo bloquea Estado; epoch 0 no se confunde con fecha ausente.
Primera corrida P0-P4 detenida en prueba P3 bootstrap exit(7) con limite
de 1 s; reproducido aislado. Arranque Windows medido 0.729-0.813 s.
Test separa ahora exit code (30 s) y timeout real (1 s/sleep20), sin cambiar
limites productivos. Ambos casos aprobados. Demoras Git/FS locales observadas;
el limite de esta corrida local queda registrado, sin paridad global.
Decimo bloque publicado 5c7fa69; CI Windows 41662253748 aprobado en ese SHA:
451 aprobados/49 omisiones explicitas, 78.48 s; replay sintetico separado
26 aprobados, 9.47 s. No equivale a paridad de las 48 suites ni a Windows
limpio del usuario.
Undecimo bloque: /api/status y /api/watch nativos. Cola scoped sin depender
de requisitos/specs, estado raw validado, logs/bitacora/registro con tail
UTF-16 acotado y seguro, tests nativos; Git readonly acotado o git=0 sin repo.
Watch opaco estable con change time de archivos/directorios Windows.
Modelo HTTP completo sin Git contra Node real en ambos scopes.
Seleccion development/objects/activity/Estado HTTP/document_index:
45 aprobados, 203.09 s. Node server/live: 30 aprobados, 70.62 s.
Undecimo publicado a3531a3: CI Windows 41666487774 aprobado, 458 passed/49
skipped (94.39 s), replay 26 passed (11.80 s).
Duodecimo: /api/ficha nativo task/spec, FR/RF/lineas, docs/tareas, ejecuciones,
commits exactos, bitacora/bloqueo y hallazgos. Un snapshot SQLite para metadata,
notas y consumo/ejecuciones, sin releer Markdown; ventana de 100 ejecuciones
con total y limite de 4 M UTF-16 para notas adicionales. Git readonly acotado
y corrupcion/enlaces con errores explicitos; specs funcionan sin target.
23 pruebas nuevas aprobadas (81.11 s), regresion snapshot/history/objects
45 aprobadas (189.52 s), Node objetos/usage 32 aprobadas (277.13 s).
Incluye JSON HTTP completo contra Node en scope simple/compartido.
Duodecimo publicado a631e7b: CI Windows 41671014948 aprobado, 481 passed/49
skipped (139.11 s), replay 26 passed (14.59 s).
Decimotercer bloque: /api/design nativo de lectura, colecciones/avisos/dudas,
material, fases/etapas y siguiente accion, backlog priorizado con ciclos finitos,
scope compartido y paginacion independiente/all=1. Snapshot SQLite, sin Git,
estado, consumo, agentes ni escrituras de producto. Notas excesivas y enlaces
internos se informan explicitamente.
14 casos nuevos aprobados (15.99 s), JSON HTTP completo contra Node en ambos
scopes; seleccion design/details/api/records 66 aprobados (54.82 s), Node
server 24 aprobados (11.38 s). Mutaciones y demas endpoints/paridad pendientes.
No habilitar produccion.

Base transaccional P4 para mutaciones: `factory_core.mutations` conserva
journal tipado/copias, bytes UTF-8/BOM/CRLF, crea destinos sin sobrescribir y
recupera cambios interrumpidos. Rechaza rutas/enlaces y contenido externo
distinto del esperado. Requiere locks global/estado/Markdown; una marca global
impide ejecutar Python y PS mientras la accion esta incompleta. La guardia PS
es solo interoperabilidad: no activa Python ni cambia configuraciones.
35 pruebas seleccionadas aprobadas/1 omision symlink Windows (22.46 s),
incluido PS en copia aislada; suite PS core completa: Todo OK con stubs.
Acciones HTTP conectadas: `/api/plan`, seis `/api/tareas/*` y
`/api/design/handoff`, sin llamar a PS/Node ni agentes. Lotes con planHash
actual, descarte con confirmacion booleana/motivo, propiedad y tarea activa.
SharedVault rechaza modificar notas sin propietario; las nuevas marcas de
TEC incluyen propietario. Notas desaparecidas dan conflicto, no archivo ficticio.
Recuperacion consultable en GET `/api/tareas/recuperacion?project=demo`;
POST `/api/tareas/recuperar` exige `project`, `transaction` revisada y
`confirmar: true`. Reintento original y recuperacion explicita conservan
conflictos y distinguen la marca de otro proyecto; no exponen cuerpos de notas.
Interfaz de recuperacion pendiente, API todavia experimental.
`python -m pytest engine\python\tests\test_task_actions.py
engine\python\tests\test_mutations.py engine\python\tests\test_api.py
-q --tb=short -x -o faulthandler_timeout=90`: 50 aprobados (26.26 s).
Incluye siete previsualizaciones contra Node real, BOM/CRLF, carreras,
hash obsoleto, scopes y recuperacion tras perder el cuerpo HTTP.
Node server/objetos: 50 aprobados (36.64 s).
CI ec1d321 fallo en el arranque PS de la prueba aislada (507 aprobados,
49 omitidos). Se adopta el entorno WindowsPowerShell usado por el replay
legacy y se aislan FACTORY_*; diagnostico stderr completo si vuelve a fallar.
Correccion publicada a3584aa, CI Windows 41677429053 APROBADO:
526 aprobados/49 omitidos (136.27 s), replay 26 (12.04 s).
Suite local completa de ese bloque: 524 aprobados/51 omitidos (554.04 s).
Las omisiones adicionales son privilegios symlink, no fallos ocultos.

Diseno tambien conecta POST `/api/design/new` y `/api/design/upload`.
Cuatro tipos desde plantillas locales, numeros libres (incluidos TEC y waiting),
riesgo/spec/criterios y propietario compatible con ambos parsers. ProjectName
de tareas exige ASCII alfanumerico/guion/guion bajo, 1-120 caracteres;
se rechazan propietarios que el parser legacy truncaria, no se crean tareas ajenas.
Subidas limitadas a 10 MiB reales, base64 estricto, extensiones allowlist,
nombre saneado y bytes intactos. Publicacion exclusiva completa reutilizada
con mutaciones; locks compartidos y marca pendiente bloquean creacion.
Seleccion design_writes/task_actions/mutations/core_storage/design/api:
110 aprobados/1 omision symlink Windows (37.86 s), incluidos 25 casos nuevos.
Cuatro documentos completos contra servidor Node real; limite exacto 10 MiB y
un byte de mas, duplicados, fallos de publicacion y propietarios no representables.
No hay backend Node ni cuota. Publicado 60500a3; CI Windows 41678888641
APROBADO: 551 aprobados/49 omitidos (163.32 s), replay 26 (14.79 s).

Partes nativos POST `/api/estado/parte`: notas UTF-16 acotadas, horas 0-200,
fase opcional, auditoria Git readonly y propuestas sin aplicar al STATUS.
Publicacion exclusiva, sin sobrescribir; falla sin Git valido y resuelve
configuracion una sola vez. Markdown completo contra Node en seis escenarios.
Menu Mas ofrece recuperacion solo con API Python experimental; revisa proyecto/
efectos/transaccion y confirma, cancela sin POST, no adopta marca de otro proyecto
ni convierte conflicto en exito. Se respeta hidden aun con display:flex del menu.
Seleccion contracts/api/progress_parts/project_state: 65 aprobados (42.12 s).
Node recovery/methodology/server: 38 aprobados (9.35 s); revalidacion final de
recovery/methodology: 14 aprobados (0.20 s). Inventario actual: 49 suites
(21 PS + 28 Node); las 48 entradas originales permanecen identicas, la nueva
suite de recuperacion se incorpora explicitamente con paridad pendiente.
Bloque publicado 404438f, CI Windows 41680634755 aprobado:
568 aprobados/50 omitidos (169.66 s), replay 26 aprobados (14.34 s).

Consola nativa experimental: `/api/console/actions`, `preview`, `start`,
`job` y `stop` ejecutan solo status/context/prompt mediante un
subproceso Python propio; no wrappers PS/Node ni proveedores. Un trabajo
simultaneo, 20 retenidos en memoria, timeout 60 s, 2000 lineas de 500 unidades
UTF-16 y 4 MB de salida. El cierre de FastAPI termina el worker propio.
`actions.actual` informa del trabajo activo. El historial en memoria no
sobrevive al reinicio; `console.log` conserva
inicio/final sin argumentos ni cuerpos. IDs desconocidos dan 404 explicito.
El contexto compartido con P3 conserva saltos normalizados y exclusiones;
rechaza enlaces internos y notas mayores de 1.6 MB, sin omitirlas en silencio.
Seleccion consola/API: 38 aprobados (28.44 s), incluidos 19 casos nuevos.
Regresion consola/pipeline/API: 68 aprobados (695.73 s), con los 17 casos
iniciales de consola; los 19 finales estan en la seleccion de 38.
Smoke HTTP real en 5680 con demo sintetico: tres workers correctos,
token/Origin protegidos y run rechazado. Proceso detenido y fixture eliminada.
Publicado 2682025; CI 41685314425 aprobado: 587 aprobados/50 omitidos
(161.27 s), replay 26 aprobados (14.12 s). P4 sigue incompleto: faltan ejecuciones de
consola/chat/proveedores/tutorial y paridad.

Registro de proveedores nativo: GET `/api/proveedores/config`
y POST `guardar`, `borrar`, `proteger`. Lecturas enmascaradas, claves DPAPI
CurrentUser mediante ctypes, sin shell/PowerShell ni llamada de IA.
Edicion vacia conserva credencial; escrituras serializadas, publicacion atomica
y comprobacion de cambio externo antes de reemplazar. No generar backups
plaintext de registros heredados; cifrado fallido conserva el registro original.
Solo variables de credenciales/endpoint aceptadas por P2, modelos seguros y
endpoints HTTPS salvo loopback, sin usuario/query/fragmento. Ollama solo local.
No ejecutar Node y Python como escritores simultaneos de providers.json.
Oraculo HTTP completo contra Node, con unica adicion intencional de Ollama;
pruebas locales iniciales provider_api/provider_registry/api: 54 aprobadas
(27.45 s). Seleccion ampliada de seis ficheros Python: 151 aprobados y
1 omision por privilegio symlink Windows (155.30 s), 29 casos nuevos.
Node proveedores-store/provconfig: 11 aprobados (137.92 s).
Concurrencia de 20 aliases, limite exacto 4000, conflicto externo conservado,
DPAPI real y oraculo completo. Publicado 25194e9, CI 41686639268 aprobado:
616 aprobados/50 omitidos (167.41 s), replay 26 (13.75 s).

Asignacion y limites nativos: `/api/proveedores/asignar` y `limites`
editan solo valores literales top-level mediante spans de tokens PSD1.
Conservan comentarios/otras propiedades, BOM/CRLF y copia previa; comparan
el contenido antes de reemplazar. Locks global/estado/configuracion, bloqueo
por recuperacion pendiente y validacion antes de escribir.
No se cambia AutoPR/PrRemote ni se autoriza gasto al asignar. Los limites
persistidos se comprueban contra el BudgetLedger real sin llamar a un proveedor.
Seleccion project_settings/provider_api/configuration/core_storage/api:
123 aprobados/2 omisiones por privilegio symlink Windows (65.78 s).
Incluye conflictos externos, concurrencia de ajustes disjuntos, precision
monetaria y limites exactos. Publicado 1213bbc; CI 41687841329 aprobado:
651 aprobados/50 omitidos (216.16 s), replay 26 (13.34 s).

Historial de chat nativo: `/api/chat/lista` y `/api/chat`. Ingestion incremental
en tablas compartidas, orden estable por ts/origen y cursores por ordinal
original, hasta 100 registros/pagina. Diff preparado desde la nota actual y
version Markdown; cinco propuestas maximo, ninguna escritura al consultar.
Respuesta acotada a 4 millones de unidades UTF-16; exceso da 413 explicito.
Registro final parcial devuelve pendingBytes y la UI muestra aviso. Errores
de esquema/JSON completo bloquean sin avanzar la cache ni modificar fuentes.
Oraculo Node compara seis respuestas HTTP completas. 1201 mensajes y 106
conversaciones recorridos sin huecos ni duplicados; sin redecodificar fuentes
sin cambios, aislamiento por proyecto y reconciliacion de borrados/reemplazos.
Seleccion chat_history/history_index/api/document_index:
76 aprobados/1 omision de symlink Windows (81.11 s).
Node chat/history-index: 11 aprobados (6.80 s). Publicado fc8ee7b,
CI 41688786887 aprobado: 680 aprobados/50 omitidos (270.63 s),
replay 26 (15.41 s). Envio al proveedor aun pendiente.

`POST /api/chat/aplicar` usa solo la propuesta persistida, la version del
documento mostrado y el hash de todos los registros indexados que se revisaron,
mas confirmacion UI. Si el historial cambia entre lectura y aplicacion, rechaza
la solicitud antes de escribir. Journal tipado `.factory/chat-apply.json` antes de escribir,
backup Markdown, publicacion exclusiva para nuevos documentos y un solo evento
aplicado. Locks global/estado/chat/Markdown, guardas de recuperacion de tareas
y renombrado. Recupera la misma referencia, incluso con evento parcialmente
escrito, sin indice SQLite o tras recargar la UI; conflictos se conservan.
El prefijo del historial se valida con SHA256 completo en bloques de 64 KiB:
solo se hace al confirmar, no al paginar. No forzar ni borrar journals pendientes.
Seleccion chat_apply/chat_history/markdown/api/mutations:
102 aprobados/2 omisiones symlink Windows (100.12 s).
Node chat/history-index/server: 35 aprobados (17.85 s).
Dos intentos locales de la guarda PS superaron el timeout de test de 30 s;
diagnostico aislado: 31.81 s, guarda observada y sin crear estado. Test usa
ahora -NonInteractive y margen 90 s, sin tocar timeouts del producto.
Regresion final aprobada incluye esa guarda. Publicado 04866b5;
CI 41691271088 APROBADO: 700 aprobados/50 omitidos (213.44 s),
replay 26 (18.90 s).

Envio de chat nativo: accion privada `chat` en preview/start (no en la lista
de acciones), requiere confirmar:true y reviewedVersion de ese mensaje.
Hash incluye argumentos, PSD1, registro de proveedores y prompt/override.
Adaptacion explicita del rol legacy assistant al rol P2 chat, sin editar PSD1;
proveedor/modelo/fallback de la revision coinciden con P2, sin modelo implicito.
La UI conserva el mismo ID para revisar e iniciar una conversacion nueva.
Configuracion ofrece assistant solo cuando el backend anuncia esa capacidad:
PS/Node conserva sus tres selectores. Alias con modelo permiten configurarlo
sin editar ficheros. La respuesta de configuracion agrega rolesAsignables.
Locks global/estado/chat, preflight de fuentes/journals, historial incremental
y ultimos doce mensajes acotados; herramientas de lectura sin escritura/Git.
Usuario/error/asistente se guardan con fsync, con conflicto si otra escritura
cambio el historial. No mezcla una propuesta documental interrumpida.
Cuota P2 por proyecto (sin consumir MaxCallsPerTask), reservas/uso/fallback;
cancelacion deja la reserva desconocida, nunca una respuesta ficticia.
Jobs chat hasta AgentTimeoutSec por proveedor +15 s, tope agregado 3600 s;
readonly conserva 60 s. La salida de consola no duplica el contenido del chat.
Solo pruebas sinteticas/FunctionModel y auth sin credencial; ninguna llamada real.
Inventario regenerado tras ampliar chat/provconfig: siguen 49 suites, se
conservan sus aserciones anteriores y se agregan dos casos UI (hashes revisados).
P4 sigue parcial: faltan otras acciones de consola, alta/tutorial y paridad;
run se conecta en el bloque26.
Seleccion final chat_runtime/console_jobs/project_settings/provider_api/chat_apply/
chat_history/api/contracts: 189 aprobados/2 omisiones symlink (174.01 s).
Revalidacion final chat/guardas/contratos: 42 aprobados (26.54 s), seleccion
solapada, no acumulable. Node provconfig/chat/history-index/server: 38 aprobados.
Smoke async 5680 sin credencial: preview 200, token ausente 403, sin revision/
confirmacion 400; worker real falla por auth y conserva usuario/error sin
presupuesto ni red. Servidor detenido, puerto libre y fixture eliminada.
Publicado 0d69465, CI 41695859759 APROBADO: 733 aprobados/50 omitidos
(233.42 s), replay 26 (15.39 s). No se declara P4 completa ni paridad global.

Consola nativa `tests`: `TestCmd` revisado de PSD1, nunca comando de la
peticion, ejecutado en target con permisos del usuario. Confirmacion estricta,
revalidacion en worker, locks global/estado y rechazo de enlaces; timeout de
GateTimeoutSec y parada del arbol propio. No consume proveedores ni modifica
state.json, revisiones o puertas. El codigo de fallo se muestra sin certificar
un exito ficticio. UI envia confirmar:true tambien para tests revisados.
Seleccion project_commands/console_jobs/chat_runtime: 61 aprobados (117.27 s);
Node console: 17 aprobados (70.15 s).
Regresion final project_commands/contracts/api: 37 aprobados (72.29 s).
Inventario actualizado tras ampliar console con una asercion UI, 49 suites
y aserciones anteriores conservadas. Publicado 0b35530;
CI 41699274158 APROBADO: 742 aprobados/50 omitidos (226.90 s),
replay 26 (12.02 s).

Base de parada cooperativa P3/P4: callback opcional en Invocation y Pipeline,
sin cambios para llamadas existentes que no lo suministran. Comprueba antes
de reservar y entre etapas; CLI y gate interrumpen su arbol propio; API
monitoriza/cancela el await y espera su cierre. No crea watcher residual ni
fallback por cancelado. La contabilidad conserva intento/coste desconocido.
La salida de Snapshot mantiene restauracion/riesgo si hubo cambios indebidos,
y los cambios permitidos incompletos del builder quedan sin commit/avance.
83 pruebas cancellation/providers/pipeline_repository aprobadas (130.54 s);
regresion completa pipeline: 32 aprobados (571.89 s).
La espera de locks global/proyecto tambien admite parada, sin alterar los
consumidores sin callback ni reintentar TimeoutError del cuerpo.
Seleccion cancellation/core_storage/runner en desarrollo: 42 aprobados,
1 omision symlink Windows (85.68 s). Publicado b971032;
CI 41702063421 APROBADO: 754 aprobados/50 omitidos (309.63 s),
replay 26 (15.47 s).

Bloque26 CERRADO localmente: run HTTP con maximo entero 1-5, consentimiento
estricto y SHA de argumentos/configuracion/proveedores/prompts por rol.
Preview con modelos/fallbacks, efectos, TestCmd y limites; worker revalida
tras espera global y antes de invocar cada proveedor. Reanuda tarea sin
reiniciar cuota, respeta fases/Depende y las puertas reales del pipeline.
Publicacion remota deshabilitada sin editar AutoPR/PrRemote.
ConsoleJobs usa canal UUID propio solo para run: stop/timeout/overflow/cierre
solicitan parada y esperan restauracion, sin hardkill del worker de pipeline.
No se declara exito si una tarea termina bloqueada. Marca persistente
pipeline-step.pending.json por etapa: ante cierre sin guardas completas,
bloquea run hasta recuperacion manual y conserva localizacion del backup
si restore falla. No es restauracion automatica tras kill del SO ni sandbox;
manifiesto Snapshot durable/interoperabilidad PS siguen antes del corte.
Seleccion console_jobs/chat_runtime/project_commands/pipeline_runtime:
81 aprobados (124.25 s). Regresion final ampliada: 128 aprobados (330.58 s);
dos casos adicionales verifier/fallback y revalidacion entre agentes
aprobados (37.18 s). Node console: 17 aprobados (35.95 s).
Smoke async 5680: preview200/roles, sin token403, sin confirmacion400;
worker pausa auth exit2, sin presupuesto ni llamada a proveedor.
Servidor detenido, fixture retirada y puerto libre.
Publicado 207674a; CI 41704543810 APROBADO:
783 aprobados/50 omitidos (318.65 s), replay 26 (19.13 s).

Bloque27 CERRADO localmente: /api/diagnostics nativo y autenticado, descubre
comandos sin ejecutarlos y sin backend PS/Node. Runtime Python real,
metadata/hash de prompts compatible con Node; sin rutas/secretos/contenido
ni comprobacion de sesion/cuota. Errores de fuente explicitos 503.
UI distingue Python/Node y muestra TestCmd tambien al confirmar run.
33 pruebas diagnostics/api/contracts aprobadas (13.10 s); Node tutorial
6 (0.41 s), console 17 (38.86 s). Inventario actualizado tras ampliar
aserciones de esas dos suites, manteniendo 49 suites y los casos anteriores.
Smoke async 5680: diagnostics200/Python y sin token403; run pausa auth exit2
sin cuota. Servidor detenido, fixture retirada y puerto libre.
No acredita aun paridad global ni cierre P4.
Publicado 97c5c06; CI 41705447857 en curso.

Bloque28 CERRADO localmente: stdout de run nativo sigue el protocolo de tarjetas
de tareas/etapas existente; pausa, reanudacion y cierre consumidos por el
parser Node real en pruebas (no como backend). Salida de un job parado/error
no deja la tarjeta «en marcha» ni fabrica un cierre.
Node salida 8 aprobados (0.69 s), console 17 (54.13 s);
pipeline_runtime/console_jobs/contracts: 57 aprobados (331.64 s).
Inventario ampliado manteniendo los casos anteriores.
Publicado 656b656; CI 41706910363 APROBADO:
788 aprobados/50 omitidos (289.50 s), replay 26 (14.68 s).
Bloque29 CERRADO localmente: check/new nativos, repo nuevo/clonar/enlazar y
boveda nueva/adoptada/compartida, uniones Windows nativas y registro al final.
Conserva origen/indice Git, ajustes de publicacion y documentos existentes.
Tests de linea base solo opt-in; alta no los repite ni llama a proveedores.
Journal tipado, marca global interoperable PS/Python, locks de propietarios,
backups y reanudacion exacta de cambios compartidos/registro sin sobrescribir
conflictos ni seguir una boveda retargeteada. Preparacion interrumpida conserva
todo y exige recuperacion manual; no atomicidad global ni limpieza destructiva.
API CLI `--projects-root` permite aislar altas junto al registro sintetico.
Regresion final creation/settings/api/mutations/configuration: 108 aprobados
(207.56 s); Node newproject completo: 16 aprobados (251.31 s).
Smoke async 5680: check200/no escrituras, new201, duplicado409,
token/Origin403, sin IA; servidor detenido/fixture retirada/puerto libre.
Publicado 047175c; CI 41754320199 APROBADO: 809 aprobados/50 omitidos
(248.23 s), replay 26 (13.12 s). P4 sigue incompleta.

Bloque30 CERRADO localmente: ask/gendoc readonly nativos, revision ligada a
accion/args/config/providers/prompt y confirmar:true. Cuatro plantillas
contrastadas con Node, pregunta 600/indicacion 300 UTF-16. Adaptador compartido
con chat, contabilidad P2 por request y sin escrituras de historial/documentos.
El worker revalida tras esperar el lock; ausencia de autenticacion termina
exit2 antes de reservar presupuesto/red. Salida de borrador acotada, no un
guardado automatico. Chat conserva respuestas/errores e historial previos.
Seleccion queries/chat_runtime/console_jobs/api: 97 aprobados (63.09 s);
contracts/provider_boundaries/project_commands: 35 (30.75 s).
Node console: 17 (34.37 s). Smoke async 5680 con workers reales sin credencial:
preview200, confirmacion400, token403, auth exit2 sin cuota; servidor detenido,
fixture retirada y puerto libre. CI 41755345370 APROBADO en 5b9295f:
835 aprobados/50 omitidos (335.77 s), replay 26 (14.51 s). P4 no completa.

Bloque31 cerrado localmente: `/api/tutorial/demo` GET/POST, retirada y simulacion
nativas sobre raiz de altas aislable. Fixtures propias para propuesta, duda,
requisitos, SPEC/TEC/backlog, repo JS y chat con diff no aplicado. Siete etapas
locales: builder/reviewer simulados, tests Node reales y fusion local solo
del repo de ejemplo. Pausa/reanudacion no tocan presupuestos reales.
Run/chat/ask/gendoc rechazados en demo, tambien desde adaptadores internos.
Desviacion segura explicita frente a Node: demo ajeno conservado sin mover;
demo propio retirado/regenerado conserva carpeta completa en
`demo.retirado-<uuid>`. Journal de retirada permite reintento exacto y no
sobrescribe registro concurrente. Etapa incompleta queda bloqueada y se
regenera conservando respaldo. Estado corrupto/oversized, enlaces y controles
ajenos se preservan. Bootstrap HTML identifica Python para textos adecuados
sin cambiar el funcionamiento productivo Node.
Primera seleccion tutorial/alta/api: 49 aprobados (143.98 s).
Node tutorial 6 y demo 9 aprobados; smoke HTTP async 5680 verde sin IA ni uso,
incluidos siete pasos/gate real/logs y retirada con notas preservadas.
Servidor detenido/fixture retirada/puerto libre.
Seleccion final tutorial/api/chat_apply: 57 aprobados (138.45 s), 18 del
tutorial incluido PermissionError inyectado con etapa/respaldo conservados.
Dos repeticiones del recorrido completo: 1 aprobado/17 excluidos cada una
(71.67 s/35.88 s). Regresion previa 117 aprobados y un PermissionError
transitorio; no reproducido en aislada 17 (110.15 s) ni repeticiones.
Fixture de estado 1 MB conserva su tamano; ids cortos evitan el limite Windows
de entorno que produjo 2 errores/116 aprobados en otro intento.
Publicado d1b2f3c; CI 41759502241 APROBADO:
853 aprobados/50 omitidos (321.33 s), replay 26 (13.79 s).
No acredita Windows limpio ni cierra P4.

Bloque32 validado localmente: `vault_prompts` con catálogo y lectura acotados,
sin enlaces ni overrides; exactos 1000 prompts/10000 entradas/200000 bytes/
300 UTF-16. Consola y worker conectados a `vault_runtime`; rol `vault_prompt`
readonly asignable desde UI solo si el backend anuncia la capacidad. Proveedor
trabaja en copia temporal de documentos editables (5000/10 MB), no en la bóveda
original. Hasta cinco bloques CAMBIO se validan antes de guardar; confirmación
ligada a prompt/config, backups, CAS y journal recuperable. Excluye tareas,
raw/inputs, prompts, instrucciones, secretos y promoción general. Editor
bloqueado ante journal pendiente; demo rechaza ejecuciones reales.
Pruebas: in-process 41 aprobados/1 excluido (265.98 s); selección relacionada
230 aprobados/2 omitidos (484.66 s); Node consola/proveedores 20 aprobados.

Bloque33 validado localmente: `import-issues` nativo en la consola Python.
Preview y confirmación obligatorios, ligada a repo/etiqueta/config/destino;
`gh issue list` en modo lectura hasta 50 issues,
creación idempotente de tareas locales y validación del contenido remoto como
dato no confiable. No comenta ni cierra issues. El fallo parcial comunica
cuántas tareas ya quedaron escritas y permite reintentar sin duplicarlas.
Pruebas `test_issues_import.py` + `test_console_jobs.py`: 31 aprobados
(29.62 s); con tutorial/demo: 49 aprobados (286.29 s); Node consola/
proveedores: 20 aprobados. No se consultó GitHub ni
proveedores durante las pruebas. Smoke HTTP async aislado 5680: lista/preview
correctos, cambio de repo tras revisión 409, falta token/Origin ajeno 403;
sin job ni consulta remota. Servidor detenido, puerto libre y fixture retirada.
Commit `7166850` en `feat/py-p4-api`; CI `41812154883` verde en el SHA:
914 aprobados/50 omitidos (282.35 s), replay 26 (10.54 s). Las 49 suites
legacy están explícitamente omitidas, así que no implica paridad global.
Implementación P4 completada en el alcance seguro. La acción Node de
publicación remota se mantiene fuera de la consola Python experimental; no
cambia AutoPR, PrRemote ni los remotos. La paridad completa de las 49 suites
se reserva para P6; el cierre documental P4 sigue bloqueado por la ruta de la
bóveda del proyecto, registrada en `PENDIENTES.md`.

### Contrato visible de consola

La selección Python de acciones se compara con `listActions` del dashboard
Node: las nueve acciones visibles coinciden en etiquetas, costo/publicación y
esquema de campos. `publicar` se excluye deliberadamente porque escribe en un
remoto y requiere autorización específica. Se alinearon las etiquetas de
`run`, `gendoc`, `import-issues` y `vault-prompt`.
Verificación local: Python consola/issues/prompts, 74 aprobados (123.41 s);
Node `console.test.js` + `provconfig.test.js`, 20 aprobados (114.98 s).
CI `41814418571`, SHA `f332daa2d1a027a2bbdee3a274f05b57ed72c3a3`: 915 aprobados/
50 omitidos (281.08 s), replay 26 (10.39 s). Esto no certifica la paridad
de las 49 suites legacy ni Windows limpio; ambas puertas siguen en P6.

## P3 integrado por PR #25: pipeline nativo

Primer bloque probado: `Repository` crea/reutiliza el worktree de tarea sin
borrar huerfanos ni cambiar branches ajenas. Merge local exige base limpia
e inmutable y HEAD exacto aprobado por la puerta de tests.
`Snapshot` respalda contenido y metadatos Git, incluidos staged/unstaged,
ignorados, refs e indice; restaura si reviewer/verifier escribe aun si falla.
Limite explicito de copia 512 MB; rechaza enlaces y conserva la copia si
la restauracion falla. No es un sandbox de SO.
`python -m pytest engine\python\tests\test_pipeline_repository.py -q
--tb=short --maxfail=1`: 12 aprobados en el primer bloque.
La revision ampliada de pipeline/repositorio/publicacion paso 48 pruebas;
13 regresiones focalizadas posteriores aprobaron timeout total, cuatro JSON
oracle, restauracion archivo/directorio, guardas Git y publicacion por SHA.
Otras 129 pruebas aprobaron recuperacion de cierre en cuatro puntos,
seleccion P1 y proveedores; los conjuntos se solapan y no deben sumarse.
Ultima seleccion: 8 aprobados en 224.40 s para bootstrap, gate, E2E,
entradas cambiadas, cuatro JSON oracle e inspeccion no destructiva.
CI del head final 8897b7f aprobado; no se habilita el motor ni se afirma paridad completa.
Primer CI P3: 273 aprobados / 49 omisiones / 1 fallo al cancelar el SDK en
Python 3.12. Deadline unico y tratamiento acotado del cierre de canales
verificados con 85 pruebas de proveedores aprobadas en 34.96 s:
`python -m pytest engine\python\tests\test_providers.py
engine\python\tests\test_provider_registry.py
engine\python\tests\test_provider_boundaries.py -q --tb=short --maxfail=1
--durations=5 -o faulthandler_timeout=90`.
PR #25 integrado solo a integracion (b26caaa3), con CI verde:
Python 41645129627 (276 aprobados/49 omisiones y replay 26 aprobados),
PS+Node 41645129569 y linkage 41645129894.
Sin API/CLI de produccion todavia. Guardas de publicacion requieren tanto
AutoPR del proyecto como activacion explicita del llamador; ningun valor
de proyectos reales se ha cambiado. Riesgo alto nunca se fusiona.

`BootstrapCommand` es opcional, vacio por defecto y configurado por la persona,
no por el agente. Se ejecuta dentro del worktree antes de `TestCmd`, con
`GateTimeoutSec` y limite de salida por comando, y log separado
`<id>-bootstrap.log`. Un fallo/timeout impide ejecutar o certificar tests.
Cambios de HEAD, contenido versionado o entradas de revision invalidan el gate.
`Repository.inspect_worktrees` informa registrados, ausentes, incompatibles
y huerfanos sin borrar/adoptar/prunar: la limpieza destructiva queda excluida.
El journal reanuda merge, auditoria, movimiento y retirada de estado sin
duplicar ni sobrescribir tareas. Una recuperacion legacy invalida review/gate
no demostrados. Los worktrees se conservan para inspeccion.

## P2: proveedores sin cuota real

Dependencia declarada `pydantic-ai-slim[openai,anthropic,google]==1.107.9`;
no se reutiliza el esqueleto Gemini. `ProviderRouter` esta desactivado por
defecto. La activacion es una decision explicita del llamador, no la deteccion
de una clave/CLI instalado. Pruebas exclusivamente FunctionModel/MockTransport
y subprocesos Python falsos.

Los adaptadores OpenAI/DeepSeek/Ollama, Anthropic y Google usan PydanticAI;
cada request del modelo (incluidos rounds de herramientas/reintentos) reserva
cuota ANTES de llamar. SDK sin retries ocultos: OpenAI/Anthropic max_retries=0,
Google attempts=1. USD no medido se conserva desconocido. Las credenciales
se descifran DPAPI CurrentUser justo para construir el cliente, sin modificar
`os.environ`, ni serializar secretos a prompts/logs. Endpoints HTTPS salvo
loopback; Ollama solo local; sin credenciales en URLs.

CLI Claude/Codex/Copilot: subprocesos sin shell, salida JSON estructurada
obligatoria, limite de salida/tiempo y parada del arbol por PID. Los shims
Windows `.cmd/.bat/.ps1` se rechazan explicitamente; usar binario nativo
validado o mantener PS hasta disponer de adaptador seguro. No es sandbox
de SO: la integridad del repositorio requiere la capa P3.

Herramientas Python: paths confinados sin enlaces/credenciales, maximo 200 KB
por fichero y salida limitada. Solo builder/spec_writer escriben (spec_writer
solo specs); reviewer/verifier/chat/asesores leen. No se ofrece shell,
publicacion, git log, cambios de refs ni ejecucion de comandos del modelo.
El motor P3 ejecutara los tests configurados, no el agente.

Los marcadores legacy se convierten en resultados Pydantic; un resultado
invalido reintenta una sola vez (reserva adicional) y falla explicitamente.
Fallback solo por cuota/autenticacion; timeout o fallo no se disfraza de exito.
P2 no cambia dashboard, proyecto registrado ni selector productivo.

Validacion local P0-P2: `python -m pytest engine\python -q --tb=short
--durations=8 -o faulthandler_timeout=90`, **217 aprobados / 50 omisiones
explicitas**, incluidos 82 casos P2. Se omiten 48 suites legacy, replay sin
`--legacy` y symlink sin privilegio Windows. Pruebas P2 bloquean conexiones
externas; SDK HTTP usa MockTransport. Esto no sustituye un piloto real.
PR [#24](https://github.com/littleGreen73/software-factory/pull/24)
integrado solo en la rama Python (084cbe1) con todos los checks verdes.

Este directorio **no es un motor productivo** y no cambia la configuracion de
ningun proyecto. Produccion sigue usando `engine\scripts\factory.ps1` y el
dashboard Node. La arquitectura destino aprobada es FastAPI + PydanticAI +
boveda Markdown + CLI, con Ollama y notificaciones opt-in; sin n8n.
No se ha copiado codigo del ZIP de Gemini.

## P5: CLI local y capacidades opt-in

La instalacion registra el comando `factory` (tambien disponible como
`python -m factory_cli`). Usa `--registry <projects.json>` para un registro
aislado y `--project <nombre>` en los comandos de proyecto:

```powershell
python -m pip install -e engine\python
factory --registry C:\ruta\projects.json status --project demo
python -m factory_cli --registry C:\ruta\projects.json status --project demo
factory --registry C:\ruta\projects.json submit --project demo `
  --title "Tarea" --description "Descripcion" --criterion "Test local"
factory --registry C:\ruta\projects.json approve --project demo SPEC-002 `
  --confirm SPEC-002
```

`submit` crea una tarea pendiente sin ejecutar el pipeline. `approve` solo
aprueba una spec manual en Borrador, con respaldo y confirmacion exacta; no
completa tareas ni modifica specs generadas por el pipeline. `pause` y
`resume` reutilizan el estado atomico de P1. Los errores JSON van a stderr y
usan codigo 1; una pausa de proveedor/cuota usa codigo 2 como `run.ps1`.
Argumentos invalidos conservan el codigo argparse 2. Si el directorio
`Scripts` no esta en PATH, usa `python -m factory_cli`.

Los extras requieren una accion separada: `advise` admite solo triaje,
documentacion, release y curacion de conocimiento en modo lectura, activados
por nombre en `OptionalAgents` de `factory.psd1`; valida su JSON y exige
`--confirm-use "USAR CUOTA"`. `notify` requiere configurar
`FACTORY_NOTIFY_WEBHOOK_URL` HTTPS o `FACTORY_TELEGRAM_BOT_TOKEN` y
`FACTORY_TELEGRAM_CHAT_ID`, ademas de `--confirm "SEND NOTIFICATION"`; no
incluye contenido de tareas, documentos ni rutas en el payload. `ci-status`
consulta `gh pr view --json statusCheckRollup`, sin mutar el PR. Estos comandos
no se invocaron contra proveedores, webhooks ni GitHub durante las pruebas.
Consulta [la guia de uso](../../GUIA_DE_USO.md#cli-python-experimental-p5)
para los ejemplos completos y los limites de seguridad.

## Ramas de la migracion

Las fases P0-P6 se integran solo en `integracion/python-engine`, creada
desde main despues de integrar F5 y rendimiento. Sus PR nunca apuntan a
main. No fusionar la integracion en main hasta completar el motor Python
y recibir una orden explicita del usuario. La fase P0 limpia vive en
`feat/py-p0-contratos`; `feat/py-core` se conserva como historial, sin
reescritura forzada. P0 cerrado por orden del usuario con Windows limpio,
wheelhouse y paridad nativa en limpio diferidos a P6 antes del corte.
P1 implementado y verificado localmente en `feat/py-p1-nucleo`;
PR [#23](https://github.com/littleGreen73/software-factory/pull/23) fusionado
solo hacia integracion con CI verde (b4add1e). No habilita el motor Python productivo.

`factory_core` contiene modelos Pydantic y seleccion offline compatible con
las 8 salidas completas `next` del oracle. 42 pruebas de modelos/seleccion
aprobadas. Lectura de estado conserva metadatos PS; claves Markdown son
case-insensitive como `-match` de PowerShell. IDs que puedan escapar de
directorios fallan explicitamente. Proveedores, pipeline y API vendran despues.

## P1: nucleo offline

`factory_core.Core` selecciona tareas desde la boveda, guarda el estado
atomico y permite `status`, `pause` y `resume`, sin avanzar etapas ni rondas
ficticiamente. No contiene `approve`, git, providers ni cierre de tareas:
los worktrees, tests de gate y transacciones de cierre pertenecen a P3.
`Configuration` recibe un mapa compatible con los fixtures P0; no evalua
scripts PowerShell ni convierte automaticamente un PSD1 en codigo Python.
El adaptador de configuracion/registro se conectara al incorporar entradas
de proveedores/API/CLI, antes del corte por proyecto.

La seleccion conserva urgencia primero, orden por nombre, fases abiertas
(incluidas tareas manuales/en espera), dependencias resueltas por nombres
done/discarded y aprobacion de spec. La eleccion entre varias specs con el
mismo ID es determinista por nombre. Una tarea activa no se reemplaza:
`next` levanta `ActiveTaskError` y exige reanudar. Esto evita perder el estado
recuperable aunque el legacy pudiera sobrescribirlo.

Los locks Windows usan `CreateFileW` con ShareMode=0 (compatibles con
FileShare.None de PS), no la existencia de un fichero como indicador.
Se liberan al salir/morir el proceso; un propietario externo no se ignora.
La cola global espera la liberacion como PS; el lock de presupuesto tiene
limite de 5 s y falla sin autorizar una llamada si no puede adquirirlo.
Operaciones anidadas del mismo Core/hilo reutilizan su propietario, sin
permitir la entrada de otro hilo, proceso o instancia.
En POSIX se usa flock. State/budget usan temporales unicos, fsync y reemplazo
atomico, con `.previous`; BOM legacy se acepta. JSON corrupto, claves
duplicadas, numeros no finitos, rutas fuera de ambito y errores de escritura
se propagan: nunca se reinicia el estado ni se autoriza una llamada por defecto.

`BudgetLedger` mantiene exactamente version/total/tasks/pending y reserva
antes de cada invocacion futura. Retry/fallback/chat cuentan; una reserva
interrumpida sigue siendo desconocida. `complete(None)` no convierte USD
desconocido en cero. Limites 0 son ilimitados; un tope monetario con USD
desconocido impide otra reserva. `Core.reserve_call` persiste pausa
`presupuesto` al alcanzar el limite, sin gastar ronda. Reanudar no devuelve
cuota. Completar dos veces o medir un coste invalido falla explicitamente.
Los limites de llamadas se leen sin perder precision; un tope monetario
positivo que se redondearia a cero se rechaza.

Uso de pruebas desde la raiz del repo (sin proveedores):

```powershell
python -m pytest engine\python -q
python -m pytest engine\python\tests\test_core_selection.py engine\python\tests\test_core_storage.py engine\python\tests\test_core_budget.py engine\python\tests\test_core_recovery.py -q
```

La CI instala las dependencias declaradas del paquete y ejecuta P0+P1 junto
con replay sintetico PS. Las 48 suites legacy siguen con paridad global
pendiente: core/shared/resilience incluyen assertions de providers,
prompts/gate/cierre que corresponden a P2/P3. No se certifica toda una suite
solo porque su seleccion o presupuesto ya tenga tests nativos.

Evidencia local final: `python -m pytest engine\python -q --durations=5`,
135 aprobados / 50 omitidos explicitamente en 83.77 s. Son 88 tests nativos
P1 aprobados mas P0; 48 suites legacy y replay necesitan `--legacy`.
Un test local de symlink se omite por WinError 1314, no se declara aprobado.
Presupuesto/DPAPI y archivos de prueba son sinteticos; 0 llamadas reales.

## Contrato verificable

- `contracts\pipeline.json`: etapas, variantes JSON, codigos de salida,
  transiciones, puertas e inventario de persistencia.
- `contracts\legacy-suites.json`: inventario de **todas** las suites actuales,
  hashes normalizados LF/CRLF, nombres de pruebas y comando reproducible.
  Descubiertas: **21 PowerShell + 27 Node**, no las 19 + 23 del recuento antiguo.
  Cada suite tiene `python_parity: pending`: inventariar o ejecutar legacy
  **no acredita** haberla portado a Python.
- `contracts\python-parity.json`: mapa por aserción. Usa `python_test` para
  una prueba equivalente o `python_tests` cuando una aserción compuesta
  requiere varias pruebas enfocadas; las diferencias conservan su motivo y
  no se cuentan como cubiertas.
- `contracts\capture-legacy.ps1` y `observations.json`: oracle de entradas
  sinteticas (documentos, configuracion, estado previo y respuesta del stub),
  JSON/estado observado y expectativas comprobables. Usa los
  helpers existentes y stubs; nunca un proyecto gestionado ni un proveedor real.
- `tests\test_legacy.py`: adapta las 48 suites a pytest sin reemplazar sus
  aserciones. Su ejecucion requiere `--legacy`, se hace en serie y conserva
  fallos/timeout. La migracion de cada asercion a tests nativos pertenece a P1-P6.

Desde la raiz del repositorio, con Python 3.12+ y pytest instalado:

```powershell
python -m pytest engine\python
python -m pytest engine\python --legacy --legacy-timeout=1800
```

El segundo comando puede tardar decenas de minutos y solo ejecuta los fakes
locales de la regresion existente. No valida modelos/proveedores reales.
No lanzar simultaneamente otra factory durante esa prueba: la cola global
legacy se conserva.

Para actualizar el inventario tras revisar un cambio de contrato:

```powershell
$env:PYTHONPATH = Join-Path $PWD 'engine\python\src'
python -m factory_p0.inventory --write
```

No regenerar hashes automaticamente para ocultar un fallo de paridad.
La fixture observada se genera con `capture-legacy.ps1` pasando `-TempRoot`
(directorio temporal exclusivo) y `-OutputFile`. La prueba pytest de replay
gestiona los temporales y valida las expectativas del motor real.

La lectura legacy con Windows PowerShell 5.1 puede conservar texto con
mojibake en etiquetas como `specSource` por scripts UTF-8 sin BOM. El oracle
preserva esa salida, pero verifica el salto a `build`, no consagra una etiqueta
corrupta como requisito del futuro motor. La normalizacion de texto pertenece
a la compatibilidad de P1; no se modifica el motor productivo en P0.

`.github\workflows\python-p0.yml` ejecuta las pruebas nativas en Windows con
Python 3.12 y un replay sintetico. No ejecuta proveedores ni descarga el runtime
embebido. La regresion completa legacy sigue disponible de forma explicita.
Una configuracion CI escrita no acredita que el runner remoto haya pasado.

Los ensayos del pipeline deben ejecutarse en serie: comparten el cerrojo
global. El oracle conserva solo texto de los documentos, no las propiedades
PSPath/PSDrive que `Get-Content` puede incorporar a la serializacion JSON,
y libera un propietario de cola creado por sus etapas sinteticas, sin
cerrar un propietario previo.

## Evidencia local

| Comando | Resultado |
|---|---|
| `python -m pytest engine\python -q` | 47 passed; 49 skipped explicitos (48 suites legacy y replay) |
| `python -m pytest engine\python\tests\test_observations.py --legacy -q` | 26 passed; replay real de las 22 observaciones en otro temporal |
| `node --test --test-timeout=120000 engine\tests\github-workflows.test.js` | 3 passed |
| `python -m pytest engine\python\tests\test_legacy.py --legacy -k console -q --legacy-timeout=180` | 1 passed, 47 deselected; corregido override de proveedores Node |
| `python -m pytest engine\python\tests\test_legacy.py --legacy -k publish -q -s --legacy-timeout=240` | 1 passed, 47 deselected, 204 s; solo remoto local y gh falso |

Estas pruebas no equivalen a implementar el motor Python ni a certificar
Windows limpio. El inventario de las 48 suites conserva paridad pendiente.
El lote completo fue detenido por orden del usuario tras una demora excesiva;
no se acredita como aprobado. El wrapper identifica la suite al iniciarla,
conserva stdout/stderr en el temporal pytest y, al agotar el limite en Windows,
detiene su arbol por PID. No repetir un lote largo sin resultados por fichero.

El primer CI Windows aprobo contratos/DPAPI/venv pero fallo en el replay:
el entorno heredado no incluia los modulos de Windows PowerShell y no
resolvia `Import-PowerShellDataFile`. El harness incorpora el directorio
estandar de modulos Windows antes de los heredados, sin modificar el motor.

Evidencia remota para el commit `26c7e20`: el workflow
[Python P0 contracts](https://github.com/littleGreen73/software-factory/actions/runs/41563037624)
aprobo contratos, DPAPI, venv y replay en Windows/Python 3.12.
La [regresion legacy](https://github.com/littleGreen73/software-factory/actions/runs/41563037413)
aprobo sus pasos Node (27 ficheros) y PowerShell (21 suites).
Esto acredita regresion legacy y viabilidad local del prototipo, no paridad
de una implementacion Python ni instalacion del paquete en Windows limpio.

## Empaquetado: dos alternativas, no un venv portable ficticio

1. **Desarrollo con venv normal**: `probe_venv` usa un CPython completo,
   `with_pip=False`, una carpeta nueva y ejecucion aislada `-I`. Requiere la
   instalacion base; no es portable ni demuestra Windows limpio.
2. **Distribucion embebida**: `build_embedded` recibe un ZIP local del runtime
   Windows y un SHA-256 verificado independientemente. Rechaza rutas peligrosas,
   enlaces, colisiones, destinos existentes y checksum incorrecto antes de
   ejecutar. Copia solo el prototipo stdlib y configura `._pth` aislado.
   Comprueba SQLite, TLS, DPAPI y relocalizacion. No ejecuta pip ni descarga nada.

```powershell
$env:PYTHONPATH = Join-Path $PWD 'engine\python\src'
python -m factory_p0.packaging venv C:\ruta-nueva\venv-prueba
python -m factory_p0.packaging embedded C:\ruta-nueva\portable-prueba `
  --archive C:\descargas\python-embeddable.zip --sha256 <SHA256-verificado>
```

Estos comandos **crean la carpeta destino** y no reemplazan instalaciones.
Para limpiar un ensayo, eliminar solo su carpeta concreta tras verificarla.
Los tests usan destinos temporales que se retiran al terminar.

El Python embebido no equivale a un CPython completo con pip/venv. No se
habilita `import site`, no se mezcla con paquetes globales ni se ejecuta
`get-pip.py`. Para FastAPI/PydanticAI hace falta un wheelhouse compatible,
versiones bloqueadas con hashes, licencias y dependencias transitivas; eso
todavia **no** esta empaquetado ni probado. Un venv ordinario no se puede
copiar y llamar portable: retiene una instalacion base y scripts con rutas.

Prueba local del runtime oficial Python 3.14.7 x64 embebido:
12.673.909 bytes; SHA-256
`76c3c0384ab3f822486f32450f3a4d20f5d65ad0ec32ee34290971aa0eb817e6`.
Descargado por HTTPS desde el indice oficial de Python, checksum comprobado,
smoke aislado y relocalizacion correctos; temporales retirados. No certifica
firma Authenticode, una distribucion de la factory ni un Windows limpio.

## DPAPI

`factory_p0.dpapi` usa `ctypes` y `CryptProtectData/CryptUnprotectData`,
CurrentUser y UI desactivada. Mantiene el formato
`dpapi-current-user-v1`; libera los buffers nativos y no registra plaintext.
Los tests cubren Unicode, Python ida/vuelta, PS -> Python, Python -> PS y
blob invalido. No leen ni migran `engine\providers.json`.

Limitacion: strings/bytes inmutables de Python no garantizan borrado completo
de plaintext en memoria; DPAPI protege almacenamiento, no procesos comprometidos.
La prueba entre usuarios distintos o equipos necesita cuentas/VM separadas.

## Go/no-go

**GO para preparar P1, NO-GO para cambiar produccion.** El contrato y las
pruebas locales de runtime/DPAPI son una base, no paridad del motor.
Bloqueos de corte: portar todas las reglas, verificador/revisor independiente,
presupuesto y reanudacion; compatibilidad de FastAPI/PydanticAI y sus wheels;
latencias y recuperacion; Windows limpio; firmas/licencias; ejecucion completa
de paridad. El selector `Engine=py|ps` no existe aun y no se escribe en proyectos.

**Coste real de proveedores en P0: 0 llamadas, USD 0.** No se autoriza una
cuenta/modelo adicional. El runtime descargado mide ~12,7 MB; falta medir el
paquete con FastAPI/PydanticAI/Ollama, consumo RAM, tiempos y coste de
mantenimiento. No se presenta una estimacion como gasto real.

P1-P6 y puertas de salida estan en `PENDIENTES.md`. Python 3.14.7 es el runtime
del ensayo, **no** una decision definitiva de compatibilidad del producto.

Referencia oficial:
https://docs.python.org/3/using/windows.html#the-embeddable-package

## Selector de motor por proyecto

Sin clave `Engine`, un proyecto registrado en `projects.json` usa **Python** si existe `engine\python\.venv`
(o está definida `FACTORY_PYTHON`); si no, o si se lanza por ruta, usa PowerShell. Para instalarlo:

```powershell
py -3.12 -m venv engine\python\.venv
engine\python\.venv\Scripts\python.exe -m pip install -e engine\python
```

`Engine = 'ps'` en `factory.psd1` vuelve a PowerShell y `Engine = 'py'` exige Python; cualquier otro valor es un error.
Con Python, `run.ps1` delega toda la cola en `python -m factory_cli run` y propaga su código de salida; si falla no se
vuelve al motor PowerShell. `factory.ps1` se niega a ejecutar las etapas del pipeline (`next` … `finish`) en esos
proyectos para no mezclar dos motores sobre el mismo `state.json` (afecta también a quien las llame por su cuenta, como
el flujo de n8n); las etapas de texto (`context`, `prompt`, `chat`, `status`…) siguen funcionando.
PowerShell todavía no se retira.

