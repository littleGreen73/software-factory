import os
import shutil
import subprocess
from pathlib import Path

import pytest

from factory_core.core import Core
from factory_core.models import Configuration
from factory_core.mutations import FileEdit, MARKER, MutationError, MutationTransaction, ensure_no_mutation
from factory_core.storage import read_json
from factory_p0.inventory import ROOT

TASK = "03_Arquitectura_y_Codigo/tasks/pending/T-001.md"
DONE = "03_Arquitectura_y_Codigo/tasks/done/T-001.md"
KEY = "a" * 64


@pytest.fixture
def transaction(tmp_path):
    engine, home = tmp_path / "engine", tmp_path / "project"
    vault = home / "vault"
    (vault / TASK).parent.mkdir(parents=True)
    (vault / TASK).write_bytes(b"\xef\xbb\xbf---\r\nid: T-001\r\n---\r\nOriginal\r\n")
    return MutationTransaction(engine, home, vault)


def edits(transaction):
    before = (transaction.vault / TASK).read_bytes().decode("utf-8")
    return [FileEdit(path=DONE, before=None, after=before.replace("Original", "Closed")),
            FileEdit(path=TASK, before=before, after=None)]


def test_batch_journal_preserves_bom_crlf_and_archives_originals(transaction):
    originals = (transaction.vault / TASK).read_bytes()
    with transaction.locked():
        record = transaction.start("cerrar", KEY, edits(transaction), dict(cerradas=[dict(id="T-001")]))
        with pytest.raises(MutationError, match="pendiente"):
            ensure_no_mutation(transaction.engine)
        assert transaction.apply(record) == dict(cerradas=[dict(id="T-001")])
    assert not (transaction.vault / TASK).exists()
    assert (transaction.vault / DONE).read_bytes() == originals.replace(b"Original", b"Closed")
    assert transaction.load().complete
    archive = transaction.home / ".factory" / "task-mutation-backups" / f"{record.transaction}.json"
    assert read_json(archive)["edits"][1]["before"].encode("utf-8") == originals
    ensure_no_mutation(transaction.engine)


def test_interrupted_move_keeps_engines_blocked_until_same_action_recovers(transaction, monkeypatch):
    changes = edits(transaction)
    original_create = MutationTransaction._create
    def interrupted(path, raw):
        original_create(path, raw)
        if path == transaction.vault / DONE:
            raise OSError("Synthetic interruption after destination publication")
    monkeypatch.setattr(MutationTransaction, "_create", staticmethod(interrupted))
    with transaction.locked():
        record = transaction.start("cerrar", KEY, changes, dict(cerradas=[dict(id="T-001")]))
        with pytest.raises(MutationError, match="interrumpida"):
            transaction.apply(record)
    assert (transaction.vault / TASK).exists() and (transaction.vault / DONE).exists()
    assert not transaction.load().complete
    core = Core(transaction.engine, transaction.home, transaction.vault, Configuration(), "test")
    with pytest.raises(MutationError, match="pendiente"):
        core.next()
    with pytest.raises(MutationError, match="pendiente"):
        core.status()
    assert not core.state_file.exists()
    monkeypatch.setattr(MutationTransaction, "_create", staticmethod(original_create))
    with transaction.locked():
        with pytest.raises(MutationError, match="misma accion"):
            transaction.start("pausar", "b" * 64, [], {})
        recovered = transaction.start("cerrar", KEY, [], {})
        assert recovered == record
        assert transaction.apply(recovered) == dict(cerradas=[dict(id="T-001")])
    assert not (transaction.vault / TASK).exists()
    assert not (transaction.engine / MARKER).exists()
    assert core.next()["empty"]


def test_conflicting_external_write_is_preserved_instead_of_deleted(transaction):
    with transaction.locked():
        record = transaction.start("cerrar", KEY, edits(transaction), {})
        (transaction.vault / TASK).write_text("External edit", encoding="utf-8")
        with pytest.raises(MutationError, match="contenido externo"):
            transaction.apply(record)
    assert (transaction.vault / TASK).read_text() == "External edit"
    assert not (transaction.vault / DONE).exists()
    assert not transaction.load().complete
    assert (transaction.engine / MARKER).exists()


def test_changed_preparation_does_not_write_journal_or_marker(transaction):
    changes = edits(transaction)
    (transaction.vault / TASK).write_text("External")
    with transaction.locked(), pytest.raises(MutationError, match="antes de preparar"):
        transaction.start("cerrar", KEY, changes, {})
    assert transaction.load() is None
    ensure_no_mutation(transaction.engine)


def test_recovery_after_completion_marker_cleanup_failure(transaction, monkeypatch):
    original_unlink = type(transaction.marker).unlink
    def interrupted(path, *args, **kwargs):
        if path == transaction.marker:
            raise OSError("Synthetic marker cleanup failure")
        return original_unlink(path, *args, **kwargs)
    with transaction.locked():
        record = transaction.start("cerrar", KEY, edits(transaction), {})
        monkeypatch.setattr(type(transaction.marker), "unlink", interrupted)
        with pytest.raises(MutationError, match="interrumpida"):
            transaction.apply(record)
    assert transaction.load().complete and transaction.marker.exists()
    monkeypatch.setattr(type(transaction.marker), "unlink", original_unlink)
    with transaction.locked():
        # A new empty action can safely clear this project's completed marker.
        following = transaction.start("pausar", "b" * 64, [], {})
        transaction.apply(following)
    ensure_no_mutation(transaction.engine)


def test_other_project_cannot_replace_or_clear_pending_marker(transaction, tmp_path):
    with transaction.locked():
        record = transaction.start("cerrar", KEY, edits(transaction), {})
    original = transaction.marker.read_bytes()
    other = MutationTransaction(transaction.engine, tmp_path / "other", transaction.vault)
    with other.locked(), pytest.raises(MutationError, match="Otra mutacion"):
        other.start("pausar", "b" * 64, [], {})
    assert transaction.marker.read_bytes() == original
    with transaction.locked():
        transaction.apply(record)


@pytest.mark.parametrize("path", ["archivo/../../outside.md", "../outside.md",
                                 "00_STATUS_CLIENTE.md", "archivo\\note.md"])
def test_journal_rejects_paths_outside_task_and_archive_scope(transaction, path):
    with transaction.locked(), pytest.raises(MutationError, match="Ruta"):
        transaction.start("pausar", KEY, [FileEdit(path=path, before=None, after="x")], {})
    assert transaction.load() is None
    ensure_no_mutation(transaction.engine)


def test_journal_corruption_and_backup_conflict_do_not_reset_data(transaction):
    with transaction.locked():
        record = transaction.start("cerrar", KEY, edits(transaction), {})
        backup = transaction.home / ".factory" / "task-mutation-backups"
        backup.mkdir()
        (backup / f"{record.transaction}.json").write_text("{")
        with pytest.raises(MutationError, match="copia"):
            transaction.apply(record)
    assert (transaction.vault / TASK).exists() and not (transaction.vault / DONE).exists()
    transaction.journal.write_text("{")
    with pytest.raises(MutationError, match="Journal"):
        transaction.load()
    assert transaction.journal.read_text() == "{"


def test_no_mutation_without_all_locks_and_reentrant_ownership_is_local(transaction):
    with pytest.raises(MutationError, match="bloqueos"):
        transaction.start("pausar", KEY, [], {})
    with transaction.locked(), transaction.locked():
        record = transaction.start("pausar", KEY, [], {})
        transaction.apply(record)


@pytest.mark.windows
@pytest.mark.skipif(os.name != "nt", reason="PowerShell production interop requires Windows")
def test_powershell_engine_refuses_pending_native_mutation_in_isolated_copy(transaction):
    shutil.copytree(ROOT / "engine" / "scripts", transaction.engine / "scripts")
    for name in ("VERSION", "package.json"):
        shutil.copy2(ROOT / "engine" / name, transaction.engine / name)
    (transaction.home / "factory.psd1").write_text("@{}")
    env = {name: value for name, value in os.environ.items() if not name.upper().startswith("FACTORY_")}
    windows_modules = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "Modules"
    env["PSMODULEPATH"] = str(windows_modules) + os.pathsep + os.environ.get("PSModulePath", "")
    providers = transaction.engine / "providers.json"
    providers.write_text("{}")
    env["FACTORY_PROVIDERS"] = str(providers)
    with transaction.locked():
        record = transaction.start("cerrar", KEY, edits(transaction), {})
    completed = subprocess.run([
        "powershell", "-NoProfile", "-NonInteractive", "-File", str(transaction.engine / "scripts" / "factory.ps1"),
        "-Project", str(transaction.home), "-Stage", "next",
    ], capture_output=True, timeout=90, env=env)
    assert completed.returncode != 0
    assert b"Mutacion de tareas pendiente" in completed.stderr, completed.stderr.decode(errors="replace")
    assert not (transaction.home / ".factory" / "state.json").exists()
    with transaction.locked():
        transaction.apply(record)
