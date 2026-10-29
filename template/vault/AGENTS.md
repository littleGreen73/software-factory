# Bóveda de proyecto · instrucciones para el agente

Plantilla de bóveda para una **Software Factory**. Dos partes:

1. **El flujo del proyecto** (SDD + ODD, ver `README_GUIA_INICIO_RAPIDO.md`): propuesta → REQ → specs → TEC-01 → issues en GitHub → código → entregables.
2. **El wiki del proyecto** (patrón LLM Wiki): `inputs_cliente/` son las fuentes y `wiki/` lo que compilas a partir de ellas.

La bóveda es el **brain** de la factory: los agentes la leen antes de actuar y la actualizan al terminar.

**Idioma:** todo en español.

## Confidencialidad
- Si el proyecto es de cliente, todo está bajo NDA: no copies nada a otras bóvedas, chats o repos ajenos.
- Lo reutilizable sale solo anonimizado por `_para_conocimiento/` (`prompts/lecciones_conocimiento.md`); lo revisa y mueve la persona.

## Estructura y reglas

| Carpeta / fichero | Qué es | Regla |
|---|---|---|
| `02_Requisitos_y_Consultoria/inputs_cliente/` | Material bruto | **No se edita.** Solo se añade |
| `wiki/` | `contexto/`, `reuniones/`, `temas/`, `lecciones/`, `glosario.md` | Se compila con `prompts/wiki_compilar.md` |
| `index.md` · `log.md` | Índice del wiki y registro | Se actualizan en cada compilación |
| `revisar/` | Contradicciones, dudas y tareas bloqueadas | Se resuelven con la persona |
| `archivo/` | Notas sustituidas | Nunca se borra; se mueve con `sustituida_por: [[nota]]` |
| `00_STATUS_CLIENTE.md` | Panel de estado | Solo con `prompts/status_update.md` |
| `02_Requisitos_y_Consultoria/` | REQ, PRINCIPIOS y `specs/` | Nada se implementa sin spec aprobada |
| `03_Arquitectura_y_Codigo/` | TEC-01, `DEC-xx`, BITÁCORA, `tasks/` | Toda decisión deja entrada en `BITACORA.md` |
| `03_Arquitectura_y_Codigo/tasks/pending|done/` | Cola de tareas de la factory | Una tarea = un `.md` (ver `_plantilla.md`) |
| `04_Entregables_y_Cliente/` | Entregables | Con `prompts/manual_usuario.md` |
| `prompts/` | Comandos del flujo y de los agentes | "ejecuta <prompt>" → lee ese fichero y síguelo |

El código vive en el repo del proyecto, no aquí.

## Agentes de la factory
spec_writer → builder → reviewer. Los lanza el motor (`engine/`, con `claude -p`); sus prompts base están **versionados en el motor** (`engine/prompts/`), no aquí. Si este proyecto necesita matizar a un agente, añade `prompts/<agente>.override.md`: se anexa al final del prompt base y **solo puede añadir** reglas, nunca quitar las del motor. Cada agente hace solo su fase y deja rastro (con versión de prompt y modelo) en `BITACORA.md`/`log.md`.

## Wiki: frontmatter obligatorio
```yaml
---
tipo: contexto | reunion | tema | leccion | glosario
fecha: AAAA-MM-DD
fuentes: [02_Requisitos_y_Consultoria/inputs_cliente/x.md]
estado: borrador | revisado
etiquetas: []
---
```
- Una nota por concepto; si existe, se actualiza.
- Todo dato sale de una fuente. Lo que falte va como pregunta en «Dudas».
- El wiki no duplica documentos oficiales: se enlazan (`[[…]]`).
- Nombres de fichero en minúsculas, con guiones y sin tildes.

## Antes de diseñar o decidir
1. Mira `wiki/` y `PRINCIPIOS.md` (si chocan, mandan los principios).
2. Busca en la bóveda general de conocimiento si está añadida a la sesión (solo lectura).
3. Si algo aplica, úsalo y cítalo: "basado en [[nota]]".

## Git
- Git local en la bóveda; push solo si se pide y solo al remoto del proyecto.
- Con Syncthing, `.git` va ignorado y los commits se hacen desde un solo equipo.
- Un commit por operación, mensaje en español.
