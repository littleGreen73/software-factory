# 🚀 Guía de Inicio Rápido: Sistema de Consultoría y Desarrollo SDD + ODD + IA Local

¡Hola! Esta guía definitiva detalla cómo funciona nuestro ecosistema integrado para gestionar clientes, requisitos de consultoría y desarrollo técnico de manera totalmente ordenada, estructurada y automatizada.

---

## 📂 1. Estructura de la Carpeta Raíz del Cliente (Plantilla Maestra)
Cuando arranques un nuevo proyecto, duplica esta carpeta y renómbrala con el nombre del proyecto:

```text
📁 [Nombre_Proyecto] /
├── AGENTS.md                                       <-- Reglas para Claude Code y Codex (CLAUDE.md lo importa)
├── CLAUDE.md
├── index.md                                        <-- Índice del wiki del proyecto
├── log.md                                          <-- Registro de compilaciones del wiki
├── 📁 wiki/                                        <-- Conocimiento del proyecto, compilado desde inputs
│   ├── 📁 contexto/                                <-- Negocio, procesos, sistemas, roles
│   ├── 📁 reuniones/                               <-- Una nota por reunión
│   ├── 📁 temas/                                   <-- Un tema del dominio por nota
│   ├── 📁 lecciones/                               <-- Lo aprendido por fase
│   └── glosario.md
├── 📁 revisar/                                     <-- Contradicciones y dudas para revisar
├── 📁 archivo/                                     <-- Notas sustituidas (nunca se borran)
├── 📁 _para_conocimiento/                          <-- Lecciones anonimizadas para el cerebro general
├── 📁 prompts/                                     <-- Biblioteca de Prompts / Comandos Maestros
│   ├── prompt_inicio_cliente.md
│   ├── prompt_actualizar_estado.md
│   ├── prop_inicial.md
│   ├── req_analisis.md
│   ├── tec_arquitectura.md
│   ├── spec_revision.md                           <-- Revisa y aprueba una spec
│   ├── status_update.md
│   ├── manual_usuario.md
│   ├── wiki_compilar.md                           <-- inputs → wiki
│   └── lecciones_conocimiento.md                  <-- Lecciones de fase → _para_conocimiento
├── 📁 01_Comercial_y_Propuestas/                   <-- Preventa (en proyectos personales se puede borrar)
│   └── PLANTILLA_PROPUESTA_COMERCIAL.md
├── 📁 02_Requisitos_y_Consultoria/
│   ├── 📁 inputs_cliente/                          <-- Material bruto: el raw/ de la bóveda (no se edita)
│   │   └── README_ASSETS.md
│   ├── 📁 specs/                                   <-- Una spec por función: SPEC-NNN-nombre.md
│   │   └── LEEME.md
│   ├── PRINCIPIOS.md                               <-- Reglas que toda spec y todo plan cumplen
│   ├── REQ-F1-01_PLANTILLA_REQUISITOS.md           <-- Documentos oficiales de negocio
│   └── SPEC-01_PLANTILLA_ESPECIFICACIONES.md       <-- Plantilla de spec
├── 📁 03_Arquitectura_y_Codigo/                    <-- Arquitectura, decisiones y scripts (el código va en GitHub)
│   ├── 📁 scripts/
│   │   └── backlog_github.py                      <-- TEC-01 → issues de GitHub
│   ├── DEC-01-Backlog-en-GitHub.md                 <-- Decisión y convenciones del backlog
│   └── BITACORA.md
├── 📁 04_Entregables_y_Cliente/                    <-- Manuales de usuario y entregables finales
│   └── GUIA_DE_USO_CLIENTE.md
└── 00_STATUS_CLIENTE.md                            <-- Panel de Control Principal (Fases y Deadlines)
```

> Sirve para **proyectos de cliente y personales**. Indica el tipo en `00_STATUS_CLIENTE.md`. En los personales, `01_Comercial_y_Propuestas/` y el régimen de soporte del STATUS se pueden borrar.

---

#### 🗺️ 2. El Paso a Paso del Flujo de Trabajo (En Cadena)
##### Paso 1: Kickoff y Propuesta Inicial
1. Mantén la reunión de toma de contacto con el cliente.
2. Deposita todo el material bruto (audios transcritos, notas, Excels) en la carpeta `02_Requisitos_y_Consultoria/inputs_cliente/`.
3. Ejecuta el prompt `prompts/prop_inicial.md` (o `prompt_inicio_cliente.md`) para generar automáticamente el fichero `00_STATUS_CLIENTE.md` inicial con el desglose de fases y plazos.

##### Paso 1b: Wiki del proyecto (cada vez que entre material nuevo)
* Ejecuta `prompts/wiki_compilar.md`: compila lo nuevo de `inputs_cliente/` en `wiki/` (reuniones, contexto, temas, glosario) y actualiza `index.md` y `log.md`.
* El wiki es la memoria del proyecto: lo que se sabe y se habla. **No duplica** la propuesta, el REQ, las specs ni el TEC-01: los enlaza.
* Antes de diseñar o decidir, el agente consulta también la bóveda general `conocimiento` (ver `AGENTS.md`).

##### Paso 2: Requisitos de Negocio (Enfoque ODD)
* Utiliza el prompt `prompts/req_analisis.md` procesando los inputs de la carpeta anterior para redactar el documento oficial de requisitos funcionales y el dolor principal del cliente.

##### Paso 2b: Specs en la bóveda
El repo de GitHub solo guarda el **código** y su **README**. El detalle funcional de cada función vive en la bóveda, como spec:

1. **Crear la spec.** Por cada RF del REQ que lo necesite, copia `02_Requisitos_y_Consultoria/SPEC-01_PLANTILLA_ESPECIFICACIONES.md` a `02_Requisitos_y_Consultoria/specs/SPEC-NNN-nombre.md` y rellénala (a mano o con la IA). La spec anota su RF en **Requisito** y se comprueba contra [[PRINCIPIOS]].
2. **Revisar y aprobar** con `prompts/spec_revision.md`: dudas resueltas en **Aclaraciones**, estado «Aprobada» con fecha y REQ, STATUS y BITÁCORA al día. Nada se planifica ni se implementa sin spec aprobada.
3. **Planificar** en el TEC-01 (Paso 3): un apartado por spec con el CÓMO y tareas con `RF` = `SPEC-NNN/FR-xxx`.
4. **Crear las issues** con `scripts/backlog_github.py` ([[DEC-01-Backlog-en-GitHub]]): cada issue lleva la etiqueta `spec:NNN` y copia los `FR` y `SC` de la spec, porque la IA que programa (Codex, Copilot) ve el repo y las issues, no la bóveda.
5. **Programar** en ramas `feat/T-xxx-slug`, cerrando cada issue con `Closes #N`.

| Qué | Dónde vive |
| :--- | :--- |
| Código, README e instrucciones cortas para la IA (`AGENTS.md`) | Repo de GitHub |
| Issues (con los `FR` y `SC` de su spec) | GitHub Issues |
| Negocio (ODD), RF e índice de specs | Bóveda · REQ |
| Specs y principios | Bóveda · `02_Requisitos_y_Consultoria/specs/` y `PRINCIPIOS.md` |
| Arquitectura, el CÓMO de cada spec y tareas | Bóveda · `TEC-01` |
| Estado por spec | Bóveda · `00_STATUS_CLIENTE.md` (tabla Specs) |
| Decisiones y registro | Bóveda · `BITACORA.md` |
| Lo que se sabe del proyecto (reuniones, contexto, glosario) | Bóveda · `wiki/` |
| Lecciones reutilizables, anonimizadas | Bóveda · `_para_conocimiento/` → bóveda `conocimiento` (lo mueve Luis Miguel) |

##### Paso 3: Traducción Técnica y Arquitectura
* Toma el REQ y las specs aprobadas y ejecuta el prompt `prompts/tec_arquitectura.md` para redactar el TEC-01 (arquitectura y tareas). Después, `scripts/backlog_github.py` convierte las tareas en issues ([[DEC-01-Backlog-en-GitHub]]).

##### Paso 4: Desarrollo Técnico e IA Local (Ollama)
* Programa por especificaciones utilizando modelos locales en tu Mac Mini (vía **Ollama** en `http://localhost:11434`) sin salir de tu máquina.

##### Paso 5: Actualización de Estado (El Comando Diario)
* Utiliza el prompt `prompts/status_update.md` o `prompt_actualizar_estado.md` con auditoría dual (commits de Git + notas de negocio) para mover las barras de progreso del `00_STATUS_CLIENTE.md`.

##### Paso 6: Generación de Entregables
* Ejecuta el prompt `prompts/manual_usuario.md` para compilar la bitácora técnica en un manual de usuario limpio y listo en `04_Entregables_y_Cliente/GUIA_DE_USO_CLIENTE.md`.

##### Paso 7: Cierre de fase y lecciones
* Ejecuta `prompts/lecciones_conocimiento.md`: deja lo aprendido en `wiki/lecciones/` y las versiones anonimizadas en `_para_conocimiento/`. Revísalas y llévalas tú a `conocimiento/raw/inbox/`.

---

#### 🧠 3. El Ciclo del Conocimiento (wiki del proyecto y cerebro general)

Dos prompts se encargan del conocimiento: uno lo **mete** en el wiki del proyecto y otro lo **saca**, anonimizado, hacia la bóveda general `conocimiento`.

##### 3.1 `prompts/wiki_compilar.md` · meter lo nuevo en el wiki
**Cuándo:** cada vez que entra material nuevo en `inputs_cliente/` (tras una reunión, un Excel del cliente, tus notas).
**Cómo:** al agente, *"ejecuta prompts/wiki_compilar.md"*.

Qué hace:
1. Busca en `inputs_cliente/` lo que aún no está en el wiki.
2. Lo reparte por notas:
   | Carpeta | Qué guarda |
   | :--- | :--- |
   | `wiki/reuniones/` | Una nota por reunión: asistentes por rol, acuerdos y pendientes |
   | `wiki/contexto/` | Cómo funciona el negocio: procesos, sistemas actuales, restricciones |
   | `wiki/temas/` | Un tema del dominio por nota (p. ej. «facturación», «inventario») |
   | `wiki/glosario.md` | Las palabras propias del proyecto |
3. **No copia** la propuesta, el REQ, las specs ni el TEC-01: los enlaza (`[[REQ-01…]]`, `[[SPEC-NNN-…]]`).
4. Si algo contradice lo que ya había, lo deja en `revisar/` sin decidir por su cuenta.
5. Si detecta algo que debería ser requisito, lo marca como «Pendiente de pasar a REQ/spec».
6. Actualiza `index.md` y `log.md` y hace commit.

**Para qué sirve:** meses después preguntas «¿qué dijo el cliente sobre X?» y la respuesta está en el wiki, con la reunión de la que sale.

##### 3.2 `prompts/lecciones_conocimiento.md` · sacar lo reutilizable
**Cuándo:** al cerrar cada fase (o cuando quieras hacer balance).
**Cómo:** al agente, *"ejecuta prompts/lecciones_conocimiento.md"*.

Qué hace:
1. Repasa la `BITACORA.md`, las `DEC-xx`, el TEC-01 y el wiki de la fase.
2. Escribe en `wiki/lecciones/AAAA-MM-DD-fase-N.md` qué se hizo, por qué, qué se descartó y qué funcionó. Esta nota es **del proyecto** y lleva todo el detalle.
3. Saca una **versión anonimizada** de lo reutilizable a `_para_conocimiento/`: sin nombre del cliente, personas, marcas internas ni cifras; solo el patrón (una arquitectura, una decisión técnica, una herramienta evaluada, un error y su solución, un prompt que funcionó).
4. **No toca** la bóveda `conocimiento`.

**Tu parte (el filtro del NDA):** revisa `_para_conocimiento/`, quita o corrige lo que identifique al cliente y mueve lo aprobado a `conocimiento/raw/inbox/`. La siguiente compilación del cerebro general lo pasa a su wiki.

##### 3.3 El ciclo completo
```text
Material del cliente ──► wiki_compilar ──► wiki/ del proyecto
                                              │
Cierre de fase ──► lecciones_conocimiento ──► wiki/lecciones/ + _para_conocimiento/
                                              │  (revisas y mueves tú)
                                              ▼
                               conocimiento/raw/inbox/ ──► wiki de conocimiento
                                              │
Próximo proyecto ◄── el agente consulta conocimiento antes de diseñar (TEC-01, DEC)
```

| Momento | Prompt | Resultado |
| :--- | :--- | :--- |
| Entra material nuevo | `wiki_compilar.md` | Wiki del proyecto al día |
| Antes del TEC-01 o de una DEC | (automático, por `AGENTS.md`) | Reutiliza lo que ya hay en `conocimiento` |
| Se cierra una fase | `lecciones_conocimiento.md` | Lecciones del proyecto + propuestas anonimizadas |
| Tras revisar `_para_conocimiento/` | (tú) | Lo aprobado entra en `conocimiento` |
