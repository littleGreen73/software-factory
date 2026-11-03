import hashlib
import os
import zipfile

import pytest

from factory_p0.packaging import PackagingError, build_embedded, probe_venv

pytestmark = [pytest.mark.windows, pytest.mark.skipif(os.name != "nt", reason="Windows runtime")]


def test_standard_venv_isolated_without_pip_or_network(tmp_path):
    result = probe_venv(tmp_path / "venv")
    assert result["dpapi"]
    assert result["prefix"] != result["base_prefix"]
    assert not result["portable"]
    assert not result["clean_windows_verified"]


@pytest.mark.parametrize("entry", [
    "../escape.txt", "C:/escape.txt", "runtime\\escape.txt", "CON.txt", "trailing.",
    "runtime/./escape.txt", "runtime//escape.txt",
])
def test_embedded_archive_rejects_traversal_before_extracting(tmp_path, entry):
    archive = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        info = zipfile.ZipInfo()
        info.filename = entry
        bundle.writestr(info, "not executable")
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    destination = tmp_path / "install"
    with pytest.raises(PackagingError, match="Unsafe"):
        build_embedded(archive, checksum, destination)
    assert not destination.exists()


def test_embedded_archive_rejects_case_collisions(tmp_path):
    archive = tmp_path / "duplicate.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("runtime.dll", "not executable")
        bundle.writestr("RUNTIME.dll", "not executable")
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    with pytest.raises(PackagingError, match="duplicate"):
        build_embedded(archive, checksum, tmp_path / "install")
    assert not (tmp_path / "install").exists()


def test_checksum_failure_never_creates_installation(tmp_path):
    archive = tmp_path / "runtime.zip"
    archive.write_bytes(b"not a runtime")
    with pytest.raises(PackagingError, match="checksum"):
        build_embedded(archive, "0" * 64, tmp_path / "install")
    assert not (tmp_path / "install").exists()
