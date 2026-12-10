---
title: Software Factory
description: Convierte tareas escritas en un fichero en código revisado y probado, con agentes de IA y revisión humana para lo arriesgado.
---
<div class="hero">
  <span class="pill">Beta local · motor 0.2.0-beta.1 · Windows</span>
  <h1>Software Factory</h1>
  <p class="lead">Convierte tareas escritas en un fichero en código revisado y probado. Tres agentes de IA trabajan uno detrás de otro, todo queda trazado y lo arriesgado espera a que lo revises tú.</p>
  <div class="flow" aria-label="Flujo de una tarea">
    <span>Tarea</span><i>→</i><span>Spec</span><i>→</i><span>Build (TDD)</span><i>→</i><span>Review</span><i>→</i><span>Tests</span><i>→</i><span>Merge o PR</span>
  </div>
</div>

<div class="cards">
  <a class="card" href="GUIA_DE_USO.html"><b>Guía de uso</b><small>El día a día: escribir tareas, seguir la factory en el panel y qué hacer según cómo termine cada una.</small></a>
  <a class="card" href="GUIA_CONFIGURACION.html"><b>Configuración</b><small>Instalar, conectar la IA (Claude, Copilot, Codex o API directa) y conectar proyectos nuevos o con repositorio.</small></a>
  <a class="card" href="GUIA_DISTRIBUCION.html"><b>Distribución y CI</b><small>Issues y PR, GitHub Actions, paquete portable, instalación, actualización y retirada.</small></a>
  <a class="card" href="PENDIENTES.html"><b>Hoja de ruta</b><small>Estado vigente por fases, lo que falta y la migración del motor a Python.</small></a>
  <a class="card" href="README.html"><b>README del repositorio</b><small>Empezar en 5 minutos, organización del código, reglas de la casa y cómo probar el motor.</small></a>
  <a class="card" href="prototipo/"><b>Prototipo del panel</b><small>Maqueta estática del panel con datos de ejemplo. El panel real se abre en local con <code>Abrir dashboard.bat</code>.</small></a>
</div>

## Empezar

Requisitos de la beta: **Windows, PowerShell 5.1, Git y Node.js 24+**. Clona el repositorio y abre `Abrir dashboard.bat`: el tutorial integrado recorre la factory con un proyecto de demostración, sin IA ni cuota. Cuando quieras trabajar con un proyecto propio:

```powershell
claude login                                                   # una vez, si usas Claude
powershell -File engine\scripts\new-project.ps1 -Name mi-proyecto
# deja una tarea en ...\vault\03_Arquitectura_y_Codigo\tasks\pending\
powershell -File engine\scripts\run.ps1 -Project mi-proyecto -Max 1
```

El panel queda en `http://127.0.0.1:5680`. Los pasos completos están en la [guía de configuración](GUIA_CONFIGURACION.html).

## Reglas de la casa

- Máximo 3 vueltas builder ↔ reviewer; si no se arregla, la tarea se bloquea y decides tú.
- Riesgo bajo: merge en el repo de trabajo. Riesgo alto o rutas sensibles: rama o PR en borrador para revisión humana.
- Un secreto en el código bloquea la tarea. Los agentes van acotados: sin push ni merge, sin herramientas web, y el builder y el reviewer sin acceso a la bóveda.
- Si se corta (cuota, sesión, agente colgado), la tarea queda pausada y se reanuda al relanzar `run.ps1`.

## Estado

Beta local y monousuario. Hechas las fases A–H del MVP y F1–F2 de v1.0; quedan pruebas con proveedores reales y decisiones del titular sobre distribución y aspectos legales. El motor en Python avanza en la rama `integracion/python-engine` y sustituirá al de PowerShell cuando alcance la paridad completa. Detalle en la [hoja de ruta](PENDIENTES.html).

Código bajo licencia [MIT](LICENSE.txt). No incluye cuota de IA ni licencia los datos de tus clientes.
