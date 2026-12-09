"""Offline portable package (port of engine/scripts/offline-package.mjs).

Same manifest (factory-package.json, format 1) and same allow-list as Node, so a
package built by either engine verifies with the other.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

ROOT_FILES = ("LICENSE", "README.md", "GUIA_DE_USO.md", "GUIA_CONFIGURACION.md", "GUIA_DISTRIBUCION.md",
              "Abrir dashboard.bat", "Instalar acceso directo.ps1", "engine/VERSION", "engine/package.json",
              "engine/vault-required.json")
REQUIRED = tuple(n for n in ROOT_FILES if n != "GUIA_DISTRIBUCION.md") + (
    "engine/dashboard/server.js", "engine/scripts/open-dashboard.ps1", "engine/scripts/factory.ps1",
    "engine/scripts/engine-queue.ps1", "engine/scripts/api-runner.mjs", "engine/prompts/builder.md",
    "template/factory.psd1")
MANIFEST = "factory-package.json"
RECOVERY = ("La instalación anterior permanece intacta. No ejecutes ambas versiones a la vez; volver al motor "
            "anterior no revierte datos externos ni migraciones posteriores.")
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*))?")


class PackageError(ValueError):
    pass


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_file(path: str, data: bytes):
    """Exclusive write (Node flag 'wx'); never overwrites."""
    with open(path, "xb") as handle:
        handle.write(data)


def _is_link(path: str) -> bool:
    return os.path.islink(path) or (hasattr(os.path, "isjunction") and os.path.isjunction(path))


def _local(root: str, rel: str) -> str:
    return os.path.join(root, *rel.split("/"))


def _read(path: str) -> bytes:
    with open(path, "rb") as handle:
        return handle.read()


def _json(path: str):
    return json.loads(_read(path).decode("utf-8"))


def version_parts(version):
    match = VERSION.fullmatch(version) if isinstance(version, str) else None
    pre = match[4].split(".") if match and match[4] else []
    if not match or any(p.isdigit() and len(p) > 1 and p.startswith("0") for p in pre):
        raise PackageError("Versión del motor no válida")
    return [int(match[i]) for i in (1, 2, 3)], pre


def compare_versions(left: str, right: str) -> int:
    (a_core, a_pre), (b_core, b_pre) = version_parts(left), version_parts(right)
    if a_core != b_core:
        return 1 if a_core > b_core else -1
    if not a_pre or not b_pre:
        return int(not a_pre) - int(not b_pre)
    for i in range(max(len(a_pre), len(b_pre))):
        if i >= len(a_pre):
            return -1
        if i >= len(b_pre):
            return 1
        a, b = a_pre[i], b_pre[i]
        if a == b:
            continue
        a_num, b_num = bool(re.fullmatch(r"\d+", a)), bool(re.fullmatch(r"\d+", b))
        if a_num != b_num:
            return -1 if a_num else 1
        return 1 if (int(a) > int(b) if a_num else a > b) else -1
    return 0


def valid_path(p) -> bool:
    return (isinstance(p, str) and "\\" not in p and ":" not in p and not p.startswith("/")
            and all(s not in ("", ".", "..") for s in p.split("/")))


def allowed(p: str) -> bool:
    return (p in ROOT_FILES
            or bool(re.fullmatch(r"\.github/skills/sube-conocimiento/(?:SKILL|README)\.md", p))
            or bool(re.fullmatch(r"engine/dashboard/(?:[^/]+/)*[^/]+\.(?:js|css|html|svg)", p))
            or bool(re.fullmatch(r"engine/scripts/[^/]+\.(?:ps1|mjs)", p))
            or bool(re.fullmatch(r"engine/prompts/[^/]+\.md", p))
            or bool(re.fullmatch(r"template/(?:[^/]+/)*(?:[^/]+\.(?:md|psd1)|\.gitignore)", p)))


def inventory(root: str, source_only=False) -> list[str]:
    if _is_link(root):
        raise PackageError("No se admite una raíz enlazada")
    out = []

    def walk(directory, prefix):
        with os.scandir(directory) as entries:
            for entry in entries:
                rel = f"{prefix}/{entry.name}" if prefix else entry.name
                if source_only and entry.name in (".git", ".factory", "node_modules"):
                    continue
                if _is_link(entry.path):
                    raise PackageError(f"El paquete no admite enlaces: {rel}")
                if entry.is_dir(follow_symlinks=False):
                    walk(entry.path, rel)
                elif entry.is_file(follow_symlinks=False):
                    out.append(rel)
                else:
                    raise PackageError(f"Tipo de archivo no soportado: {rel}")

    walk(root, "")
    return sorted(out)


def _new_destination(destination: str, source: str) -> str:
    dest, origin = os.path.abspath(destination), os.path.abspath(source)
    try:
        nested = os.path.commonpath([os.path.normcase(origin), os.path.normcase(dest)]) == os.path.normcase(origin)
    except ValueError:
        nested = False
    if nested:
        raise PackageError("El destino debe estar fuera de la carpeta de origen")
    if os.path.lexists(dest):
        raise PackageError("El destino ya existe; no se sobrescriben instalaciones ni datos")
    return dest


def _publish_directory(destination: str, populate):
    parent = os.path.dirname(destination)
    os.makedirs(parent, exist_ok=True)
    staging = tempfile.mkdtemp(prefix=".factory-package-", dir=parent)
    try:
        populate(staging)
        if os.path.lexists(destination):
            raise PackageError("El destino apareció durante la operación; no se sobrescribe")
        os.rename(staging, destination)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _place(staging: str, rel: str, data: bytes):
    target = _local(staging, rel)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    write_file(target, data)


def build_package(source, destination) -> dict:
    source, destination = str(source), str(destination)
    if _is_link(source):
        raise PackageError("El origen no puede ser una raíz enlazada")
    dest = _new_destination(destination, source)
    for name in ROOT_FILES:
        if not os.path.isfile(_local(source, name)):
            raise PackageError(f"Falta {name}")
    roots = ["engine/dashboard", "engine/scripts", "engine/prompts", "template"]
    if os.path.exists(_local(source, ".github/skills/sube-conocimiento")):
        if _is_link(_local(source, ".github")) or _is_link(_local(source, ".github/skills")):
            raise PackageError("Las skills no pueden venir de directorios enlazados")
        roots.append(".github/skills/sube-conocimiento")
    selected = set(ROOT_FILES)
    if _is_link(_local(source, "engine")):
        raise PackageError("El motor no puede ser un enlace")
    for directory in roots:
        for name in inventory(_local(source, directory), True):
            if allowed(f"{directory}/{name}"):
                selected.add(f"{directory}/{name}")
    version = _json(_local(source, "engine/package.json")).get("version")
    engine_version = _read(_local(source, "engine/VERSION")).decode("utf-8").strip()
    for name in REQUIRED:
        if name not in selected:
            raise PackageError(f"Paquete incompleto: falta {name}")
    version_parts(version)
    if engine_version != version:
        raise PackageError("engine/VERSION no coincide con engine/package.json")
    files, result = [], {}

    def populate(staging):
        for name in sorted(selected):
            src = _local(source, name)
            if _is_link(src):
                raise PackageError(f"El paquete no admite enlaces: {name}")
            data = _read(src)
            _place(staging, name, data)
            files.append(dict(path=name, bytes=len(data), sha256=digest(data)))
        manifest = (json.dumps(dict(format=1, application="software-factory-local", version=version,
                                    nodeMajor=24, files=files), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        write_file(os.path.join(staging, MANIFEST), manifest)
        result["sha"] = digest(manifest)

    _publish_directory(dest, populate)
    return dict(version=version, files=len(files), manifestSha256=result["sha"])


def _read_manifest(folder: str, expected_sha256) -> dict:
    if not re.fullmatch(r"(?i)[a-f0-9]{64}", expected_sha256 or ""):
        raise PackageError("Se requiere el SHA-256 del manifiesto obtenido de una fuente de confianza")
    if _is_link(folder):
        raise PackageError("El paquete no admite una raíz enlazada")
    manifest_file = os.path.join(folder, MANIFEST)
    if _is_link(manifest_file):
        raise PackageError("El manifiesto no puede ser un enlace")
    raw = _read(manifest_file)
    if digest(raw) != expected_sha256.lower():
        raise PackageError("El manifiesto no coincide con el SHA-256 esperado")
    manifest = json.loads(raw.decode("utf-8"))
    if (not isinstance(manifest, dict) or manifest.get("format") != 1
            or manifest.get("application") != "software-factory-local" or manifest.get("nodeMajor") != 24
            or not isinstance(manifest.get("files"), list) or not manifest["files"]):
        raise PackageError("Manifiesto no compatible")
    version_parts(manifest.get("version"))
    names = {MANIFEST}
    for file in manifest["files"]:
        path = file.get("path") if isinstance(file, dict) else None
        if not valid_path(path) or not allowed(path) or path in names:
            raise PackageError("Ruta no permitida o duplicada en el manifiesto")
        size = file.get("bytes")
        if (type(size) is not int or not 0 <= size <= 2**53 - 1
                or not re.fullmatch(r"[a-f0-9]{64}", file.get("sha256") or "")):
            raise PackageError("Metadatos de archivo no válidos")
        names.add(path)
    for name in REQUIRED:
        if name not in names:
            raise PackageError(f"Paquete incompleto: falta {name}")
    return manifest


def _verify_payload(folder: str, manifest: dict):
    for file in manifest["files"]:
        data = _read(_local(folder, file["path"]))
        if len(data) != file["bytes"] or digest(data) != file["sha256"]:
            raise PackageError(f"Archivo modificado o incompleto: {file['path']}")
    if (_json(_local(folder, "engine/package.json")).get("version") != manifest["version"]
            or _read(_local(folder, "engine/VERSION")).decode("utf-8").strip() != manifest["version"]):
        raise PackageError("La versión del manifiesto no coincide con el motor")


def verify_package(folder, expected_sha256=None) -> dict:
    folder = str(folder)
    manifest = _read_manifest(folder, expected_sha256)
    actual = inventory(folder)
    names = {MANIFEST} | {f["path"] for f in manifest["files"]}
    _verify_payload(folder, manifest)
    if len(actual) != len(names) or any(p not in names for p in actual):
        raise PackageError("El paquete contiene archivos no declarados")
    return manifest


def install_package(folder, destination, expected_sha256) -> dict:
    folder = str(folder)
    manifest = verify_package(folder, expected_sha256)
    dest = _new_destination(str(destination), folder)

    def populate(staging):
        for file in manifest["files"]:
            data = _read(_local(folder, file["path"]))
            if len(data) != file["bytes"] or digest(data) != file["sha256"]:
                raise PackageError("El paquete cambió durante la instalación")
            _place(staging, file["path"], data)
        write_file(os.path.join(staging, MANIFEST), _read(os.path.join(folder, MANIFEST)))
        verify_package(staging, expected_sha256)

    _publish_directory(dest, populate)
    return dict(version=manifest["version"], files=len(manifest["files"]))


def prepare_update(current, folder, destination, current_sha256, next_sha256, *, offline=False) -> dict:
    if offline is not True:
        raise PackageError("Detén el panel y todos los escritores y confirma el modo offline antes de preparar la actualización")
    current, folder = str(current), str(folder)
    dest = _new_destination(str(destination), current)
    _new_destination(str(destination), folder)
    previous, upcoming = _read_manifest(current, current_sha256), verify_package(folder, next_sha256)
    if compare_versions(upcoming["version"], previous["version"]) < 0:
        raise PackageError("No se prepara una versión anterior sobre datos actuales; restaura una copia compatible y usa la instalación anterior")
    every = inventory(current)
    _verify_payload(current, previous)
    payload = {MANIFEST} | {f["path"] for f in previous["files"]}
    next_payload = {MANIFEST} | {f["path"] for f in upcoming["files"]}
    preserved = [name for name in every if name not in payload]
    for name in preserved:
        if name in next_payload or any(p.startswith(name + "/") or name.startswith(p + "/") for p in next_payload):
            raise PackageError(f"Los datos locales colisionan con la nueva aplicación: {name}")
    snapshots = {}
    for name in every:
        data = _read(_local(current, name))
        snapshots[name] = (len(data), digest(data))

    def assert_unchanged():
        if inventory(current) != every:
            raise PackageError("La instalación cambió durante la copia; detén sus escritores")
        for name, (size, sha) in snapshots.items():
            data = _read(_local(current, name))
            if len(data) != size or digest(data) != sha:
                raise PackageError("Los datos cambiaron durante la copia; detén sus escritores")

    def populate(staging):
        for file in upcoming["files"]:
            data = _read(_local(folder, file["path"]))
            if len(data) != file["bytes"] or digest(data) != file["sha256"]:
                raise PackageError("El paquete cambió durante la actualización")
            _place(staging, file["path"], data)
        write_file(os.path.join(staging, MANIFEST), _read(os.path.join(folder, MANIFEST)))
        for name in preserved:
            data = _read(_local(current, name))
            if (len(data), digest(data)) != snapshots[name]:
                raise PackageError("Los datos cambiaron durante la copia")
            _place(staging, name, data)
        assert_unchanged()
        _verify_payload(staging, _read_manifest(staging, next_sha256))
        for name in preserved:
            if digest(_read(_local(staging, name))) != snapshots[name][1]:
                raise PackageError("La copia local no coincide con el original")

    _publish_directory(dest, populate)
    return dict(previousVersion=previous["version"], version=upcoming["version"], preservedFiles=len(preserved),
                activated=False, recovery=RECOVERY)


def _ed25519(pem, private: bool):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    data = pem.encode() if isinstance(pem, str) else pem
    try:
        key = (serialization.load_pem_private_key(data, password=None) if private
               else serialization.load_pem_public_key(data))
    except ValueError as error:
        raise PackageError("Clave no válida") from error
    expected = ed25519.Ed25519PrivateKey if private else ed25519.Ed25519PublicKey
    if not isinstance(key, expected):
        raise PackageError("La firma requiere una clave Ed25519" if private
                           else "La verificación requiere una clave pública Ed25519")
    return key


def sign_package(folder, expected_sha256, private_key) -> str:
    folder = str(folder)
    verify_package(folder, expected_sha256)
    key = _ed25519(private_key, True)
    raw = _read(os.path.join(folder, MANIFEST))
    if digest(raw) != expected_sha256.lower():
        raise PackageError("El manifiesto cambió antes de firmar")
    return base64.b64encode(key.sign(raw)).decode("ascii")


def verify_signed_package(folder, signature, public_key) -> dict:
    from cryptography.exceptions import InvalidSignature
    folder = str(folder)
    key = _ed25519(public_key, False)
    if not isinstance(signature, str) or not re.fullmatch(r"[A-Za-z0-9+/]{86}==", signature.strip()):
        raise PackageError("Firma Ed25519 no válida")
    file = os.path.join(folder, MANIFEST)
    if _is_link(file):
        raise PackageError("El manifiesto no puede ser un enlace")
    raw = _read(file)
    try:
        key.verify(base64.b64decode(signature.strip()), raw)
    except InvalidSignature as error:
        raise PackageError("La firma no corresponde al manifiesto y a la clave de confianza") from error
    sha = digest(raw)
    manifest = verify_package(folder, sha)
    return dict(version=manifest["version"], files=len(manifest["files"]), manifestSha256=sha)


def uninstall_package(folder, expected_sha256, *, offline=False) -> dict:
    if offline is not True:
        raise PackageError("Detén el panel y los escritores y confirma el modo offline antes de desinstalar")
    folder = str(folder)
    manifest = _read_manifest(folder, expected_sha256)
    remove, retained = [], []
    for file in manifest["files"]:
        target, missing = folder, False
        for segment in file["path"].split("/"):
            target = os.path.join(target, segment)
            if not os.path.lexists(target):
                missing = True
                break
            if _is_link(target):
                raise PackageError("No se desinstala a través de enlaces; conserva los datos y revisa la instalación")
        if missing:
            continue
        if not os.path.isfile(target):
            raise PackageError(f"Archivo de instalación sustituido por otro tipo: {file['path']}")
        data = _read(target)
        if len(data) != file["bytes"] or digest(data) != file["sha256"]:
            retained.append(file["path"])
        else:
            remove.append((target, file))
    for target, file in remove:
        data = _read(target)
        if _is_link(target) or len(data) != file["bytes"] or digest(data) != file["sha256"]:
            raise PackageError("La instalación cambió durante la desinstalación; no continúes con escritores activos")
        os.unlink(target)
    return dict(version=manifest["version"], removed=len(remove), retained=retained,
                preserved="Registro, credenciales, proyectos, archivos no declarados y manifiesto conservados; "
                          "no se eliminan carpetas ni accesos directos.")


USAGE = ("Uso: python -m factory_core.offline_package build origen destino | verify paquete sha256 | "
         "install paquete destino sha256 | uninstall instalacion sha256 --offline | "
         "sign paquete sha256 clave-privada firma-externa | verify-signed paquete firma-externa "
         "clave-publica-confiable | prepare-update instalacion paquete destino sha256-actual sha256-nuevo --offline")


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv) + [None] * 7
    action, source, destination, sha, extra, next_sha, offline = args[:7]
    try:
        if action == "build" and source and destination and not sha:
            result = build_package(source, destination)
        elif action == "verify" and source and destination and not sha:
            manifest = verify_package(source, destination)
            result = dict(version=manifest["version"], files=len(manifest["files"]))
        elif action == "install" and source and destination and sha:
            result = install_package(source, destination, sha)
        elif action == "uninstall" and source and destination and sha == "--offline":
            result = uninstall_package(source, destination, offline=True)
        elif (action == "prepare-update" and source and destination and sha and extra and next_sha
              and offline == "--offline"):
            result = prepare_update(source, destination, sha, extra, next_sha, offline=True)
        elif action == "sign" and source and destination and sha and extra:
            signature_file = _new_destination(extra, source)
            signature = sign_package(source, destination, _read(sha))
            write_file(signature_file, (signature + "\n").encode("ascii"))
            result = dict(signed=True)
        elif action == "verify-signed" and source and destination and sha and not extra:
            result = verify_signed_package(source, _read(destination).decode("utf-8"), _read(sha))
        else:
            raise PackageError(USAGE)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (PackageError, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
