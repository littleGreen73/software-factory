"""Paridad de las suites del panel que prueban codigo de navegador compartido.

El panel Python no reescribe la interfaz: sirve los mismos modulos de engine/dashboard que el
servidor Node. Para cada caso se comprueba que (1) el panel Python sirve, sin cambios, todos los
modulos de navegador que usa el caso y todo lo que estos importan, y (2) el caso legacy pasa
contra esos mismos archivos.
"""
import json
import re
import shutil
import subprocess
from functools import cache

import pytest
from fastapi.testclient import TestClient

from factory_api.app import STATIC, create_app
from factory_p0.inventory import ROOT

DASHBOARD = ROOT / "engine" / "dashboard"
TESTS = ROOT / "engine" / "tests"
TOKEN = "0123456789abcdef" * 4

# suite -> modulos de navegador que ejercitan sus casos compartidos
MODULES = {
    "salida.test.js": ["salida.js"],
    "ampliacion.test.js": ["design.js", "documentos.js", "guide.js", "ui.js"],
    "chat.test.js": ["chat-ui.js"],
    "console.test.js": ["consola.js", "ui.js"],
    "contrast.test.js": ["factory.css"],
    "editor-unico.test.js": ["editor.js", "app.js"],
    "methodology.test.js": ["ui.js", "design.js", "nav.js", "objetos.js"],
    "mutation-recovery.test.js": ["ui.js"],
    "nav.test.js": ["nav.js", "md.js", "documentos.js"],
    "plegables.test.js": ["plegables.js", "factory.css"],
    "poll.test.js": ["poll.js"],
    "provconfig.test.js": ["provconfig.js"],
    "proveedores-store.test.js": ["proveedores.js", "provconfig.js"],
    "tutorial.test.js": ["tutorial.js", "tutorial-model.js"],
    "usage.test.js": ["ui.js"],
}

# suite -> casos legacy que solo dependen de codigo de navegador o de plantillas compartidas
CASES = {
    "poll.test.js": [
        "ejecuta cada tarea a su ritmo",
        "no solapa llamadas de una misma tarea",
        "no corre con la pestaña oculta y no deja temporizadores",
        "tarea inactiva no se ejecuta; quitar y tocar",
        "un fallo en la tarea no detiene el bucle",
    ],
    "salida.test.js": [
        "runHTML: fallos, pausa, bloqueo y avisos de cola",
        "runHTML: una tarea a medias aparece «en marcha» y el PR creado enseña su enlace",
        "el texto del usuario se escapa (nada se interpreta como HTML)",
        "estadoHTML y salidaHTML: estado del motor, vacío y acciones sin formato propio",
        "publicar: una fila por tarea, con enlace solo a github.com",
    ],
    "ampliacion.test.js": [
        "Diseño: sin botones «Abrir», título clicable con ruta relativa, selector con estilo y etapas Siguiente/Bloqueada",
        "Wiki: chips a 0 atenuados con «+», chip de dudas abre la pestaña Dudas",
        "visor wiki: frontmatter en chips (fuentes clicables), dudas con resolver y carpeta vacía con «crear»",
        "Documentos y editor: esDuda, salto a línea y enlace con data-linea",
    ],
    "chat.test.js": [
        "new chat sends exactly the conversation and message reviewed before confirmation",
        "chat apply sends the history version shown with the proposal",
        "diff por líneas y la acción de chat no aparece en la lista de la consola",
    ],
    "console.test.js": ["configured tests UI sends explicit confirmation after its reviewed preview"],
    "contrast.test.js": [f"{theme}: {name}" for theme in ("claro", "oscuro") for name in (
        "están todos los tokens", "texto y texto atenuado ≥ 4,5:1 sobre sus fondos",
        "el texto de cada chip de estado ≥ 4,5:1 sobre su tinte",
        "botones y avisos (texto sobre relleno) ≥ 4,5:1",
        "engranajes, anillos y barras ≥ 3:1 sobre la tarjeta y el fondo",
        "el glifo de las insignias (≥ 3:1) se distingue de su relleno")],
    "editor-unico.test.js": [
        "no queda el editor antiguo: sin diálogo, textarea ni Guardar/Cerrar propios",
        "cada data-md (con o sin línea) llega al mismo abridor con el proyecto actual",
        "las notas nuevas del wiki y de Diseño usan el mismo punto de entrada",
        "app.js conecta data-md con la vista Documentos (cierra ficha y panel, activa la pestaña y salta a línea)",
        "abrirDocumento abre una pestaña por documento, la reutiliza y cambia de proyecto si hace falta",
    ],
    "methodology.test.js": [
        "ODD and BDD contracts preserve phase outcomes and single-line FR/SC parsing",
        "discard confirmation: cancel, blank, overlong and declined never authorize writes",
        "Design selector and chips carry phase; object counters and batch scope exclude other phases",
        "planTexto resume el plan masivo con aplicadas, omitidas y huella",
        "hallazgosHTML: resumen, confirmados primero, escape y prompts del reviewer/verificador",
        "paginación de Specs/Tareas: 50 por página, corrige la página fuera de rango y pinta el pie",
        "paginación recibida del servidor conserva totales/filtros y Diseño expone páginas por colección",
    ],
    "mutation-recovery.test.js": [
        "recuperación muestra efectos y envía solo la transacción revisada con confirmación",
        "cancelar revisión no aplica la acción",
        "sin acción pendiente informa sin enviar POST",
        "marca ajena y transacción inválida se rechazan antes de confirmar",
        "conflicto del servidor no se convierte en éxito ni se reintenta a ciegas",
    ],
    "nav.test.js": [
        "destino valida vista, filtro, id y fase",
        "goAttrs escapa y idDeTarea extrae",
        "el tipo de ficha se deriva del identificador y rechaza ids inválidos",
        "wikilinks, frontmatter y esquema",
    ],
    "plegables.test.js": [
        "cards expand after collapsing and retain state across counter changes",
        "keyboard auto-repeat cannot repeatedly collapse and expand a card",
        "main layout and expanded cards use natural height instead of viewport caps",
    ],
    "provconfig.test.js": [
        "provider configuration warns about Gemini unpaid-tier data use",
        "assistant assignment is shown only when the backend supports it",
        "vault prompt assignment requires backend capability without changing Node roles",
    ],
    "proveedores-store.test.js": [
        "provider view labels unmeasured USD instead of presenting it as free",
        "Configuración muestra el formulario de límites con sus valores",
    ],
    "tutorial.test.js": [
        "diagnostic runtime label reflects Python without changing the existing Node display",
        "cada paso explica qué es y qué hacer, y tiene comprobación positiva y negativa",
        "no se avanza sin hacer el paso; evaluar lo marca y recorre todo el tutorial",
        "el demo nunca se guarda como proyecto al que volver; saltar y pausar conservan el progreso",
        "el progreso se guarda acotado y normalizado; el antiguo (v1) solo cuenta como ya ofrecido",
    ],
    "usage.test.js": ["unknown monetary costs are never displayed as free calls"],
}


@pytest.fixture(scope="module")
def panel(tmp_path_factory):
    registry = tmp_path_factory.mktemp("panel") / "projects.json"
    registry.write_text("{}", encoding="utf-8")
    with TestClient(create_app(ROOT / "engine", registry, token=TOKEN),
                    base_url="http://127.0.0.1:5680") as client:
        yield client


def browser_imports(name: str) -> set[str]:
    """Modulos del panel que carga `name` (import estatico o dinamico), de forma transitiva."""
    seen, pending = set(), [name]
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        if current.endswith(".js"):
            text = (DASHBOARD / current).read_text(encoding="utf-8")
            for found in re.findall(r"""(?:from|import)\s*\(?\s*['"]\./([^'"]+)['"]""", text):
                pending.append(found)
    return seen


@cache
def legacy_results(suite: str) -> dict[str, bool]:
    patterns = [f"--test-name-pattern=^{re.escape(name)}$" for name in CASES[suite]]
    completed = subprocess.run(["node", "--test", "--test-reporter=tap", *patterns, suite], cwd=TESTS,
                               capture_output=True, text=True, encoding="utf-8", timeout=300)
    results = {}
    for line in completed.stdout.splitlines():
        match = re.fullmatch(r"(not )?ok \d+ - (.*?)(?: # .*)?", line)
        if match:
            results[match[2].replace("\\#", "#").replace("\\\\", "\\")] = match[1] is None
    return results


def test_every_shared_case_is_a_real_legacy_test():
    for suite, names in CASES.items():
        source = (TESTS / suite).read_text(encoding="utf-8")
        for name in names:
            plain = name.split(": ", 1)[1] if suite == "contrast.test.js" else name
            assert plain in source, (suite, name)


@pytest.mark.parametrize("suite", sorted(MODULES))
def test_python_panel_serves_the_same_browser_modules(panel, suite):
    for module in MODULES[suite]:
        for name in browser_imports(module):
            assert name in STATIC, f"{suite}: el panel Python no sirve {name}"
            response = panel.get(f"/{name}")
            assert response.status_code == 200, name
            assert response.content == (DASHBOARD / name).read_bytes(), name


@pytest.mark.skipif(shutil.which("node") is None, reason="El codigo de navegador compartido se ejecuta con node")
@pytest.mark.parametrize("suite,name", [(s, n) for s, names in CASES.items() for n in names])
def test_shared_browser_case_passes_against_the_served_files(suite, name):
    results = legacy_results(suite)
    assert name in results, f"{suite}: no se ejecuto {name!r}"
    assert results[name], f"{suite}: falla {name!r}"


def test_chat_is_not_a_console_action_in_the_python_panel(panel, tmp_path):
    home = tmp_path / "demo"
    (home / "vault").mkdir(parents=True)
    (home / "factory.psd1").write_text("@{}", encoding="utf-8")
    registry = tmp_path / "projects.json"
    registry.write_text(json.dumps({"demo": str(home)}), encoding="utf-8")
    with TestClient(create_app(ROOT / "engine", registry, token=TOKEN),
                    base_url="http://127.0.0.1:5680") as client:
        response = client.get("/api/console/actions", params=dict(project="demo"),
                              headers={"x-factory-token": TOKEN})
    assert response.status_code == 200, response.text
    identifiers = {action["id"] for action in response.json()["acciones"]}
    assert identifiers and "chat" not in identifiers
