"""Internal native console worker. Charged chat requires a reviewed API request."""

import hashlib
import json
import sys
from pathlib import Path

from factory_core.configuration import load_configuration
from factory_core.core import Core
from factory_core.context import context_pack
from factory_core.mutations import MutationError
from factory_core.prompts import load_prompt
from factory_core.storage import confined, file_lock


class VaultRuntimeError(ValueError):
    pass


def configuration_version(home: Path) -> str:
    path = home / "factory.psd1"
    if path.stat().st_size > 1_000_000:
        raise ValueError("Configuracion demasiado grande")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def execute(payload: dict):
    engine, home, vault = (Path(payload[key]).resolve(strict=True) for key in ("engine", "home", "vault"))
    if (home / "vault").resolve(strict=True) != vault:
        raise ValueError("La configuracion o la boveda cambio antes de ejecutar")
    config = load_configuration(home / "factory.psd1")
    action, args = payload["action"], payload["args"]
    if action in ("chat", "ask", "gendoc", "run", "vault-prompt", "import-issues"):
        from .tutorial_demo import reject_real_execution
        reject_real_execution(home)
    if action == "vault-prompt":
        from .vault_runtime import execute as execute_vault
        from .markdown import MarkdownError
        try:
            execute_vault(payload)
        except MarkdownError as error:
            raise VaultRuntimeError(str(error)) from None
        return
    if action == "import-issues":
        from .issues_import import IssuesImportError, execute as execute_import
        execute_import(payload | {"config": config})
        return
    if action == "chat":
        from .chat_runtime import execute as execute_chat
        execute_chat(payload, config)
        return
    if action == "tests":
        from .project_commands import execute_tests
        execute_tests(payload)
        return
    if action == "run":
        from .pipeline_runtime import execute as execute_pipeline
        execute_pipeline(payload)
        return
    if action == "publicar":
        from factory_core.publish_tasks import publish_tasks
        publish = args.get("modo") == "publicar"
        if publish and payload.get("confirmed") is not True:
            raise ValueError("Publicar escribe en GitHub: hay que confirmarlo")
        report = publish_tasks(Path(payload["target"]), vault, home / ".factory", config, publish=publish)
        for line in report.lines:
            print(line, flush=True)
        return
    if action in ("ask", "gendoc"):
        from .queries import execute as execute_query
        execute_query(payload)
        return
    if configuration_version(home) != payload["reviewedVersion"]:
        raise ValueError("La configuracion cambio antes de ejecutar")
    lock = confined(home, ".factory/state.lock")
    if any(path.is_symlink() or path.is_junction() for path in (home / ".factory", lock)):
        raise ValueError("Los bloqueos de consola no pueden ser enlaces")
    with file_lock(lock):
        if configuration_version(home) != payload["reviewedVersion"]:
            raise ValueError("La configuracion cambio antes de ejecutar")
        if action == "status":
            # Core.status owns this lock itself.
            pass
        elif action == "context":
            print(context_pack(vault, config))
            return
        elif action == "prompt" and args.get("agent") in ("spec_writer", "builder", "reviewer"):
            role = args["agent"]
            for path in (engine / "prompts", engine / "prompts" / (role + ".md"),
                         vault / "prompts", vault / "prompts" / (role + ".override.md")):
                if path.is_symlink() or path.is_junction():
                    raise ValueError("Los prompts no pueden ser enlaces")
                if path.is_file() and path.stat().st_size > 1_600_000:
                    raise ValueError("Prompt demasiado grande")
            prompt = load_prompt(engine, vault, role)
            print(f"version={prompt.version} hash={prompt.hash}")
            print(prompt.text)
            return
        else:
            raise ValueError("Accion de consola no admitida")
    core = Core(engine, home, vault, config, payload["version"])
    if core.state_file.exists() and core.state_file.stat().st_size > 4_000_000:
        raise ValueError("Estado demasiado grande")
    print(json.dumps(core.status(), ensure_ascii=False))


def main():
    from .chat_runtime import ChatRuntimeError
    from .issues_import import IssuesImportError
    from .project_commands import ProjectCommandError
    from .pipeline_runtime import PipelineRuntimeError
    from factory_core.core import ActiveTaskError
    from factory_core.integrity import IntegrityViolation, RestoreFailure
    from factory_core.pipeline import StageError
    from factory_core.publication import PublicationError
    from factory_core.providers import ProviderFailure, ProviderPaused
    from factory_core.repository import RepositoryError
    sys.stdout.reconfigure(encoding="utf-8", errors="strict")
    sys.stderr.reconfigure(encoding="utf-8", errors="strict")
    try:
        raw = sys.stdin.buffer.read(32769)
        if len(raw) > 32768:
            raise ValueError("Solicitud de worker demasiado grande")
        execute(json.loads(raw))
    except (ChatRuntimeError, IssuesImportError, ProjectCommandError, PipelineRuntimeError, PublicationError,
            VaultRuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 2
    except ProviderPaused as error:
        print(f"Ejecucion pausada: {error.reason}; revisa antes de reanudar.", file=sys.stderr)
        return 2
    except RestoreFailure as error:
        print(str(error), file=sys.stderr)
        print("Conserva tambien .factory/pipeline-step.pending.json; no reanudes sin recuperar la integridad.",
              file=sys.stderr)
        return 2
    except (ActiveTaskError, IntegrityViolation, StageError, ProviderFailure, RepositoryError) as error:
        print(f"Pipeline detenido ({type(error).__name__}); revisa estado, guardas y logs antes de reanudar.",
              file=sys.stderr)
        print("Si existe .factory/pipeline-step.pending.json, requiere recuperacion manual antes de ejecutar.",
              file=sys.stderr)
        return 2
    except (ValueError, OSError, TimeoutError, MutationError) as error:
        print(f"No se pudo completar la consulta nativa ({type(error).__name__}); revisa configuracion, estado y permisos.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
