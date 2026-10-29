# Prompt: Compilar el wiki del proyecto (`wiki_compilar.md`)

Actúa como documentalista del proyecto. Procesa el material de `02_Requisitos_y_Consultoria/inputs_cliente/` que aún no aparezca en `fuentes` de ninguna nota de `wiki/` y compílalo siguiendo las reglas de `AGENTS.md`:

1. Por cada input nuevo, crea o actualiza las notas que toque:
   - `wiki/reuniones/`: una nota por reunión (asistentes por rol, temas, acuerdos, pendientes).
   - `wiki/contexto/`: el negocio, sus procesos, sistemas actuales, roles y restricciones.
   - `wiki/temas/`: un tema del dominio por nota, con lo que se va sabiendo de él.
   - `wiki/glosario.md`: términos propios del proyecto.
2. **No dupliques** los documentos oficiales: si algo ya está en la propuesta, el REQ, una spec, el TEC-01 o una DEC, enlázalo (`[[REQ-01…]]`, `[[SPEC-NNN-…]]`) en vez de copiarlo.
3. Si un input contradice una nota o un documento oficial, no elijas: apúntalo en `revisar/`.
4. Si de un input sale algo que debería ser requisito o spec, apúntalo en la sección «Pendiente de pasar a REQ/spec» de la nota.
5. Actualiza `index.md` y añade una línea a `log.md` (fecha, inputs procesados, notas creadas y actualizadas).
6. Commit: `wiki: compilación <fecha>`.
