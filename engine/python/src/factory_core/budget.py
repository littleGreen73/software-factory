import math
from pathlib import Path
from uuid import uuid4

from .models import Budget, Configuration, Counter
from .storage import confined, file_lock, read_json, write_json


class BudgetExceeded(RuntimeError):
    """A caller must persist a pause, never invoke a provider after this exception."""


class BudgetLedger:
    def __init__(self, directory: Path, timeout: float = 5):
        self.directory = directory.resolve()
        self.timeout = timeout

    def _read(self) -> Budget:
        path = confined(self.directory, "budget.json")
        if not path.exists():
            return Budget()
        raw = read_json(path)
        if not isinstance(raw, dict) or not {"version", "total", "tasks", "pending"} <= raw.keys():
            raise ValueError("Estado del presupuesto no valido; no se reiniciara")
        if not isinstance(raw["tasks"], dict):
            raise ValueError("Mapa de tareas no valido")
        for counter in [raw["total"], *raw["tasks"].values()]:
            if not isinstance(counter, dict) or not {"calls", "costUSD", "unknown"} <= counter.keys():
                raise ValueError("Contadores del presupuesto no validos")
        return Budget.model_validate(raw)

    def read(self) -> Budget:
        with file_lock(confined(self.directory, "budget.lock"), self.timeout):
            return self._read()

    def _write(self, budget: Budget):
        value = Budget.model_validate(budget.model_dump())
        write_json(confined(self.directory, "budget.json"), value.model_dump(), backup=True)

    def reserve(self, config: Configuration, task: str = "") -> str:
        config = Configuration.model_validate(config.model_dump())
        with file_lock(confined(self.directory, "budget.lock"), self.timeout):
            value = self._read()
            counters = [(value.total, config.MaxCallsPerProject, config.MaxCostUSDPerProject)]
            if task:
                value.tasks.setdefault(task, Counter())
                counters.append((value.tasks[task], config.MaxCallsPerTask, config.MaxCostUSDPerTask))
            for counter, calls, cost in counters:
                if calls > 0 and counter.calls >= calls:
                    raise BudgetExceeded("Presupuesto: limite de llamadas alcanzado")
                if cost > 0 and (counter.unknown > 0 or counter.costUSD >= cost):
                    raise BudgetExceeded("Presupuesto: coste alcanzado o desconocido")
            reservation = uuid4().hex
            pending = dict(value.pending, **{reservation: task})
            tasks = dict(value.tasks)
            total = Counter(calls=value.total.calls + 1, unknown=value.total.unknown + 1,
                            costUSD=value.total.costUSD)
            if task:
                counter = tasks[task]
                tasks[task] = Counter(calls=counter.calls + 1, unknown=counter.unknown + 1,
                                      costUSD=counter.costUSD)
            self._write(Budget(total=total, tasks=tasks, pending=pending))
            return reservation

    def complete(self, reservation: str, cost: float | None):
        if cost is not None and (
            isinstance(cost, bool) or not isinstance(cost, (int, float))
            or not math.isfinite(cost) or cost < 0
        ):
            raise ValueError("Coste de proveedor no valido")
        with file_lock(confined(self.directory, "budget.lock"), self.timeout):
            value = self._read()
            if reservation not in value.pending:
                raise ValueError("Reserva inexistente o ya completada")
            pending = dict(value.pending)
            task = pending.pop(reservation)
            tasks = dict(value.tasks)
            total = value.total
            if cost is not None:
                total = Counter(calls=total.calls, unknown=total.unknown - 1,
                                costUSD=total.costUSD + cost)
                if task:
                    counter = tasks[task]
                    tasks[task] = Counter(calls=counter.calls, unknown=counter.unknown - 1,
                                          costUSD=counter.costUSD + cost)
            self._write(Budget(total=total, tasks=tasks, pending=pending))
