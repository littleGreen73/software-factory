"""Paridad de offline-package.test.js: paquete portable, instalacion, firma y actualizacion lado a lado."""
import hashlib
import json
import os
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from factory_api.app import create_app
from factory_core import offline_package
from factory_core.directory_links import directory_link
from factory_core.offline_package import (PackageError, build_package, install_package, prepare_update,
                                          sign_package, uninstall_package, verify_package,
                                          verify_signed_package)
from factory_core.project_backup import backup_project, restore_project
from factory_p0.inventory import ROOT

TOKEN = "0123456789abcdef" * 4
FILES = ("LICENSE", "README.md", "GUIA_DE_USO.md", "GUIA_CONFIGURACION.md", "GUIA_DISTRIBUCION.md",
         "Abrir dashboard.bat", "Instalar acceso directo.ps1", "engine/vault-required.json", "engine/VERSION",
         "engine/dashboard/server.js", "engine/scripts/open-dashboard.ps1", "engine/scripts/factory.ps1",
         "engine/scripts/engine-queue.ps1", "engine/scripts/api-runner.mjs", "engine/prompts/builder.md",
         "template/factory.psd1")


class Fixture:
    def __init__(self, root):
        self.root, self.source = root, root / "source"
        for name in FILES:
            self.put(name, f"fixture: {name}")
        self.put("engine/VERSION", "0.2.0-beta.1\n")
        self.put("engine/package.json", '{"version":"0.2.0-beta.1","type":"module"}')
        for name in ("engine/projects.json", "engine/providers.json", "engine/scripts/.env",
                     "template/.factory/state.json", "template/.git/config"):
            self.put(name, "PRIVATE-MUST-NOT-SHIP")
        self.bundle, self.installed = root / "bundle", root / "installed"

    def put(self, name, data):
        file = self.source.joinpath(*name.split("/"))
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data.encode("utf-8"))


@pytest.fixture
def f(tmp_path):
    return Fixture(tmp_path)


def read(path) -> str:
    return path.read_text(encoding="utf-8")


def test_package_excludes_private_data_verifies_hashes_and_installs(f):
    built = build_package(f.source, f.bundle)
    assert built["version"] == "0.2.0-beta.1"
    manifest = verify_package(f.bundle, built["manifestSha256"])
    paths = [r["path"] for r in manifest["files"]]
    assert len(paths) == built["files"]
    assert {"LICENSE", "engine/VERSION", "engine/scripts/api-runner.mjs"} <= set(paths)
    assert not any(token in p for p in paths for token in ("providers", "projects", ".env", ".factory", ".git/"))
    assert install_package(f.bundle, f.installed, built["manifestSha256"])["version"] == built["version"]
    assert verify_package(f.installed, built["manifestSha256"]) == manifest
    assert read(f.installed / "LICENSE") == "fixture: LICENSE"
    with pytest.raises(PackageError, match="ya existe"):
        install_package(f.bundle, f.installed, built["manifestSha256"])
    with pytest.raises(PackageError, match="fuera"):
        build_package(f.source, f.source / "nested")


def test_engine_version_file_and_package_metadata_must_match(f):
    f.put("engine/VERSION", "0.2.0-beta.2\n")
    with pytest.raises(PackageError, match="VERSION no coincide"):
        build_package(f.source, f.bundle)
    assert not f.bundle.exists()


def test_modified_unknown_files_altered_manifest_and_missing_digest_fail(f):
    sha = build_package(f.source, f.bundle)["manifestSha256"]
    with pytest.raises(PackageError, match="fuente de confianza"):
        verify_package(f.bundle)
    with pytest.raises(PackageError, match="manifiesto"):
        verify_package(f.bundle, "0" * 64)
    (f.bundle / "extra.txt").write_text("extra")
    with pytest.raises(PackageError, match="no declarados"):
        verify_package(f.bundle, sha)
    (f.bundle / "extra.txt").unlink()
    (f.bundle / ".factory").mkdir()
    (f.bundle / ".factory" / "private.json").write_text("{}")
    with pytest.raises(PackageError, match="no declarados"):
        verify_package(f.bundle, sha)
    shutil.rmtree(f.bundle / ".factory")
    (f.bundle / "README.md").write_text("tampered")
    with pytest.raises(PackageError, match="modificado"):
        install_package(f.bundle, f.installed, sha)
    assert not f.installed.exists()


def test_traversal_paths_and_duplicates_are_rejected_with_matching_digest(f):
    build_package(f.source, f.bundle)
    file = f.bundle / "factory-package.json"
    original = json.loads(file.read_text(encoding="utf-8"))
    for entry in ({"path": "../README.md"}, original["files"][0]):
        raw = json.dumps({**original, "files": [*original["files"], entry]}, separators=(",", ":"))
        file.write_text(raw, encoding="utf-8")
        with pytest.raises(PackageError, match="Ruta no permitida o duplicada"):
            verify_package(f.bundle, hashlib.sha256(raw.encode()).hexdigest())


def test_source_links_and_incomplete_bundles_are_refused(f):
    (f.source / "engine" / "dashboard" / "server.js").unlink()
    with pytest.raises(PackageError, match="incompleto"):
        build_package(f.source, f.bundle)
    assert not f.bundle.exists()
    f.put("engine/dashboard/server.js", "fixture")
    (f.root / "outside").mkdir()
    directory_link(f.source / "template" / "linked", f.root / "outside")
    with pytest.raises(PackageError, match="enlaces"):
        build_package(f.source, f.bundle)
    assert not f.bundle.exists()


def test_offline_uninstall_removes_only_unchanged_payload(f):
    built = build_package(f.source, f.bundle)
    install_package(f.bundle, f.installed, built["manifestSha256"])
    registry, changed = f.installed / "engine" / "projects.json", f.installed / "README.md"
    registry.write_text('{"mine":"C:\\\\private-project"}')
    changed.write_text("user modifications")
    with pytest.raises(PackageError, match="offline"):
        uninstall_package(f.installed, built["manifestSha256"])
    result = uninstall_package(f.installed, built["manifestSha256"], offline=True)
    assert result["removed"] == built["files"] - 1
    assert result["retained"] == ["README.md"]
    assert read(changed) == "user modifications"
    assert read(registry) == '{"mine":"C:\\\\private-project"}'
    assert (f.installed / "factory-package.json").exists()
    assert not (f.installed / "engine" / "dashboard" / "server.js").exists()
    assert uninstall_package(f.installed, built["manifestSha256"], offline=True)["removed"] == 0


def test_uninstall_refuses_directory_links_before_deleting(f):
    built = build_package(f.source, f.bundle)
    install_package(f.bundle, f.installed, built["manifestSha256"])
    dashboard, outside = f.installed / "engine" / "dashboard", f.root / "outside"
    os.rename(dashboard, outside)
    directory_link(dashboard, outside)
    with pytest.raises(PackageError, match="enlaces"):
        uninstall_package(f.installed, built["manifestSha256"], offline=True)
    assert (f.installed / "README.md").exists()
    assert (outside / "server.js").exists()


def _keys():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    key = ed25519.Ed25519PrivateKey.generate()
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
    return private, public


def test_detached_ed25519_signature_uses_trusted_key_and_verifies_payload(f):
    built = build_package(f.source, f.bundle)
    private, public = _keys()
    signature = sign_package(f.bundle, built["manifestSha256"], private)
    assert verify_signed_package(f.bundle, signature, public)["manifestSha256"] == built["manifestSha256"]
    with pytest.raises(PackageError, match="firma no corresponde"):
        verify_signed_package(f.bundle, signature, _keys()[1])
    (f.bundle / "README.md").write_text("tampered payload")
    with pytest.raises(PackageError, match="modificado"):
        verify_signed_package(f.bundle, signature, public)
    with pytest.raises(PackageError, match="modificado"):
        sign_package(f.bundle, built["manifestSha256"], private)
    with pytest.raises(PackageError, match="Firma Ed25519"):
        verify_signed_package(f.bundle, "invalid", public)


def test_side_by_side_update_preserves_local_data_and_previous_version(f):
    first = build_package(f.source, f.bundle)
    install_package(f.bundle, f.installed, first["manifestSha256"])
    registry, providers = f.installed / "engine" / "projects.json", f.installed / "engine" / "providers.json"
    registry.write_text('{"mine":"C:\\\\external-project"}')
    providers.write_text('{"encrypted":"synthetic-dpapi-blob"}')
    (f.installed / "local-data").mkdir()
    (f.installed / "local-data" / "note.md").write_text("user knowledge")
    f.put("engine/package.json", '{"version":"0.3.0-beta.1","type":"module","license":"MIT"}')
    f.put("engine/VERSION", "0.3.0-beta.1\n")
    f.put("engine/dashboard/server.js", "updated fixture server")
    bundle, destination = f.root / "next-bundle", f.root / "next-install"
    upcoming = build_package(f.source, bundle)
    with pytest.raises(PackageError, match="offline"):
        prepare_update(f.installed, bundle, destination, first["manifestSha256"], upcoming["manifestSha256"])
    result = prepare_update(f.installed, bundle, destination, first["manifestSha256"],
                            upcoming["manifestSha256"], offline=True)
    assert result["activated"] is False
    assert (result["previousVersion"], result["version"]) == (first["version"], upcoming["version"])
    assert result["preservedFiles"] == 3
    assert read(destination / "engine" / "projects.json") == read(registry)
    assert read(destination / "engine" / "providers.json") == read(providers)
    assert read(destination / "local-data" / "note.md") == "user knowledge"
    assert read(f.installed / "engine" / "dashboard" / "server.js") == "fixture: engine/dashboard/server.js"
    assert read(destination / "engine" / "dashboard" / "server.js") == "updated fixture server"
    with pytest.raises(PackageError, match="ya existe"):
        prepare_update(f.installed, bundle, destination, first["manifestSha256"],
                       upcoming["manifestSha256"], offline=True)


def test_update_refuses_modified_application_files_and_collisions(f):
    first = build_package(f.source, f.bundle)
    install_package(f.bundle, f.installed, first["manifestSha256"])
    f.put("engine/dashboard/new.js", "new application file")
    bundle, destination = f.root / "next-bundle", f.root / "next-install"
    upcoming = build_package(f.source, bundle)
    (f.installed / "engine" / "dashboard" / "new.js").write_text("local user file")
    with pytest.raises(PackageError, match="colisionan"):
        prepare_update(f.installed, bundle, destination, first["manifestSha256"],
                       upcoming["manifestSha256"], offline=True)
    assert not destination.exists()
    (f.installed / "engine" / "dashboard" / "new.js").unlink()
    (f.installed / "README.md").write_text("user modified application docs")
    with pytest.raises(PackageError, match="modificado"):
        prepare_update(f.installed, bundle, destination, first["manifestSha256"],
                       upcoming["manifestSha256"], offline=True)
    assert not destination.exists()
    assert read(f.installed / "README.md") == "user modified application docs"


def test_interrupted_update_removes_only_its_staging_copy(f, monkeypatch):
    first = build_package(f.source, f.bundle)
    install_package(f.bundle, f.installed, first["manifestSha256"])
    upcoming = f.root / "next-install"
    (f.installed / "engine" / "projects.json").write_text('{"fixture":"C:\\\\external"}')
    write = offline_package.write_file

    def failing(path, data):
        if ".factory-package-" in str(path) and str(path).endswith("projects.json"):
            raise OSError("simulated disk failure")
        return write(path, data)

    monkeypatch.setattr(offline_package, "write_file", failing)
    with pytest.raises(OSError, match="simulated disk failure"):
        prepare_update(f.installed, f.bundle, upcoming, first["manifestSha256"], first["manifestSha256"],
                       offline=True)
    assert not upcoming.exists()
    assert not any(p.name.startswith(".factory-package-") for p in f.root.iterdir())
    assert read(f.installed / "engine" / "projects.json") == '{"fixture":"C:\\\\external"}'
    assert (f.installed / "engine" / "dashboard" / "server.js").exists()


def _client(engine, registry):
    return TestClient(create_app(engine, registry, token=TOKEN), base_url="http://127.0.0.1:5680")


def test_real_portable_update_serves_installed_dashboard_and_recovers_with_backup(tmp_path, no_external_network):
    bundle, current, upcoming = tmp_path / "bundle", tmp_path / "current", tmp_path / "next"
    built = build_package(ROOT, bundle)
    manifest = verify_package(bundle, built["manifestSha256"])
    paths = {file["path"] for file in manifest["files"]}
    required = json.loads(read(ROOT / "engine" / "vault-required.json"))
    for name in required["files"]:
        assert f"template/vault/{name}" in paths, name
    for name in ("builder", "reviewer", "spec_writer", "triaje", "documentation", "release_manager",
                 "knowledge_curator"):
        assert f"engine/prompts/{name}.md" in paths
    assert {"engine/scripts/optional-agents.ps1", "engine/scripts/api-runner.mjs",
            "template/vault/03_Arquitectura_y_Codigo/AGENTES_OPCIONALES.md",
            ".github/skills/sube-conocimiento/SKILL.md"} <= paths
    install_package(bundle, current, built["manifestSha256"])
    release_source, release_bundle = tmp_path / "release-source", tmp_path / "release-bundle"
    install_package(bundle, release_source, built["manifestSha256"])
    metadata = json.loads(read(release_source / "engine" / "package.json"))
    metadata["version"] = "0.2.0-beta.2"
    (release_source / "engine" / "package.json").write_text(json.dumps(metadata))
    (release_source / "engine" / "VERSION").write_text("0.2.0-beta.2\n")
    release = build_package(release_source, release_bundle)
    project = tmp_path / "external-project"
    shutil.copytree(ROOT / "template" / "vault", project / "vault")
    (project / "factory.psd1").write_text("@{\n ProjectName='fixture'\n Provider='codex'\n}\n")
    (project / ".factory" / "chat").mkdir(parents=True)
    (project / "vault" / "recovery.md").write_text("# Before update\nOriginal")
    chat = '{"rol":"usuario","texto":"Before update"}\n'
    budget = '{"version":1,"total":{"calls":3,"costUSD":0.1,"unknown":0},"tasks":{},"pending":{}}'
    (project / ".factory" / "chat" / "fixture.jsonl").write_text(chat)
    (project / ".factory" / "budget.json").write_text(budget)
    backup, restored = tmp_path / "project-backup", tmp_path / "restored-project"
    backup_project(project, backup, offline=True)
    (current / "engine" / "projects.json").write_text(json.dumps({"fixture": str(project)}))
    (current / "engine" / "providers.json").write_text("{}")
    prepare_update(current, release_bundle, upcoming, built["manifestSha256"], release["manifestSha256"],
                   offline=True)
    auth = {"x-factory-token": TOKEN}
    with _client(upcoming / "engine", upcoming / "engine" / "projects.json") as client:
        assert client.get("/api/health", headers=auth).json()["version"] == release["version"]
        for route in ("/tutorial.js", "/documentos.js", "/api/projects", "/api/design?project=fixture",
                      "/api/md/lista?project=fixture"):
            assert client.get(route, headers=auth).status_code == 200, route
        assert client.get("/api/proveedores/config?project=fixture", headers=auth).json()["proveedor"] == "codex"
    assert "MIT License" in read(upcoming / "LICENSE")
    assert read(current / "engine" / "projects.json") == json.dumps({"fixture": str(project)})
    (project / "vault" / "recovery.md").write_text("# Simulated incompatible change")
    (project / ".factory" / "budget.json").write_text('{"incompatible":true}')
    with open(project / ".factory" / "chat" / "fixture.jsonl", "a") as handle:
        handle.write('{"newSchema":true}\n')
    restore_project(backup, restored, offline=True)
    assert read(restored / "vault" / "recovery.md") == "# Before update\nOriginal"
    assert read(restored / ".factory" / "budget.json") == budget
    assert read(restored / ".factory" / "chat" / "fixture.jsonl") == chat
    assert "incompatible" in read(project / "vault" / "recovery.md")
    (current / "engine" / "projects.json").write_text(json.dumps({"fixture": str(restored)}))
    with _client(current / "engine", current / "engine" / "projects.json") as client:
        assert client.get("/api/health", headers=auth).json()["version"] == built["version"]
        docs = client.get("/api/md/lista?project=fixture", headers=auth).json()
        assert "recovery.md" in json.dumps(docs)
        assert client.get("/api/proveedores/config?project=fixture", headers=auth).json()["proveedor"] == "codex"


def test_update_rejects_downgrades_and_invalid_version_metadata(f):
    built = build_package(f.source, f.bundle)
    install_package(f.bundle, f.installed, built["manifestSha256"])
    for version in ("0.1.9", "0.2.0-alpha", "0.2.0-beta.0"):
        f.put("engine/package.json", json.dumps({"version": version}))
        f.put("engine/VERSION", f"{version}\n")
        folder, target = f.root / f"release-{version}", f.root / f"update-{version}"
        release = build_package(f.source, folder)
        with pytest.raises(PackageError, match="versión anterior"):
            prepare_update(f.installed, folder, target, built["manifestSha256"], release["manifestSha256"],
                           offline=True)
        assert not target.exists()
    for version in ("0.2.0-beta.2", "0.2.0-beta.10", "0.2.0", "0.10.0"):
        f.put("engine/package.json", json.dumps({"version": version}))
        f.put("engine/VERSION", f"{version}\n")
        folder, target = f.root / f"release-{version}", f.root / f"update-{version}"
        release = build_package(f.source, folder)
        assert prepare_update(f.installed, folder, target, built["manifestSha256"], release["manifestSha256"],
                              offline=True)["version"] == version
    f.put("engine/package.json", '{"version":"01.2.0"}')
    f.put("engine/VERSION", "01.2.0\n")
    with pytest.raises(PackageError, match="Versión"):
        build_package(f.source, f.root / "invalid")
    file = f.bundle / "factory-package.json"
    manifest = json.loads(file.read_text(encoding="utf-8"))
    manifest["version"] = "9.0.0"
    raw = json.dumps(manifest, separators=(",", ":"))
    file.write_text(raw, encoding="utf-8")
    with pytest.raises(PackageError, match="no coincide con el motor"):
        verify_package(f.bundle, hashlib.sha256(raw.encode()).hexdigest())


@pytest.mark.skipif(shutil.which("node") is None, reason="Necesita node para el oraculo legacy")
def test_packages_and_backups_are_interchangeable_with_the_node_tools(f, tmp_path):
    module = (ROOT / "engine" / "scripts" / "offline-package.mjs").as_uri()
    backups = (ROOT / "engine" / "dashboard" / "project-backup.js").as_uri()

    def node(script, *args):
        result = subprocess.run(["node", "--input-type=module", "-e", script, *map(str, args)],
                                capture_output=True, text=True, timeout=60)
        assert result.returncode == 0, result.stderr
        return result.stdout

    built = build_package(f.source, f.bundle)
    verified = json.loads(node(f"import {{ verifyPackage }} from '{module}';"
                               "console.log(JSON.stringify(verifyPackage(process.argv[1], process.argv[2])));",
                               f.bundle, built["manifestSha256"]))
    assert len(verified["files"]) == built["files"]
    node_bundle = f.root / "node-bundle"
    node_built = json.loads(node(f"import {{ buildPackage }} from '{module}';"
                                 "console.log(JSON.stringify(buildPackage(process.argv[1], process.argv[2])));",
                                 f.source, node_bundle))
    assert node_built["manifestSha256"] == built["manifestSha256"]
    assert verify_package(node_bundle, node_built["manifestSha256"])["version"] == "0.2.0-beta.1"
    home = tmp_path / "project"
    (home / "vault").mkdir(parents=True)
    (home / "factory.psd1").write_text("@{}")
    (home / "vault" / "nota.md").write_text("# Nota")
    backup_project(home, tmp_path / "py-backup", offline=True)
    node(f"import {{ restoreProject }} from '{backups}'; restoreProject(process.argv[1], process.argv[2], "
         "{ offline: true });", tmp_path / "py-backup", tmp_path / "node-restored")
    assert read(tmp_path / "node-restored" / "vault" / "nota.md") == "# Nota"
    node(f"import {{ backupProject }} from '{backups}'; backupProject(process.argv[1], process.argv[2], "
         "{ offline: true });", home, tmp_path / "node-backup")
    restore_project(tmp_path / "node-backup", tmp_path / "py-restored", offline=True)
    assert read(tmp_path / "py-restored" / "vault" / "nota.md") == "# Nota"


def test_command_line_builds_and_verifies_like_the_node_script(f, capsys):
    assert offline_package.main(["build", str(f.source), str(f.bundle)]) == 0
    built = json.loads(capsys.readouterr().out)
    assert offline_package.main(["verify", str(f.bundle), built["manifestSha256"]]) == 0
    assert json.loads(capsys.readouterr().out) == {"version": built["version"], "files": built["files"]}
    assert offline_package.main(["uninstall", str(f.bundle), built["manifestSha256"]]) == 1
    assert "Uso:" in capsys.readouterr().err
