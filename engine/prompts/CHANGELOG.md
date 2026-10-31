# Versiones de los prompts de los agentes

Cada prompt base lleva su versión en la primera línea (`<!-- prompt-version: X.Y.Z -->`). Sube la versión **siempre** que cambies un prompt y anótalo aquí; después reejecuta la regresión (`engine\regression\regress.ps1`).

Un proyecto puede **añadir** ajustes (nunca quitar reglas) con `vault\prompts\<agente>.override.md`; se anexan al final del prompt base.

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
