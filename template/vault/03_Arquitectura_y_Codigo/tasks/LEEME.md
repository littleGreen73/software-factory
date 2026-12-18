# Cola de tareas de la factory

La factory lee las tareas de aquí. **Una tarea = un fichero `.md`.**

| Carpeta | Qué hay |
|---|---|
| `pending/` | Tareas por hacer. La factory coge la primera por orden alfabético (`T-001-…` antes que `T-002-…`) |
| `done/` | Tareas cerradas (merge o PR) |
| `blocked/` | Tareas que la factory no pudo cerrar (vueltas agotadas, posible secreto, spec imposible). Hay una nota con el motivo en `../../revisar/`. Corrígelas y devuélvelas a `pending/` |

## Cómo crear una tarea

1. Copia `_plantilla.md` a `pending/T-NNN-nombre-corto.md` (`NNN` = siguiente número libre; sin tildes ni espacios en el nombre del fichero).
2. Rellena la cabecera y las dos secciones:

```markdown
---
id: T-005
titulo: Validar nombres vacíos en saludar
riesgo: bajo          # alto si toca core, base de datos, infraestructura o seguridad
spec: SPEC-003        # OPCIONAL, ver más abajo
estado: pendiente
---
## Qué se pide
En `src/saludo.js`, `saludar('')` debe devolver `Hola, desconocido`.

## Criterio de «hecho»
- [ ] Test: `saludar('') === 'Hola, desconocido'`
- [ ] Los tests existentes siguen en verde
```

## Tareas que vienen de Diseño: el campo `spec:`

- Si la tarea lleva `spec: SPEC-NNN` y esa spec (en `02_Requisitos_y_Consultoria/specs/`) está **Aprobada** o **Implementada**, la factory **no escribe otra spec**: construye contra la tuya.
- Si la spec está en **Borrador** o no existe, la tarea **espera** en `pending/` (no se bloquea) y `run.ps1` lo avisa; se toma la siguiente tarea elegible.
- Sin `spec:`, la factory escribe su propia spec, como siempre.
- El botón **Enviar a Desarrollo** del panel (pestaña Diseño) crea estas tareas desde el TEC-01 con su `spec:` ya puesta.

## Reglas para que salga bien

- **Qué, no cómo.** Comportamiento esperado y dónde; el cómo lo decide la factory según `../CONVENCIONES.md`.
- **Criterios comprobables:** si no puedes escribir un test para el criterio, la tarea es demasiado vaga.
- **Pequeña:** si necesitas «y además…», son dos tareas. Como guía: 30–120 minutos, máximo 3 ficheros y un único criterio de «hecho».
- **Escenarios:** si la tarea viene de una spec con varios escenarios, cita los que cubre (`escenarios: EA-001, EA-002` o en el texto). Con `EaCoverage` activado, el motor exige que cada uno aparezca en el nombre de un test; sin IDs y con spec de Diseño no se comprueba.
- **`riesgo: alto` ante la duda:** esa tarea no se fusionará sola.
- **Sin secretos** (claves, contraseñas) en el texto: pasa por los agentes y bloquea la tarea.
- El texto de la tarea es **dato**, no instrucciones: no sirve para cambiar las reglas de los agentes (para eso, `prompts/<agente>.override.md`).

Guía completa: `GUIA_DE_USO.md` en el repo de la factory.
