from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path
from threading import local
from time import monotonic
from typing import Callable

from .budget import BudgetExceeded, BudgetLedger
from .models import Configuration, State, Usage
from .mutations import ensure_no_mutation
from .selection import SPECS, TASKS, select_next
from .storage import append_text, confined, file_lock, read_json, write_json


class ActiveTaskError(RuntimeError):
    pass


class Core:
    """Offline control operations; no provider, git, approve or completion action."""

    def __init__(self, engine: Path, project: Path, vault: Path,
                 config: Configuration, version: str, *, operation_check: Callable[[], None] | None = None):
        self.engine = engine.resolve()
        self.project = project.resolve()
        self.vault = vault.resolve()
        self.config = config
        self.version = version
        self.state_file = confined(self.project, ".factory/state.json")
        self._ownership = local()
        self.operation_check = operation_check

    @contextmanager
    def _operation_lock(self, path: Path, timeout: float | None = 5):
        if self.operation_check is None:
            with file_lock(path, timeout=timeout):
                yield
            return
        deadline = monotonic() + timeout if timeout is not None else None
        with ExitStack() as stack:
            while True:
                self.operation_check()
                try:
                    stack.enter_context(file_lock(path, timeout=0.1))
                    break
                except TimeoutError:
                    if deadline is not None and monotonic() >= deadline:
                        raise
            self.operation_check()
            yield

    @contextmanager
    def operation(self):
        if getattr(self._ownership, "held", False):
            yield
            return
        with self._operation_lock(confined(self.engine, ".factory/global-run.lock"), timeout=None):
            with self._operation_lock(confined(self.project, ".factory/state.lock")):
                ensure_no_mutation(self.engine)
                self._ownership.held = True
                try:
                    yield
                finally:
                    self._ownership.held = False

    @contextmanager
    def _state_guard(self):
        if getattr(self._ownership, "held", False):
            yield
        else:
            with file_lock(confined(self.project, ".factory/state.lock")):
                yield

    def _read_state(self) -> State | None:
        ensure_no_mutation(self.engine)
        if not self.state_file.exists():
            return None
        state = State.model_validate(read_json(self.state_file))
        task = Path(state.task).resolve()
        pending = confined(self.vault, TASKS + "pending")
        if not task.is_relative_to(pending) or task.parent != pending:
            raise ValueError("Estado con tarea fuera de pending de esta boveda")
        if state.spec:
            confined(self.vault, state.spec)
        return state

    def _save_state(self, state: State):
        state = State.model_validate(state.model_dump())
        write_json(self.state_file, state.model_dump(exclude_none=True), backup=True)

    def status(self) -> dict:
        with self._state_guard():
            state = self._read_state()
            return state.model_dump(exclude_none=True) if state else {"none": True}

    def next(self) -> dict:
        with self.operation():
            active = self._read_state()
            if active:
                raise ActiveTaskError(f"Reanuda la tarea activa {active.id}; no se sustituira")
            documents = {}
            for relative in [TASKS + name for name in
                             ("pending", "blocked", "waiting", "done", "discarded")] + [SPECS]:
                directory = confined(self.vault, relative)
                if not directory.exists():
                    continue
                for path in directory.iterdir():
                    if path.suffix.lower() != ".md":
                        continue
                    relative_path = str(path.relative_to(self.vault))
                    source = confined(self.vault, relative_path)
                    documents[relative_path] = source.read_text(encoding="utf-8-sig")
            result, state = select_next(documents, self.config, self.version, str(self.vault))
            if state:
                self._save_state(state)
            return result.model_dump()

    def pause(self, reason: str, detail: str = "") -> dict:
        if not reason.strip():
            raise ValueError("La pausa exige motivo explicito")
        with self.operation():
            state = self._read_state()
            if state is None:
                raise ActiveTaskError("No hay tarea activa para pausar")
            self._pause(state, reason, detail)
            return dict(paused=True, reason=reason, detail=detail,
                        stage=state.nextStage, status=state.status)

    def _pause(self, state: State, reason: str, detail: str):
        state.status = "interrumpida" if reason == "timeout" else "pausada"
        state.pauseReason = reason
        state.pauseDetail = detail
        state.pausedAt = datetime.now().isoformat(timespec="seconds")
        self._save_state(state)

    def reserve_call(self) -> str:
        with self.operation():
            state = self._read_state()
            if state is None or state.status != "en curso":
                raise ActiveTaskError("Se necesita una tarea activa reanudada para reservar")
            try:
                return BudgetLedger(confined(self.project, ".factory")).reserve(self.config, state.id)
            except BudgetExceeded as error:
                self._pause(state, "presupuesto", str(error))
                raise

    def resume(self) -> dict:
        with self.operation():
            state = self._read_state()
            if state is None:
                raise ActiveTaskError("No hay tarea activa para reanudar")
            state.status = "en curso"
            self._save_state(state)
            return state.model_dump(exclude_none=True)

    def record_usage(self, record: Usage):
        record = Usage.model_validate(record.model_dump())
        with self.operation():
            path = confined(self.project, ".factory/usage.jsonl")
            append_text(path, record.model_dump_json() + "\n")

    def record_event(self, task: str, text: str):
        """Append an audit event, never a fabricated completion."""
        if not text.strip() or "\n" in task or "\r" in task:
            raise ValueError("Evento de bitacora invalido")
        date = datetime.now().isoformat(timespec="seconds")
        with self.operation():
            entry = f"\n#### [{date}] - {task}\n- Motor: v{self.version}\n{text}\n"
            append_text(confined(self.vault, "03_Arquitectura_y_Codigo/BITACORA.md"), entry)
            append_text(confined(self.vault, "log.md"), entry)
