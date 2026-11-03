import re
import subprocess
from pathlib import Path

from .storage import confined


class RepositoryError(RuntimeError):
    pass


class Repository:
    def __init__(self, path: Path):
        self.path = path.resolve(strict=True)
        if self.git("rev-parse", "--show-toplevel").strip() != self.path.as_posix():
            raise RepositoryError("El target debe ser la raiz de un repositorio")

    def git(self, *args: str, cwd: Path | None = None) -> str:
        result = subprocess.run(
            ["git", "--no-pager", "--literal-pathspecs", "-c", "core.fsmonitor=false",
             "-c", "core.hooksPath=", *args],
            cwd=cwd or self.path, capture_output=True, timeout=120, check=False,
        )
        if result.returncode:
            raise RepositoryError(f"Git {args[0]} fallo (codigo {result.returncode})")
        return result.stdout.decode("utf-8", errors="strict")

    def branch(self, cwd: Path | None = None) -> str:
        return self.git("symbolic-ref", "--short", "HEAD", cwd=cwd).strip()

    def head(self, cwd: Path | None = None) -> str:
        return self.git("rev-parse", "--verify", "HEAD", cwd=cwd).strip()

    def clean(self, cwd: Path | None = None):
        if self.git("status", "--porcelain=v1", "--untracked-files=all", cwd=cwd):
            raise RepositoryError("El repositorio tiene cambios pendientes")

    @staticmethod
    def task_branch(task: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", task) or ".." in task or task.endswith("."):
            raise RepositoryError("ID de tarea no valido para Git")
        return "factory/" + task

    def worktrees(self) -> dict[Path, dict[str, str]]:
        entries = {}
        current = None
        for line in self.git("worktree", "list", "--porcelain").splitlines():
            key, _, value = line.partition(" ")
            if key == "worktree":
                current = Path(value).resolve()
                entries[current] = {}
            elif key and current is not None:
                entries[current][key] = value
        return entries

    def ensure_worktree(self, work: Path, task: str, base: str) -> tuple[Path, str]:
        branch = self.task_branch(task)
        self.git("check-ref-format", "--branch", base)
        path = confined(work, task)
        entries = self.worktrees()
        if path in entries:
            if entries[path].get("branch") != "refs/heads/" + branch or not path.is_dir():
                raise RepositoryError("Registro de worktree incompatible; requiere recuperacion")
            return path, self.git("merge-base", base, branch).strip()
        if path.exists():
            raise RepositoryError("Directorio de trabajo huerfano; no se borra ni adopta automaticamente")
        if any(entry.get("branch") == "refs/heads/" + branch for entry in entries.values()):
            raise RepositoryError("La rama de tarea ya esta abierta en otro worktree")
        references = self.git("for-each-ref", "--format=%(refname)", "refs/heads/" + branch).splitlines()
        work.mkdir(parents=True, exist_ok=True)
        if "refs/heads/" + branch in references:
            self.git("worktree", "add", str(path), branch)
        else:
            self.git("worktree", "add", "-b", branch, str(path), base)
        return path, self.git("merge-base", base, branch).strip()

    def changed_files(self, worktree: Path, base_commit: str) -> list[str]:
        return [name for name in self.git(
            "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--name-only", "-z",
            base_commit, "HEAD", cwd=worktree,
        ).split("\0") if name]

    def diff(self, worktree: Path, base_commit: str) -> str:
        return self.git("diff", "--no-ext-diff", "--no-textconv", "--no-color",
                        "--no-renames", base_commit, "HEAD", cwd=worktree)

    def commit_build(self, worktree: Path, task: str, paths: list[str]):
        if self.branch(worktree) != self.task_branch(task):
            raise RepositoryError("Builder cambio la rama de trabajo")
        for path in paths:
            confined(worktree, path)
        if paths:
            self.git("add", "--all", "--", *paths, cwd=worktree)
        if self.git("diff", "--cached", "--name-only", cwd=worktree).strip():
            self.git("-c", "commit.gpgsign=false", "commit", "-m",
                     f"factory: {task}", cwd=worktree)

    def merge(self, task: str, base: str, approved_head: str, base_commit: str):
        self.clean()
        if self.branch() != base:
            raise RepositoryError("Target no esta en la rama base; no se cambia automaticamente")
        branch = self.task_branch(task)
        if self.git("rev-parse", branch).strip() != approved_head:
            raise RepositoryError("La rama cambio despues de la puerta de tests")
        if self.head() != base_commit:
            raise RepositoryError("La base cambio: revisar y ejecutar tests de nuevo")
        self.git("-c", "commit.gpgsign=false", "merge", "--no-ff", branch, "-m", f"factory: {task}")
