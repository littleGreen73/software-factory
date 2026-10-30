# Guía de uso de la Software Factory

> Para el día a día: cómo darle trabajo a la factory, cómo seguirla y qué hacer cuando algo no sale solo. La instalación y la conexión de proyectos están en [GUIA_CONFIGURACION.md](GUIA_CONFIGURACION.md).

## 1. Qué hace y qué no hace

Le das una **tarea** escrita en un fichero; la factory la convierte en código con tres agentes de IA que trabajan uno detrás de otro, y tú solo revisas lo importante:

```
tarea → spec_writer → builder → reviewer → tests → cierre
        (redacta)     (código   (revisa)   (puerta)  (merge o PR)
                       + tests)
```

- **spec_writer** escribe la especificación de la tarea. **builder** programa primero los tests y luego el código, en una rama aparte. **reviewer** comprueba la spec y clasifica el riesgo. Después se ejecutan los tests y se cierra.
- Si el reviewer o los tests ponen pegas, el builder corrige. **Máximo 3 vueltas**; si no se arregla, la tarea se bloquea y decides tú.
- Todo deja rastro: la bitácora del proyecto anota qué se hizo, con qué versión de prompt y con qué modelo.

**Lo que no hace:** no decide qué construir (eso es tu tarea), no toca tu repo original ni hace push (salvo el PR opcional), y no fusiona nada de riesgo alto sin ti.

## 2. Tu rutina diaria (5 pasos)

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
- **Importar de GitHub:** `import-issues.ps1` convierte las issues con la etiqueta `factory` en tareas (ver la guía de configuración).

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

- **Specs** y **Tareas** son tablas con filtros por estado (con su recuento), búsqueda y el interruptor **Agrupar por fase**. Cada tarea lleva su **vía de chevrones**: En cola ▸ Spec ▸ Build ▸ Review ▸ Tests ▸ Cierre ▸ Hecha (verde lo hecho, índigo la etapa actual, rojo si está bloqueada); si la spec de una tarea no está aprobada, la fila dice que espera. En Tareas, encima de la tabla, está la **línea de montaje** de engranajes, ahora con vía de chevrones que se encienden en cadena cuando el trabajo fluye.
- En una **bóveda compartida** solo se ven las tareas del proyecto.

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

**Consola acoplada.** Ya no flota dentro de cada vista: es un **panel fijo en la parte de abajo** (el resto de la vista se encoge para dejarle sitio), que se abre y se cierra con **Consola** en la barra lateral (grupo «Herramientas»), con la ✕ o con `Esc`, y que se abre sola con los botones «Ejecutar en la consola». Funciona igual en todas las vistas y conserva su salida al cambiar de una a otra.

**Publicar en GitHub.** Acción «Publicar en GitHub» de la consola (`publish.ps1`): empuja las ramas `factory/T-xxx` de las tareas hechas por la factory y abre **un PR en borrador por tarea**, apilados (cada uno sobre el anterior si depende de él) y con `Closes #N` si la tarea viene de una issue. Por defecto está en modo **simular** (solo cuenta lo que haría); el modo **publicar** pide confirmación. No fusiona, no fuerza el push, omite las tareas marcadas a mano y las que ya tienen PR, y exige que el remoto sea GitHub.

**Tarjetas plegables** (Diseño, Desarrollo y Estado). Pulsa el título de una tarjeta y se contrae a una sola línea (título y chip de estado); vuelve a pulsarlo y se expande. «Contraer todo» y «Expandir todo» están en la barra de cada vista. Lo que dejas contraído se recuerda por proyecto, vista y título. En las vistas Specs y Tareas lo plegable son las tarjetas de la ficha lateral.

**Barra de actividad y consola** (pestaña Desarrollo). Bajo la línea de montaje, la **barra de actividad** dice qué hace el agente *ahora*: «builder · Editando `test/humo.test.js`», con cronómetro, tarea y vuelta, etapa, herramientas usadas, modelo y **uso de tu cuota** (semanal o de 5 h, en ámbar al 75 % y en rojo al 90 %). Un desplegable guarda las últimas acciones. Si una tarea en curso lleva más de 3 minutos sin novedades, se pone en ámbar («puede estar pensando o atascado»). La **Consola** (panel acoplado abajo, ver más arriba) ofrece una lista cerrada de acciones (ejecutar la factory, estado, contexto, prompt de un agente, tests del proyecto, importar issues), con salida en directo y botón Parar. No es una shell: no se puede escribir un comando libre. La acción **«Ejecutar un prompt de la bóveda»** lanza cualquier `vault/prompts/*.md` (actualizar el STATUS, compilar el wiki, revisar una spec…) con un agente, como el «ejecuta prompts/x.md» de Claude Code, con una indicación opcional («sobre SPEC-004»). Donde el panel decía «ejecuta prompts/…», ahora hay un botón **Ejecutar en la consola** que deja la consola preparada (tú pulsas Ejecutar). Escribe en la bóveda y no corre si hay una tarea en curso; el agente puede leer y escribir ficheros de la bóveda pero no ejecutar comandos, así que lo que necesite de Git (p. ej. verificar commits) tiene que venir en el parte de avance. «Ejecutar la factory» y los prompts piden confirmación porque gastan cuota. Solo corre un trabajo a la vez y cada orden queda en `.factory/console.log`.

**Registrar un parte** (pestaña Estado → **+ Registrar parte**): escribes tus notas, las horas (opcional) y la fase (opcional). El panel crea un fichero **nuevo** en `vault/03_Arquitectura_y_Codigo/partes/` con tus notas, la foto técnica de ese momento y una tabla de cambios propuestos al STATUS. **El panel no edita el STATUS** (la bóveda lo reserva a `status_update.md`): para aplicarlo ejecuta en Claude Code `ejecuta prompts/status_update.md`; el prompt usa los partes sin aplicar, verifica los commits, actualiza el STATUS y marca cada parte con `**Aplicado**: fecha`. Mientras falte esa marca, el panel avisa de que hay partes sin aplicar.

## 7. Costes y límites que conviene saber

- **Cuota:** la factory usa tu suscripción de Claude. Cada tarea consume varias llamadas; muchas tareas seguidas pueden agotarla (queda pausada, no se pierde).
- **Una tarea a la vez por proyecto.** No hay ejecución en paralelo todavía.
- **Sin remoto no hay PR:** el PR automático necesita que el repo tenga remoto de GitHub y que actives `AutoPR` en `factory.psd1`.
- **La máquina importa:** en equipos con antivirus/EDR agresivo lanzar procesos tarda segundos; es normal que una tarea tarde más.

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
| Importar issues | `engine\scripts\import-issues.ps1 -Project x -Repo owner/repo -Label factory` |
| Ver el panel | `Abrir dashboard.bat` |
| Ver el contexto que reciben los agentes | `engine\scripts\factory.ps1 -Project x -Stage context` |
| Ver el prompt resuelto de un agente | `engine\scripts\factory.ps1 -Project x -Stage prompt -Agent reviewer` |
| Ver el estado de la tarea en curso | `engine\scripts\factory.ps1 -Project x -Stage status` |
| Probar el motor | `engine\tests\<suite>.tests.ps1` (de una en una) y `node --test engine\tests\server.test.js engine\tests\estado.test.js engine\tests\contrast.test.js` (el panel) |
| Regresión con agentes reales | `engine\regression\regress.ps1` |
