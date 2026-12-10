import os
import subprocess
import sys
from pathlib import Path

from factory_core.configuration import load_configuration
from factory_core.core import Core
from factory_core.providers import stop_process
from .console_worker import configuration_version
from .markdown import linked, local_factory


class ProjectCommandError(ValueError):
    pass


def execute_tests(payload: dict):
    home, engine, vault = (Path(payload[key]).resolve(strict=True) for key in ("home", "engine", "vault"))
    directory = local_factory(home)
    if any(linked(path) for path in (directory / "state.lock",
                                    local_factory(engine) / "global-run.lock", home / "target")):
        raise ProjectCommandError("Los bloqueos y target de tests no pueden ser enlaces")
    config = load_configuration(home / "factory.psd1")
    service = Core(engine, home, vault, config, payload["version"])
    with service.operation():
        if payload.get("confirmed") is not True:
            raise ProjectCommandError("Los tests requieren revision y confirmacion explicitas")
        if configuration_version(home) != payload["reviewedVersion"]:
            raise ProjectCommandError("La configuracion cambio desde la revision")
        config = load_configuration(home / "factory.psd1")
        if not config.TestCmd.strip():
            raise ProjectCommandError("Falta TestCmd explicito; no se ejecutan tests ficticios")
        target = home / "target"
        if not target.is_dir():
            raise ProjectCommandError("Falta el repositorio target del proyecto")
        command = (subprocess.list2cmdline([os.environ.get("ComSpec", r"C:\Windows\System32\cmd.exe")])
                   + ' /d /s /c "' + config.TestCmd + '"'
                   if os.name == "nt" else ["/bin/sh", "-c", config.TestCmd])
        print("Ejecutando TestCmd configurado; no certifica una puerta del pipeline.", flush=True)
        process = subprocess.Popen(command, cwd=target, stdout=sys.stdout, stderr=sys.stderr,
                                   start_new_session=os.name != "nt")
        try:
            process.wait(timeout=config.GateTimeoutSec)
        except subprocess.TimeoutExpired:
            stop_process(process)
            raise ProjectCommandError("Los tests superaron GateTimeoutSec; proceso propio detenido") from None
        except BaseException:
            stop_process(process)
            raise
        if process.returncode:
            raise ProjectCommandError(f"Tests fallidos (codigo {process.returncode}); no se avanza ninguna etapa")
        print("Tests finalizados correctamente; estado del pipeline sin cambios.", flush=True)
