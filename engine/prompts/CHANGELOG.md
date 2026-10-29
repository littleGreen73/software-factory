# Versiones de los prompts de los agentes

Cada prompt base lleva su versión en la primera línea (`<!-- prompt-version: X.Y.Z -->`). Sube la versión **siempre** que cambies un prompt y anótalo aquí; después reejecuta la regresión (`engine\regression\regress.ps1`).

Un proyecto puede **añadir** ajustes (nunca quitar reglas) con `vault\prompts\<agente>.override.md`; se anexan al final del prompt base.

## 1.0.0 · 2026-10-29
- Versión inicial de `spec_writer`, `builder` y `reviewer` (con la sección de seguridad contra inyección y el contrato de salida).
