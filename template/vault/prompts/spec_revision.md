# Prompt: Revisión y Aprobación de una Spec (`spec_revision.md`)

Actúa como Analista Funcional y Tech Lead. Revisa la spec indicada por el usuario (`02_Requisitos_y_Consultoria/specs/SPEC-NNN-nombre.md`) contra la plantilla `02_Requisitos_y_Consultoria/SPEC-01_PLANTILLA_ESPECIFICACIONES.md` y los principios del proyecto (`02_Requisitos_y_Consultoria/PRINCIPIOS.md`).

## 1. Revisión (no cambies nada todavía)
Comprueba y lista lo que falte o falle:
- **Cabecera:** título `# SPEC-NNN · Nombre`, fechas, estado, fase, dependencias y **Requisito** (RF del REQ-Fn-NN vinculado o REQ previo; «sin RF» si todavía falta).
- **Por qué:** problema y destinatario, sin soluciones técnicas.
- **Historias:** con prioridad (P1, P2…), prueba independiente y escenarios «Dado/Cuando/Entonces» identificados EA-NNN y vinculados a FR/SC. Verifica estado inicial, acción y resultado observable; incluye errores/casos límite. Cada FR debe estar cubierto. Distingue SC técnicos automatizables de resultados de negocio que necesitan evidencia externa.
- **ODD de la fase:** la spec enlaza el REQ-Fn-NN vigente y explica cómo contribuye a su resultado esperado. No inventes un resultado ni apruebes su cumplimiento por pasar pruebas.
- **Casos límite:** al menos sin datos, primera vez y sin conexión (si aplica).
- **Requisitos (`FR-xxx`):** uno por línea y con título corto (`- **FR-001**: Título corto — La app DEBE …`; el panel lo enseña como «FR-001 · Título corto» y avisa si falta), con DEBE / NO DEBE, comprobables y sin decir el CÓMO (eso va en el TEC-01). Cada uno se tiene que entender solo: viaja copiado en las issues.
- **Criterios de éxito (`SC-xxx`):** uno por línea, medibles y sin tecnología.
- **Principios:** cada uno marcado o justificado.
- **Dudas:** todos los `[NECESITA ACLARACIÓN]`, cada uno como pregunta cerrada con 2–3 opciones y una recomendada.

Entrega la revisión como tabla `Sección · Problema · Propuesta` y la lista de preguntas. Espera las respuestas del usuario.

## 2. Aplicar las respuestas
- Escribe cada respuesta en **Aclaraciones** (`### Sesión DD/MM/AAAA`) y llévala a la sección que cambia; quita su `[NECESITA ACLARACIÓN]`.
- Actualiza **Revisada** con la fecha.

## 3. Aprobar (solo si el usuario lo confirma)
Requisitos: sin `[NECESITA ACLARACIÓN]`, con los principios cumplidos o justificados y escenarios verificables cubriendo los FR. No apruebes escenarios vagos ni omitas un caso relevante para facilitar la implementación.
1. En la spec: **Estado** → `Aprobada (DD/MM/AAAA)`.
2. REQ vinculado (REQ-Fn-NN o REQ previo) · índice de specs: estado ✅ Aprobada y fecha.
3. `00_STATUS_CLIENTE.md` · tabla Specs: columna *Aprobada* ✅ con la fecha.
4. `BITACORA.md`: entrada con las decisiones de la sesión y lo que queda pendiente para el TEC-01.
5. Siguiente paso: planificarla en el TEC-01 con `prompts/tec_arquitectura.md`.
