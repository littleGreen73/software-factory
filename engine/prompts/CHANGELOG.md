# Versiones de los prompts de los agentes

Cada prompt base lleva su versión en la primera línea (`<!-- prompt-version: X.Y.Z -->`) o en el frontmatter `model`/`version` de los asesores opcionales. Sube la versión **siempre** que cambies un prompt y anótalo aquí; después reejecuta los contratos locales. La regresión IA (`engine\regression\regress.ps1`) requiere autorización de cuota.

Un proyecto puede **añadir** ajustes (nunca quitar reglas) con `vault\prompts\<agente>.override.md`; se anexan al final del prompt base.

## Spec writer 1.1.0 · Builder 1.3.0 · 2026-11-03 (huecos ASDD)
- Spec writer: si recibe `=== FALLOS DE LA SPEC (lint del motor) ===` corrige la misma spec en el sitio y repite su ruta en `SPEC:`; la spec debe pasar el lint determinista (`engine\rules\spec-lint.json`: título, FR con título y DEBE, EA con Dado/Cuando/Entonces, FR cubiertos, sin `[NECESITA ACLARACIÓN]` ni marcadores de plantilla). Lo activa `SpecLint = 'avisar'|'bloquear'` (por defecto `'no'`).
- Builder: cada EA de su alcance debe aparecer literalmente (`EA-NNN`) en el nombre de su test; el motor lo comprueba antes del reviewer con `EaCoverage = 'avisar'|'bloquear'` (por defecto `'no'`).
- Los dos: línea opcional `DUDAS: …` que el motor guarda en `state.dudas` (no cambia el contrato de salida).
- Tests sin cuota: `engine\tests\spec-lint.tests.ps1`, `ea-coverage.tests.ps1`, `huecos-etapas.tests.ps1` y sus equivalentes Python. **Pendiente:** regresión IA (`engine\regression\regress.ps1`) con autorización de cuota.

## Triaje / Documentation / Release manager / Knowledge curator 1.0.0 · 2026-11-02
- Cuatro asesores opt-in con frontmatter `model`/`version`, rol, entradas, JSON de salida y limites. Para estos prompts la version viene del frontmatter; `model` documenta el modelo base, mientras `Models`, `Model` y los proveedores del proyecto conservan precedencia en ejecucion.
- `triaje` recomienda Tier 0-3 sin modificar riesgo, prioridades ni puertas. `documentation` propone texto interno/externo con fuentes. `release_manager` recomienda SemVer/RC y bloqueos, nunca publica. `knowledge_curator` complementa fase F con lecciones y propuestas anonimizadas locales; la promocion sigue siendo humana.
- `OptionalAgents = @()` y etapa explicita `assist`: solo lectura, validacion estricta y reintento de contrato; salida no aplicada. Reutiliza cuota, proveedores y contexto actuales; no modifica el pipeline.
- Contratos y cableado con stubs: `engine\tests\optional-agents.tests.ps1`. Sin llamadas reales; regresion IA no ejecutada.

## Builder 1.2.0 · Reviewer 1.1.2 · 2026-10-31
- Builder: declara `FICHEROS: <rutas>` (la lista de `git diff --no-renames --name-only <base>...HEAD`, origen y destino en renombrados) antes de `RESULTADO`. Puerta del motor **diff_matches_claims** (idea adaptada de [disler/super-simple-software-factory](https://github.com/disler/super-simple-software-factory), texto propio): si lo declarado no coincide con el diff real (fichero sin commit, cambio sin declarar, sin línea `FICHEROS`), la tarea vuelve al builder con un hallazgo del motor; agotadas las vueltas, se bloquea. Desactivable con `DiffMatchesClaims = $false`.
- Reviewer: la sección «Independencia» indica que no puede modificar el repositorio. El motor fotografía rama, HEAD, referencias, índice y contenido del worktree (incluidos no versionados e ignorados) antes del reviewer/verifier; compara después, restaura la fotografía previa y bloquea con riesgo alto si detecta cambios.
- Tests: `engine\tests\review-integrity.tests.ps1`. Sin cuota real.

## Reviewer 1.1.1 · 2026-10-31
- Independencia del revisor (idea de Foreman): el motor entrega al reviewer (y al verifier) solo la tarea, la spec aprobada, el contexto del proyecto, el **diff real** generado por el motor (`MaxDiffChars`, 40 000 por defecto) y el estado de los tests según el motor. Nunca la salida, el razonamiento, el resumen, el feedback ni los mensajes de commit del builder: se retira `git log` de sus herramientas.
- El prompt deja de suponer «tests en verde» (la puerta de tests va después) y añade la sección «Independencia».
- Test: `engine\tests\reviewer-independence.tests.ps1` (marca única del builder que no debe aparecer en el prompt capturado). Sin cuota real.

## Reviewer 1.1.0 · Verifier 1.0.0 · 2026-11-01
- Reviewer: pasadas ordenadas (alcance → escenarios/tests → corrección → seguridad) y una línea `HALLAZGO: severidad | confianza | ubicación | defecto | evidencia | arreglo` por defecto; por debajo de 80 % de confianza se marca `[pregunta]` y no bloquea. Mantiene `VEREDICTO`/`RIESGO`.
- El motor deduplica los hallazgos y decide el veredicto por los `blocker` con confianza ≥ 80 y evidencia; sin líneas `HALLAZGO` (formato antiguo) se respeta el `VEREDICTO`.
- Nuevo `verifier` (opcional, `VerifyFindings = $true`): parte de «el hallazgo es falso» y responde `H<n>: CONFIRMADO|REFUTADO`; termina con `VERIFICACION: HECHA`. Sin respuesta clara, se confirma.
- Idea adaptada de ericrisco/rsc-harness (MIT); texto propio. Validado con stubs (`engine\tests\findings.tests.ps1`); la regresión con agentes reales NO se ejecuta sin autorización de cuota.

## Builder 1.1.0 · 2026-10-31
- Escenarios Dado/Cuando/Entonces trazables EA/FR/SC → tests con herramientas existentes antes de implementar; evidencia rojo/verde y cobertura de casos límite.
- Distingue comportamiento ya cubierto, fallos de infraestructura y métricas de negocio externas; no fabrica tests o rojos.
- Plantillas REQ/spec y prompts de análisis/revisión documentan ODD por incremento y BDD. Spec writer/reviewer mantienen 1.0.0.
- Validación mediante fixtures y tests locales; la regresión con agentes reales NO se ejecuta sin autorización de cuota.

## 1.0.0 · 2026-10-29
- Versión inicial de `spec_writer`, `builder` y `reviewer` (con la sección de seguridad contra inyección y el contrato de salida).
