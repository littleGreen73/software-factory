"""Fixture comun de las pruebas de los huecos ASDD (lint de spec, baseline, cobertura EA).

Mismo patron que test_pipeline.py: repositorio Git temporal, boveda sintetica, FakeRouter
sin proveedores reales y prompts/reglas copiados del motor real.
"""

import shutil
import subprocess
import sys
from pathlib import Path

from factory_core.models import Configuration
from factory_core.pipeline import Pipeline
from factory_core.repository import Repository
from factory_core.selection import SPECS, TASKS
from factory_p0.inventory import ROOT

GOOD_SPEC = """# SPEC-002 · Saludo

**Estado**: Borrador

1. **EA-001** (FR-001): **Dado** un nombre vacio, **Cuando** se saluda, **Entonces** devuelve desconocido.

- **FR-001**: Nombre vacio — La app DEBE saludar a desconocido.
"""
BAD_SPEC = """# SPEC-002 · Saludo

- **FR-001**: Nombre vacio — La app DEBE saludar a desconocido [NECESITA ACLARACIÓN: idioma].
"""


class FakeRouter:
    def __init__(self, respond):
        self.respond = respond

    def invoke_validated(self, tools, prompt, invocation, parser):
        return parser(self.respond(tools, prompt, invocation))


def make_pipeline(tmp_path: Path, respond, *, task_text: str, approved_spec: bool = True, **config) -> Pipeline:
    target = tmp_path / "target"
    target.mkdir()
    subprocess.run(["git", "init", "-b", "main", "--quiet", str(target)],
                   check=True, capture_output=True, timeout=120)
    repo = Repository(target)
    repo.git("config", "user.name", "Factory Test")
    repo.git("config", "user.email", "fixture@invalid")
    (target / "source.txt").write_text("before")
    repo.git("add", ".")
    repo.git("-c", "commit.gpgsign=false", "commit", "-m", "fixture")
    project, vault = tmp_path / "project", tmp_path / "vault"
    (vault / TASKS / "pending").mkdir(parents=True)
    (vault / SPECS).mkdir(parents=True)
    (vault / TASKS / "pending" / "T-1-task.md").write_text(task_text, encoding="utf-8")
    if approved_spec:
        (vault / SPECS / "SPEC-1-design.md").write_text(
            "**Estado**: Aprobada\n" + GOOD_SPEC.replace("SPEC-002", "SPEC-001"), encoding="utf-8")
    engine = tmp_path / "engine"
    engine.mkdir()
    shutil.copytree(ROOT / "engine" / "prompts", engine / "prompts")
    shutil.copytree(ROOT / "engine" / "rules", engine / "rules")
    settings = dict(TestCmd=f'"{sys.executable}" -c "assert True"')
    settings.update(config)
    core = Pipeline(engine, project, vault, Configuration(**settings), "0.0.1",
                    target=target, router_factory=lambda role: FakeRouter(respond))
    return core
