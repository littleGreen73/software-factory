"""Paridad de casos de servidor del panel: RF de los REQ, rutas reales de una boveda adoptada e indice por proyecto."""
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from factory_api import document_index
from factory_api.app import create_app
from factory_core.directory_links import directory_link
from factory_p0.inventory import ROOT

pytestmark = pytest.mark.usefixtures("no_external_network")
TOKEN = "abcdef01" * 8


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def project(root, name, vault=None):
    home = root / name
    home.mkdir(parents=True)
    write(home / "factory.psd1", "@{ ProjectName = '%s' }\n" % name)
    if vault is None:
        (home / "vault").mkdir()
    else:
        directory_link(home / "vault", vault)
    return home


def client(root, **projects):
    registry = root / "projects.json"
    registry.write_text(json.dumps({k: str(v) for k, v in projects.items()}), encoding="utf-8")
    return TestClient(create_app(ROOT / "engine", registry, token=TOKEN), base_url="http://127.0.0.1:5680",
                      headers={"x-factory-token": TOKEN})


def test_rf_definitions_come_from_requirements_not_the_template_with_relative_md(tmp_path):
    home = project(tmp_path, "p")
    req = home / "vault" / "02_Requisitos_y_Consultoria"
    write(req / "REQ-F1-01-x.md", "# REQ\n\n- **RF-07**: Exportar — CSV\n")
    write(req / "REQ-F1-01_PLANTILLA_REQUISITOS.md", "- **RF-99**: plantilla\n")
    write(req / "specs" / "SPEC-001-uno.md",
          "# SPEC-001 · Uno\n\n**Estado**: Borrador\n**Requisito**: RF-07, RF-99\n\n- **FR-001**: algo\n")
    with client(tmp_path, p=home) as session:
        response = session.get("/api/ficha", params=dict(project="p", kind="spec", id="SPEC-001"))
    assert response.status_code == 200, response.text
    rfs = {rf["id"]: rf for rf in response.json()["rfs"]}
    assert rfs["RF-07"]["md"] == "02_Requisitos_y_Consultoria/REQ-F1-01-x.md"
    assert rfs["RF-07"]["linea"] == 3
    assert rfs["RF-99"].get("falta") is True and rfs["RF-99"]["md"] == ""


def test_absolute_path_in_the_real_vault_behind_a_junction_is_translated(tmp_path):
    real = tmp_path / "boveda-real"
    (real / "wiki").mkdir(parents=True)
    (real / "wiki" / "a.md").write_bytes(b"# A\n")
    home = project(tmp_path, "proyecto", vault=real)
    write(tmp_path / "fuera.md", "x")
    with client(tmp_path, proyecto=home) as session:
        inside = session.get("/api/md", params=dict(project="proyecto", ruta=str(real.resolve() / "wiki" / "a.md")))
        assert inside.status_code == 200, inside.text
        assert inside.json()["markdown"] == "# A\n"
        alias = session.get("/api/md", params=dict(project="proyecto", ruta=str(home / "vault" / "wiki" / "a.md")))
        assert alias.status_code == 200 and alias.json()["markdown"] == "# A\n"
        outside = session.get("/api/md", params=dict(project="proyecto", ruta=str(tmp_path / "fuera.md")))
        assert outside.status_code == 403


def test_index_isolates_projects_and_releases_every_connection(tmp_path, monkeypatch):
    home, other = project(tmp_path, "uno"), project(tmp_path, "dos")
    write(home / "vault" / "uno.md", "# Uno")
    write(other / "vault" / "dos.md", "# Dos")
    opened, real_connect = [], sqlite3.connect

    class Tracked(sqlite3.Connection):
        def close(self):
            self.closed = True
            super().close()

    def connect(*args, **kwargs):
        connection = real_connect(*args, factory=Tracked, **kwargs)
        connection.closed = False
        opened.append(connection)
        return connection

    monkeypatch.setattr(document_index.sqlite3, "connect", connect)
    with client(tmp_path, uno=home, dos=other) as session:
        a = session.get("/api/md/lista", params=dict(project="uno")).json()
        b = session.get("/api/md/lista", params=dict(project="dos")).json()
        assert "uno.md" in json.dumps(a) and "dos.md" not in json.dumps(a)
        assert "dos.md" in json.dumps(b) and "uno.md" not in json.dumps(b)
        assert session.get("/api/md/lista", params=dict(project="uno", offset="0", limit="-1")).status_code == 400
    assert opened and all(connection.closed for connection in opened)
