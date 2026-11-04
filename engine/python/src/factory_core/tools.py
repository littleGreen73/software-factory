import os
import re
import subprocess
from pathlib import Path
from typing import Literal

from .storage import atomic_write, confined

Role = Literal["spec_writer", "builder", "reviewer", "verifier",
               "chat", "triaje", "documentation", "release_manager", "knowledge_curator", "vault_prompt"]
READ_ROLES = {"spec_writer", "builder", "reviewer", "verifier", "chat",
              "triaje", "documentation", "release_manager", "knowledge_curator", "vault_prompt"}
SENSITIVE = re.compile(
    r"(^|[/\\])(?:\.git|\.factory|node_modules|\.env[^/\\]*|\.npmrc|\.pypirc|"
    r"\.git-credentials|providers\.json|credentials\.[^/\\]+|secrets?(?:\.[^/\\]+)?|\.ssh|\.aws|"
    r"id_rsa|id_ed25519)(?:$|[/\\])|\.(?:pem|pfx|p12|key)$", re.I
)
MAX_FILE = 200_000
MAX_OUTPUT = 30_000


class ToolDenied(ValueError):
    pass


class WorkspaceTools:
    def __init__(self, root: Path, role: Role, test_command: str = ""):
        if role not in READ_ROLES:
            raise ToolDenied("Rol desconocido")
        self.root = root.resolve(strict=True)
        self.role = role
        self.test_command = test_command

    def path(self, relative: str) -> Path:
        if not relative or "\0" in relative or SENSITIVE.search(relative):
            raise ToolDenied("Ruta vacia, sensible o no permitida")
        # Reject links even if they currently resolve inside: the model cannot retarget them.
        current = self.root
        for part in Path(relative.replace("\\", "/")).parts:
            current /= part
            if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
                raise ToolDenied("La herramienta no atraviesa enlaces")
        return confined(self.root, relative)

    def read_file(self, path: str) -> str:
        """Read a non-sensitive UTF-8 file in this workspace (maximum 200 KB)."""
        file = self.path(path)
        if not file.is_file() or file.stat().st_size > MAX_FILE:
            raise ToolDenied("Fichero ausente, no regular o demasiado grande")
        return file.read_text(encoding="utf-8-sig")[:MAX_OUTPUT]

    def write_file(self, path: str, content: str) -> str:
        """Write a task-related UTF-8 file. No credentials, refs or external paths."""
        if self.role not in {"builder", "spec_writer"}:
            raise ToolDenied("Este rol no puede escribir")
        if self.role == "spec_writer" and (
            not path.replace("\\", "/").startswith("02_Requisitos_y_Consultoria/specs/")
            or not path.lower().endswith(".md")
        ):
            raise ToolDenied("spec_writer solo puede escribir specs Markdown")
        file = self.path(path)
        data = content.encode("utf-8")
        if len(data) > MAX_FILE:
            raise ToolDenied("Contenido demasiado grande")
        atomic_write(file, data)
        return f"Escrito: {path}"

    def list_files(self, pattern: str = "") -> str:
        """List up to 500 non-sensitive relative files matching a substring."""
        found = []
        for directory, folders, files in os.walk(self.root, followlinks=False):
            folders[:] = [name for name in sorted(folders)
                          if not SENSITIVE.search(name)
                          and not (Path(directory) / name).is_symlink()
                          and not (hasattr(Path(directory) / name, "is_junction")
                                   and (Path(directory) / name).is_junction())]
            for name in sorted(files):
                relative = str((Path(directory) / name).relative_to(self.root))
                if SENSITIVE.search(relative) or pattern.casefold() not in relative.casefold():
                    continue
                self.path(relative)
                found.append(relative)
                if len(found) == 500:
                    return "\n".join(found)[:MAX_OUTPUT]
        return "\n".join(found)[:MAX_OUTPUT]

    def search_files(self, query: str, pattern: str = "") -> str:
        """Search literal text; no regex or command execution."""
        if not query or len(query) > 500:
            raise ToolDenied("Consulta entre 1 y 500 caracteres")
        found = []
        for relative in self.list_files(pattern).splitlines():
            path = self.path(relative)
            if path.stat().st_size > MAX_FILE:
                continue
            try:
                text = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                continue
            for number, line in enumerate(text.splitlines(), 1):
                if query in line:
                    found.append(f"{relative}:{number}:{line}")
                    if len(found) == 100:
                        return "\n".join(found)[:MAX_OUTPUT]
        return "\n".join(found)[:MAX_OUTPUT]

    def git_status(self) -> str:
        """Show status only; no log, publishing, refs or branch operations."""
        return self._git(["status", "--short"])

    def git_diff(self) -> str:
        """Show a diff excluding common credential paths; never git log."""
        names = self._git(["diff", "--no-ext-diff", "--no-textconv", "--name-only", "-z", "HEAD"])
        safe = []
        for name in names.split("\0"):
            if name and not SENSITIVE.search(name):
                self.path(name)
                safe.append(name)
        if not safe:
            return ""
        return self._git(["diff", "--no-ext-diff", "--no-textconv", "HEAD", "--", *safe])

    def _git(self, args: list[str]) -> str:
        if self.role != "builder":
            raise ToolDenied("Solo builder consulta Git; el revisor recibe evidencia fija")
        result = subprocess.run(["git", "--no-pager", "--literal-pathspecs",
                                 "-c", "core.fsmonitor=false", *args], cwd=self.root,
                                capture_output=True, timeout=30, check=False)
        if result.returncode:
            raise ToolDenied("No se pudo consultar Git")
        text = result.stdout.decode("utf-8", errors="replace")
        if len(text) > MAX_OUTPUT:
            raise ToolDenied("Salida Git demasiado grande; reduce el cambio antes de revisarlo")
        return text

    def functions(self) -> list:
        functions = [self.read_file, self.list_files, self.search_files]
        if self.role in {"builder", "spec_writer"}:
            functions.append(self.write_file)
        if self.role == "builder":
            functions.extend([self.git_status, self.git_diff])
        return functions
