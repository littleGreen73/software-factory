# 🧭 DEC-01 · Backlog en GitHub Issues

**Estado:** 🟢 Adoptada | **Fecha:** AAAA-MM-DD

> Plantilla: se copia tal cual a cualquier proyecto nuevo. Los datos propios del proyecto van en `BITACORA.md` y en su TEC-01.

---


### 1. Decisión
El backlog técnico de cada proyecto vive en **GitHub Issues**, en un **repo privado** del proyecto. Se genera automáticamente a partir de las tablas de tareas del **TEC-01**. La **BITÁCORA** lo refleja como checklist en la bóveda.

| Opción | Ventajas | Inconvenientes | ¿Elegida? |
| :--- | :--- | :--- | :---: |
| Solo checklist en la BITÁCORA | Sin dependencias, todo en Obsidian | No se enlaza con commits ni ramas; no hay tablero | ❌ |
| **GitHub Issues generadas desde TEC-01** | Las issues se cierran solas con los commits (`Closes #N`), hay milestones con fecha y tablero, y el repo es el mismo que el del código | Hay que mantener la BITÁCORA al día al cerrar issues | ✅ |
| Herramienta externa (Jira, Trello, Notion) | Tableros avanzados | Otra herramienta más, separada del código | ❌ |

### 2. Qué manda si hay diferencias

| Qué | Dónde manda | Regla |
| :--- | :--- | :--- |
| **Qué tareas hay** (alcance, horas, dependencias, criterio de "hecho") | **TEC-01** | Una tarea nueva o cambiada se escribe primero en TEC-01 y después se crea o edita la issue a mano |
| **Estado del día a día** (abierta / cerrada) | **GitHub** | La issue se cierra con el commit o PR que la termina (`Closes #N`) |
| **Registro y visión en Obsidian** | **BITÁCORA** | Al cerrar una issue: marcar `[x]` en el backlog, añadir el hash del commit y una entrada en el Registro |

**Posponer una tarea** (sale del plan sin perderla):
1. **GitHub:** etiqueta `pospuesta`, quitar el milestone y comentar el motivo. La issue sigue abierta.
2. **TEC-01:** sacar la fila de la tabla de su fase a la lista "⏸️ Tareas pospuestas" (fuera de las tablas, para que el script no la lea) y ajustar las horas de la fase y los totales.
3. **Fechas:** recalcular los deadlines y actualizarlos en TEC-01, en los milestones, en la propuesta y en el panel de estado.
4. **BITÁCORA y panel:** marcarla como ⏸️ pospuesta y añadir una entrada en el Registro.

### 3. Convenciones

| Elemento | Convención | Ejemplo |
| :--- | :--- | :--- |
| Repo | Privado, con el nombre del proyecto; se crea vacío | `owner/NombreProyecto` |
| Milestone | Uno por fase: `Fx · Nombre`, con la fecha límite de TEC-01 | `F1 · MVP` · vence 31/01/2027 |
| Etiquetas de área | Las de la columna *Labels* de TEC-01 | `backend`, `frontend`, `infra`, `docs`, `test`… |
| Etiquetas de entorno | Salen de la columna *Entorno* | `env:windows` (🪟) · `env:mac` (🍎) |
| Título de la issue | `[T-xxx] Título de la tarea` | `[T-101] Esqueleto del backend` |
| Cuerpo de la issue | Tarea · fase · horas · requisito · dependencias enlazadas a su issue · entorno · "Hecho cuando…" | Lo genera el script |
| Specs (desde el 29/10/2026) | Columna RF = `SPEC-NNN/FR-xxx, …` → etiqueta `spec:NNN`, y el cuerpo copia esos FR y los SC de la spec. El script **no crea issues** si alguna spec citada no está «Aprobada» | `[T-008] …` con `spec:005` |
| Fase sin fecha | Cabecera `### Fx · Nombre (horas · deadline sin fecha)` → milestone sin vencimiento | Proyecto de ejemplo |
| Numeración | Repo nuevo: T-xxx se crea en orden, así que la 1.ª tarea es #1, la 2.ª #2… | T-116 → #22 |
| Rama | `feat/T-xxx-slug` (o `fix/`, `chore/`) | `feat/T-101-backend-esqueleto` |
| Commit | `tipo(T-xxx): descripción` + `Closes #N` en el commit o PR final | `feat(T-101): esqueleto FastAPI` · `Closes #7` |

### 4. Formato que debe tener el TEC-01
El script solo lee esto. El resto del TEC-01 es libre.

```markdown
### F1 · Nombre de la fase (42 h · deadline 31/01/2027)

| ID | Tarea | Labels | h | Depende | RF | Entorno | Hecho cuando… |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| T-101 | Título | backend, infra | 2.5 | T-003 | RF-01 | 🪟 | Criterio verificable |
```

* Cabecera de fase: `### Fx · Nombre (horas · deadline DD/MM/AAAA)`.
* Tabla de **8 columnas** en ese orden. Si una fila tiene otro número de columnas, el script se detiene y dice cuál.
* Entorno: 🍎 si necesita el Mac; cualquier otro valor se toma como Windows.

### 5. Paso a paso para un proyecto nuevo

**Requisitos previos (una vez por equipo)**
* GitHub CLI con sesión iniciada: `gh auth status` debe mostrar el ámbito `repo`.
* Para el tablero de GitHub Projects, además: `gh auth refresh -s project` (abre el navegador; lo hace el usuario).

**Pasos**
1. **TEC-01 aprobado**, con las tablas en el formato del punto 4.
2. **Crear el repo privado vacío.** Sin `--push`: el código no se sube hasta que se decida.
   ```bash
   gh repo create OWNER/NombreProyecto --private --description "…" --disable-wiki
   ```
3. **Simular** y revisar el resumen: nº de milestones, etiquetas, issues y una issue de ejemplo.
   ```bash
   python -I -X utf8 scripts/backlog_github.py TEC-01-X.md OWNER/NombreProyecto plan --cerradas T-001
   ```
4. **Crear etiquetas y milestones.** Si ya existen, no se duplican.
   ```bash
   python -I -X utf8 scripts/backlog_github.py TEC-01-X.md OWNER/NombreProyecto labels
   python -I -X utf8 scripts/backlog_github.py TEC-01-X.md OWNER/NombreProyecto milestones
   ```
5. **Crear las issues.** Solo funciona con el repo sin issues; si ya tiene alguna, se detiene sin crear nada. `--cerradas` cierra las tareas ya hechas.
   ```bash
   python -I -X utf8 scripts/backlog_github.py TEC-01-X.md OWNER/NombreProyecto issues --cerradas T-001
   ```
6. **Verificar.**
   ```bash
   gh issue list -R OWNER/NombreProyecto --state all --limit 200
   ```
7. **Anotar** en la BITÁCORA (entrada en el Registro) y en el `00_STATUS_CLIENTE.md` (enlace al repo).
8. *(Opcional)* **Tablero:** `gh project create --owner OWNER --title "NombreProyecto"`, y después añadir las issues con `gh project item-add`.

**Notas para Windows**
* Usar siempre `-I -X utf8`: `-I` aísla el script y `-X utf8` evita errores con los emojis 🪟/🍎 en la consola.
* Si Python dice que no encuentra el fichero en una ruta muy larga (límite de 260 caracteres), ejecutarlo desde una ruta más corta.

---

