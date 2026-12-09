"""Paridad de newproject.test.js: comprobacion en seco del alta, wiki y rutas de una boveda adoptada."""
import json
import os
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from factory_api import project_creation as creation
from factory_api.app import create_app
from factory_core.directory_links import directory_link
from factory_p0.inventory import ROOT

pytestmark = pytest.mark.usefixtures("no_external_network")
TOKEN = "abcdef01" * 8


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t", "-c",
                    "commit.gpgsign=false", *args], check=True, capture_output=True, timeout=60)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class Setup:
    def __init__(self, tmp):
        self.tmp = tmp
        root = tmp / "factory"
        self.engine = root / "engine"
        self.engine.mkdir(parents=True)
        shutil.copytree(ROOT / "template", root / "template")
        for name in ("vault-required.json", "VERSION", "package.json"):
            shutil.copy2(ROOT / "engine" / name, self.engine / name)
        self.registry = self.engine / "projects.json"
        self.registry.write_text("{}", encoding="utf-8")
        self.projects = tmp / "factory-projects"
        self.repo = tmp / "repo-hodie"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        write(self.repo / "package.json", "{}")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        self.vault = tmp / "boveda-hodie"
        write(self.vault / "03_Arquitectura_y_Codigo" / "CONVENCIONES.md", "# Convenciones propias de Hodie\n")
        write(self.vault / "wiki" / "glosario.md", "# Glosario de Hodie\n")
        write(self.vault / "wiki" / "temas" / "pagos.md", "# Pagos\nTexto sobre pagos.\n")
        write(self.vault / "index.md", "# Índice de Hodie\n")
        self.client = TestClient(create_app(self.engine, self.registry, token=TOKEN, projects_root=self.projects),
                                 base_url="http://127.0.0.1:5680", headers={"x-factory-token": TOKEN})

    def register(self, **entries):
        self.registry.write_text(json.dumps({k: str(v) for k, v in entries.items()}), encoding="utf-8")

    def check(self, **body):
        response = self.client.post("/api/projects/check", json=dict(name="hodie") | body)
        assert response.status_code == 200, response.text
        return response.json()

    def get(self, url):
        response = self.client.get(url)
        return response.status_code, response.json()


def level(result, identifier):
    return next((c["nivel"] for c in result["checks"] if c["id"] == identifier), None)


@pytest.fixture
def s(tmp_path):
    setup = Setup(tmp_path)
    with setup.client:
        yield setup


def test_name_invalid_free_and_repeated(s):
    assert level(s.check(name="mi proyecto"), "nombre") == "bad"
    assert level(s.check(name="hodie"), "nombre") == "ok"
    s.register(hodie=s.tmp / "hodie")
    assert level(s.check(name="hodie"), "nombre") == "bad"


def test_all_new_empty_repo_and_template_vault_without_errors(s):
    result = s.check(name="nuevo")
    assert result["ok"] is True
    assert any(re.search("Repo vacío", p) for p in result["plan"])
    assert any("plantilla" in p for p in result["plan"])


def test_valid_local_repo_base_branch_and_npm_without_package_json(s):
    ok = s.check(repo=str(s.repo), repoMode="clonar")
    assert level(ok, "repo") == "ok" and level(ok, "rama") == "ok"
    assert level(s.check(repo=str(s.repo), baseBranch="develop"), "rama") == "bad"
    empty = s.tmp / "sin-pkg"
    empty.mkdir()
    git(empty, "init", "-q", "-b", "main")
    git(empty, "commit", "-q", "--allow-empty", "-m", "x")
    assert level(s.check(repo=str(empty)), "tests") == "warn"


def test_repo_rejects_non_repo_missing_path_git_options_and_dangerous_transports(s):
    no_repo = s.tmp / "carpeta"
    no_repo.mkdir()
    assert level(s.check(name="a", repo=str(no_repo)), "repo") == "bad"
    assert level(s.check(name="a", repo=str(s.tmp / "no-existe")), "repo") == "bad"
    assert level(s.check(name="a", repo="--upload-pack=calc"), "repo") == "bad"
    assert level(s.check(name="a", repo="ext::sh -c calc"), "repo") == "bad"
    assert level(s.check(name="a", repo="https://x.invalid/r.git", repoMode="enlazar"), "repo") == "bad"


def test_existing_vault_is_adopted_and_only_missing_items_are_listed(s):
    result = s.check(vault=str(s.vault))
    assert level(result, "boveda") == "ok"
    assert level(result, "estructura") == "warn"
    detail = next(c["detalle"] for c in result["checks"] if c["id"] == "estructura")
    assert "03_Arquitectura_y_Codigo/tasks/pending/" in detail
    assert "CONVENCIONES.md" not in detail, "la que ya existe no se vuelve a crear"
    assert "wiki/glosario.md" not in detail
    assert level(s.check(name="a", vault=str(s.tmp / "no-existe")), "boveda") == "bad"


def test_lessons_prompt_proposes_local_knowledge_and_leaves_promotion_to_the_person(s):
    prompt = (ROOT / "template" / "vault" / "prompts" / "lecciones_conocimiento.md").read_text(encoding="utf-8")
    assert "prompts/lecciones_conocimiento.md" in creation.requirements(s.engine)["files"]
    assert re.search(r"wiki/lecciones/AAAA-MM-DD-fase-N\.md", prompt)
    assert re.search(r"_para_conocimiento/AAAA-MM-DD-tema\.md", prompt)
    assert "No muevas nada a la bóveda de conocimiento" in prompt
    assert "Luis Miguel revisa" in prompt


def test_test_command_with_single_quote_or_newline_is_rejected(s):
    assert level(s.check(name="a", testCmd="npm test'; calc"), "tests") == "bad"
    assert level(s.check(name="a", testCmd="npm test\ncalc"), "tests") == "bad"


def test_wiki_index_glossary_topics_and_unknown_group(s):
    home = s.tmp / "wproj"
    home.mkdir()
    write(home / "factory.psd1", "@{}\n")  # Python exige la configuracion de un proyecto registrado
    directory_link(home / "vault", s.vault)
    s.register(w=home)
    assert "Índice de Hodie" in s.get("/api/wiki?project=w&grupo=indice")[1]["markdown"]
    assert "Glosario de Hodie" in s.get("/api/wiki?project=w&grupo=glosario")[1]["markdown"]
    status, topics = s.get("/api/wiki?project=w&grupo=temas")
    assert topics["total"] == 1 and "## pagos" in topics["markdown"]
    assert s.get("/api/wiki?project=w&grupo=lecciones")[1]["total"] == 0
    assert s.get("/api/wiki?project=w&grupo=../../etc")[0] == 404
    status, body = s.get("/api/status?project=w&git=0")  # sin target, Python exige git=0 (divergencia aprobada)
    assert status == 200, body
    vault = body["vault"]
    assert os.path.normcase(os.path.realpath(vault)) == os.path.normcase(os.path.realpath(s.vault))
    assert os.path.normcase(os.path.abspath(vault)) == os.path.normcase(os.path.realpath(s.vault))


def test_adopted_vault_paths_for_open_and_copy_are_the_real_ones(s):
    home = s.tmp / "rproj"
    home.mkdir()
    write(home / "factory.psd1", "@{}\n")
    directory_link(home / "vault", s.vault)
    write(s.vault / "02_Requisitos_y_Consultoria" / "specs" / "SPEC-100-prueba.md",
          "# SPEC-100 · Prueba\n\n**Estado**: Borrador\n")
    s.register(r=home)
    status, design = s.get("/api/design?project=r")
    assert status == 200, design
    spec = next((x for x in design["docs"]["specs"] if x["id"] == "SPEC-100"), None)
    assert spec, "la spec aparece"
    real = os.path.normcase(os.path.realpath(s.vault))
    assert os.path.normcase(spec["ruta"]).startswith(real), spec["ruta"]
    assert "rproj" not in spec["ruta"].lower()
