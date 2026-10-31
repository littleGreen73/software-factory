# SPEC-NNN · [Nombre de la función]

<!--
  Plantilla de spec. Copia este fichero a `02_Requisitos_y_Consultoria/specs/`
  como `SPEC-NNN-nombre.md` (NNN = siguiente número libre) y borra los comentarios.
  Una spec dice QUÉ y POR QUÉ; el CÓMO va en el TEC-01 y en el código.
  Formato que lee `scripts/backlog_github.py` para meter la spec en las issues:
    - título `# SPEC-NNN · Nombre`, línea `**Estado**: …`;
    - cada requisito en UNA línea con título corto: `- **FR-001**: Título corto — La app DEBE …`; cada criterio: `- **SC-001**: …`.
    - el panel muestra «FR-001 · Título corto» y avisa en Diseño de los FR sin título.
  Antes de aprobarla, pásale `prompts/spec_revision.md`.
-->

**Creada**: DD/MM/AAAA · **Revisada**: DD/MM/AAAA
**Estado**: Borrador | Aprobada (DD/MM/AAAA) | Implementada
**Fase**: F0 · [nombre] | F1 · [nombre] | … (elegir una de `00_STATUS_CLIENTE.md`)
**Depende de**: [[[SPEC-NNN-nombre|SPEC-NNN]] o piezas que necesita; «nada» si no hay]
**Requisito**: RF-0X del [[REQ-Fn-NN-tema-Requisitos]] · [o REQ previo; «sin RF» si aún no está definido]
**Origen**: [de dónde sale: reunión, nota de `inputs_cliente/`, idea propia…]

## Por qué

<!-- El problema que resuelve y para quién, en 2–4 frases. Sin soluciones técnicas. -->

**Contribución al resultado de negocio de la fase:** [enlazar el REQ de este incremento y explicar qué resultado esperado habilitan estos FR/SC; no declarar cumplida una métrica aún no evaluada].

## Vocabulario *(si hace falta)*

<!-- Términos de la spec que puedan confundirse con otros de la app. -->

- **[Término]**: [qué significa en esta spec].

## Aclaraciones

<!--
  Lo rellena la revisión con `prompts/spec_revision.md`.
  Una sesión por fecha; cada respuesta se lleva también a la sección que cambia
  (FR, SC, casos límite…) y se quita su [NECESITA ACLARACIÓN].
-->

### Sesión DD/MM/AAAA

- P: [pregunta] → R: [decisión tomada]

## Historias de usuario y pruebas *(obligatorio)*

<!--
  Ordenadas por importancia (P1 la más crítica). Cada historia debe poder
  desarrollarse, probarse y enseñarse sola: si solo se hace la P1, ya aporta valor.
-->

### Historia 1 · [Título breve] (Prioridad: P1)

[La historia en lenguaje llano, desde el punto de vista del usuario.]

**Por qué esta prioridad**: [qué valor aporta y por qué va antes que las demás].

**Prueba independiente**: [cómo se comprueba sola, p. ej. «con un día de prueba con X, abrir Y y comprobar Z»].

**Escenarios de aceptación**:

<!-- Cada escenario recibe un ID EA-NNN único en la spec, cita sus FR/SC y define datos iniciales, acción y resultado verificable. Estos mismos IDs se usan en los tests del builder. -->

1. **EA-001** (FR-001, SC-001): **Dado** [estado inicial], **Cuando** [acción], **Entonces** [resultado observable y umbral verificable].
2. **EA-002** (FR-002): **Dado** [estado inicial de error o límite], **Cuando** [acción], **Entonces** [respuesta esperada sin pérdida de datos].

---

### Historia 2 · [Título breve] (Prioridad: P2)

[La historia en lenguaje llano.]

**Por qué esta prioridad**: [valor y orden].

**Prueba independiente**: [cómo se comprueba sola].

**Escenarios de aceptación**:

1. **EA-003** (FR-003): **Dado** [estado inicial], **Cuando** [acción], **Entonces** [resultado esperado].

---

### Historia 3 · [Título breve] (Prioridad: P3)

[La historia en lenguaje llano.]

**Por qué esta prioridad**: [valor y orden].

**Prueba independiente**: [cómo se comprueba sola].

**Escenarios de aceptación**:

1. **EA-004** (FR-004): **Dado** [estado inicial], **Cuando** [acción], **Entonces** [resultado esperado].

---

[Añade más historias si hacen falta, cada una con su prioridad.]

### Casos límite

Los casos límite relevantes también se expresan como escenarios EA-NNN con Dado/Cuando/Entonces. Cada FR debe tener cobertura de escenarios; un SC de negocio que no puede verificarse con tests requiere un plan de evidencia externa, no un test ficticio.

<!-- Qué pasa en los bordes: sin datos, sin conexión, primera vez, datos que no llegan, errores. -->

- **[Situación]:** [qué hace la app].
- **Sin conexión:** [cómo se comporta].

## Requisitos *(obligatorio)*

### Requisitos funcionales

<!--
  Uno por línea, comprobable, con DEBE / NO DEBE. Lo que aún no esté claro se marca
  [NECESITA ACLARACIÓN: …] y se resuelve en la revisión (`prompts/spec_revision.md`) antes de aprobar.
-->

- **FR-001**: [Título corto] — La app DEBE [capacidad concreta].
- **FR-002**: [Título corto] — La app DEBE [capacidad concreta].
- **FR-003**: [Título corto] — El usuario DEBE poder [interacción clave].
- **FR-004**: [Título corto] — La app DEBE [dato que guarda o regla que aplica].
- **FR-005**: [Título corto] — La app DEBE [comportamiento], [NECESITA ACLARACIÓN: qué falta por decidir].

### Entidades clave *(si la función maneja datos)*

<!-- Qué representa cada dato y sus atributos clave, sin tablas ni tipos. -->

- **[Entidad]**: [qué representa y sus atributos principales].
- **[Entidad]**: [qué representa y con qué se relaciona].

## Criterios de éxito *(obligatorio)*

### Resultados medibles

<!-- Medibles y sin tecnología: tiempos, toques, porcentajes, uso. -->

- **SC-001**: [métrica medible, p. ej. «registrar X cuesta 2 toques o menos»].
- **SC-002**: [métrica medible, p. ej. «la pantalla abre en menos de 1 s»].
- **SC-003**: [métrica de uso, p. ej. «se usa 21 de 28 días»].

## Comprobación contra los principios ([[PRINCIPIOS]])

<!-- Marca cada principio; si alguno no se cumple, justifícalo aquí o no se aprueba. -->

- [ ] I · [Principio I de PRINCIPIOS.md]: [cómo lo cumple la spec].
- [ ] II · [Principio II]: [cómo lo cumple].
- [ ] III · [Principio III]: [cómo lo cumple, o por qué no y qué se hace].
- [ ] [… un punto por principio].

## Supuestos

<!-- Lo que se ha dado por hecho al no estar especificado. -->

- [Supuesto sobre el usuario o el uso].
- [Supuesto sobre el alcance].
- [Dependencia de algo que ya existe].

## Fuera de alcance

[Lo que esta spec NO hace, y en qué spec o fase entra si es el caso.]
