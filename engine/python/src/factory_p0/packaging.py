"""Offline Windows feasibility probe, not an installer or trusted release."""

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
import venv
import zipfile
from pathlib import Path, PurePosixPath


class PackagingError(RuntimeError):
    pass


def smoke(executable: Path, cwd: Path) -> dict:
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith(("PYTHON", "FACTORY_"))}
    code = (
        "import json,sys,sqlite3,ssl;"
        "from factory_p0.dpapi import protect,unprotect;"
        "v='synthetic-packaging-1234';b=protect(v);"
        "assert unprotect(b)==v;"
        "print(json.dumps({'python':sys.version.split()[0],"
        "'prefix':sys.prefix,'base_prefix':sys.base_prefix,"
        "'sqlite':sqlite3.sqlite_version,'tls':ssl.OPENSSL_VERSION,"
        "'dpapi':True}))"
    )
    try:
        result = subprocess.run(
            [str(executable.resolve()), "-I", "-c", code], cwd=cwd, env=env,
            capture_output=True, encoding="utf-8", errors="replace",
            timeout=60, check=True,
        )
        return json.loads(result.stdout)
    except (subprocess.SubprocessError, json.JSONDecodeError) as error:
        raise PackagingError("Isolated runtime/DPAPI smoke failed; this is not a usable package") from error


def build_embedded(archive: Path, expected_sha256: str, destination: Path) -> dict:
    if os.name != "nt":
        raise PackagingError("The embedded Windows probe requires Windows")
    if destination.exists() or destination.is_symlink():
        raise PackagingError("Destination must not exist; no upgrade or overwrite is allowed")
    if len(expected_sha256) != 64 or any(c not in "0123456789abcdefABCDEF" for c in expected_sha256):
        raise PackagingError("An independently verified SHA-256 is required")
    with archive.open("rb") as source:
        checksum = hashlib.file_digest(source, "sha256").hexdigest()
    if checksum != expected_sha256.lower():
        raise PackagingError("Runtime archive checksum mismatch")
    with zipfile.ZipFile(archive) as bundle:
        entries = bundle.infolist()
        if sum(entry.file_size for entry in entries) > 512 * 1024 * 1024:
            raise PackagingError("Runtime archive exceeds 512 MiB")
        seen = set()
        for entry in entries:
            original = entry.orig_filename
            path = PurePosixPath(original)
            raw_parts = original.removesuffix("/").split("/")
            mode = entry.external_attr >> 16
            key = entry.filename.casefold().rstrip("/")
            if (not path.parts or path.is_absolute() or "\\" in original or "\0" in original
                    or any(part in ("", ".", "..") for part in raw_parts) or ":" in original
                    or any(part.rstrip(" .") != part or part.split(".")[0].upper() in {
                        "CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                        *(f"LPT{i}" for i in range(1, 10)),
                    } for part in path.parts)
                    or stat.S_ISLNK(mode) or key in seen):
                raise PackagingError("Unsafe or duplicate runtime archive entry")
            seen.add(key)
        names = set(bundle.namelist())
        pth = [name for name in names if name.startswith("python") and name.endswith("._pth") and "/" not in name]
        if "python.exe" not in names or len(pth) != 1:
            raise PackagingError("Expected an official embeddable runtime layout")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="factory-p0-package-", dir=destination.parent) as temporary:
            staged = Path(temporary) / "bundle"
            runtime = staged / "runtime"
            bundle.extractall(runtime)
            app = staged / "app"
            app.mkdir()
            shutil.copytree(Path(__file__).parent, app / "factory_p0",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            path_file = runtime / pth[0]
            lines = path_file.read_text(encoding="utf-8-sig").splitlines()
            isolated = [line for line in lines if line and not line.startswith("#")]
            if any(line == "import site" for line in isolated):
                isolated.remove("import site")
            if any("import " in line or Path(line).is_absolute() or ":" in line or ".." in Path(line).parts for line in isolated):
                raise PackagingError("Unexpected executable or external path in runtime configuration")
            path_file.write_text("\n".join(isolated + ["../app"]) + "\n", encoding="utf-8")
            report = smoke(runtime / "python.exe", staged)
            report.update({
                "mode": "embedded-isolated-app", "runtime_sha256": expected_sha256.lower(),
                "clean_windows_verified": False, "trusted_release": False,
                "venv_supported": False, "production_engine": "ps",
            })
            (staged / "probe.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            staged.rename(destination)
            # Re-run after relocation: portable mode must not rely on the staging prefix.
            relocated = smoke(destination / "runtime" / "python.exe", destination)
            if Path(relocated["prefix"]).resolve() != (destination / "runtime").resolve():
                raise PackagingError("Embedded runtime retained an external/staging prefix")
            report.update(relocated)
            report["relocated"] = True
            (destination / "probe.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            return report


def probe_venv(destination: Path) -> dict:
    if os.name != "nt":
        raise PackagingError("This probe targets Windows")
    if destination.exists() or destination.is_symlink():
        raise PackagingError("Venv destination must not exist")
    venv.EnvBuilder(with_pip=False, symlinks=False).create(destination)
    site = destination / "Lib" / "site-packages"
    shutil.copytree(Path(__file__).parent, site / "factory_p0",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    report = smoke(destination / "Scripts" / "python.exe", destination)
    if report["prefix"] == report["base_prefix"]:
        raise PackagingError("Interpreter is not using a virtual environment")
    return {**report, "mode": "standard-venv", "portable": False, "clean_windows_verified": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["embedded", "venv"])
    parser.add_argument("destination", type=Path)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    if args.mode == "embedded":
        if not args.archive or not args.sha256:
            parser.error("embedded requires --archive and --sha256 from an independently verified source")
        result = build_embedded(args.archive, args.sha256, args.destination)
    else:
        result = probe_venv(args.destination)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
