# Partes de avance

Aquí guarda el panel (pestaña **Estado → + Registrar parte**) cada parte de avance. **Un parte = un fichero nuevo**, nunca se edita desde el panel.

Cada parte contiene:
- **Notas de negocio**: lo que no se deduce del código (reuniones, aprobaciones del cliente, cambios de alcance), escritas por ti.
- **Horas anotadas**: las que has dedicado desde el último parte (opcional) y la fase a la que se imputan.
- **Auditoría técnica (foto automática)**: tareas hechas y horas del TEC por fase, commits de `target/`, ramas sin fusionar e incoherencias. Es la mitad «Git» de la **auditoría dual**.
- **Cambios propuestos al STATUS**: las fases donde lo declarado se desvía de lo real.

## Cómo se aplica al STATUS

El `00_STATUS_CLIENTE.md` solo se modifica con `prompts/status_update.md`. Tras registrar un parte, ejecuta:

```
ejecuta prompts/status_update.md
```

El prompt usa los partes sin aplicar, **verifica** la foto técnica contra los commits, actualiza el STATUS y añade al final de cada parte una línea `**Aplicado**: fecha`. Mientras falte esa línea, el panel avisa de que hay partes sin aplicar.
