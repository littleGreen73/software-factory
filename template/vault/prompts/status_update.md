# Prompt: Actualización de Estado con Auditoría Dual (status_update.md)

Actúa como Director de Proyectos. Actualiza el fichero `00_STATUS_CLIENTE.md` basándote en el parte de avance:
* **Regla de Auditoría Dual:** Si el avance es técnico, verifica los commits recientes de Git. Si es de negocio, actualiza con las notas aportadas.
* Actualiza horas acumuladas y desplaza las barras de progreso visuales (`██████░░░░`).

## Partes de avance del panel (si los hay)

1. Mira `03_Arquitectura_y_Codigo/partes/`: los ficheros `AAAA-MM-DD-parte*.md` que **no** tengan una línea `**Aplicado**:` son partes sin aplicar.
2. Usa sus **notas de negocio** como parte de avance de negocio y sus **horas anotadas** como horas invertidas de su fase.
3. La **foto técnica** del parte es solo una ayuda: **verifícala** contra los commits de `target/` y el TEC antes de fiarte de ella (auditoría dual).
4. Aplica al STATUS los cambios propuestos únicamente si esa verificación los confirma; recalcula barras de progreso y horas.
5. Rellena la tabla «Auditoría dual» del STATUS con la fecha de hoy (fuente, qué se ha comprobado, resultado).
6. En cada parte aplicado añade al final **una línea propia**: `**Aplicado**: DD/MM/AAAA`. Es lo único que se escribe en el parte.
