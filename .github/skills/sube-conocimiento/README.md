# Usar sube-conocimiento

La fuente unica es `SKILL.md` de esta carpeta. No contiene rutas personales, clientes ni credenciales. Usa el mismo archivo en los tres entornos; no mantengas variantes con reglas distintas.

## Claude Code

Copia esta carpeta a `~/.claude/skills/sube-conocimiento/` para uso personal, o a `.claude/skills/sube-conocimiento/` dentro de un proyecto. Reinicia o recarga la sesion si no aparece. Invoca `/sube-conocimiento` o solicita la operacion por nombre, indicando ambas bovedas cuando no esten configuradas.

## GitHub Copilot

La carpeta versionada `.github/skills/sube-conocimiento/` permite descubrimiento en entornos que soportan skills de repositorio. Para uso personal puede copiarse a `~/.copilot/skills/sube-conocimiento/`. La disponibilidad depende del cliente y de su recarga de personalizaciones; no basta escribir el archivo para demostrar que la sesion actual lo ha cargado.

## ChatGPT

ChatGPT no necesariamente reconoce o ejecuta el formato `SKILL.md` como una skill nativa. Adjunta el archivo o pega sus instrucciones en una conversacion o un GPT personalizado y pide `sube-conocimiento`, con los documentos y destinos.

Sin un conector autorizado o herramientas de archivos, ChatGPT solo puede preparar los documentos anonimizados para descarga/copiar: no puede escribir en carpetas locales ni afirmar que los ha subido. No adjuntes documentos confidenciales a un servicio remoto sin autorizacion y condiciones apropiadas; la portabilidad de las instrucciones no autoriza compartir datos.

## Instalacion y actualizaciones

El paquete portable incluye esta carpeta, ademas de los prompts del motor y de la plantilla de boveda. Copia la skill al entorno elegido y revisa conflictos con una version personal antes de reemplazarla. Mantiene documentos completos en el proyecto y solo sintesis reutilizables anonimizadas en conocimiento general.
