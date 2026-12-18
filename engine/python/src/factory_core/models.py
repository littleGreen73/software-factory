import math
import re
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CounterInt = Annotated[int, Field(strict=True, ge=0)]
Amount = Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]
Risk = Literal["bajo", "alto"]
Stage = Literal["spec", "build", "review", "gate", "finish", "block"]


class CoreModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)


class Task(CoreModel):
    path: str
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    phase: CounterInt | None = None
    urgent: bool = False
    waiting: bool = False
    manual: bool = False
    owner: str = ""
    dependencies: list[str] = Field(default_factory=list)
    risk: Risk = "bajo"
    spec: str | None = None


class Spec(CoreModel):
    path: str
    approved: bool


class State(CoreModel):
    # Preserve pipeline metadata written by PS; validate the shared control fields.
    model_config = ConfigDict(strict=True, extra="allow", validate_assignment=True)
    task: str = Field(min_length=1)
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
    declaredRisk: Risk = "bajo"
    reviewRisk: Risk | None = None
    guardRisk: Risk | None = None
    round: CounterInt = 0
    nextStage: Stage
    status: Literal["en curso", "pausada", "interrumpida"] = "en curso"
    engineVersion: str = Field(min_length=1)
    spec: str | None = None
    specSource: str | None = None

    @property
    def risk(self) -> Risk:
        return "alto" if "alto" in (self.declaredRisk, self.reviewRisk, self.guardRisk) else "bajo"


class NextEmpty(CoreModel):
    empty: Literal[True] = True
    waiting: list[str] = Field(default_factory=list)
    ajenas: CounterInt = 0
    sinProyecto: list[str] = Field(default_factory=list)
    enEspera: list[str] = Field(default_factory=list)
    manuales: list[str] = Field(default_factory=list)
    esperaFase: dict[str, str] = Field(default_factory=dict)
    esperaDepende: dict[str, str] = Field(default_factory=dict)


class NextSelected(CoreModel):
    empty: Literal[False] = False
    id: str
    risk: Risk
    spec: str | None


class Configuration(CoreModel):
    model_config = ConfigDict(strict=True, extra="allow")
    ProjectName: str = ""
    Engine: Literal["ps", "py"] = "ps"
    SharedVault: bool = False
    MaxRounds: Annotated[int, Field(strict=True, ge=1)] = 3
    MaxCallsPerProject: CounterInt = 0
    MaxCallsPerTask: CounterInt = 0
    MaxCostUSDPerProject: Amount = 0.0
    MaxCostUSDPerTask: Amount = 0.0
    Provider: str = "claude"
    Providers: dict[str, str] = Field(default_factory=dict)
    ProviderFallback: list[str] = Field(default_factory=list)
    Model: str | None = None
    Models: dict[str, str] = Field(default_factory=dict)
    ProviderModels: dict[str, str] = Field(default_factory=dict)
    AgentTimeoutSec: Annotated[int, Field(strict=True, ge=1, le=3600)] = 900
    BaseBranch: str = Field(default="main", min_length=1)
    TestCmd: str = Field(default="", max_length=10000)
    BootstrapCommand: str = Field(default="", max_length=10000)
    GateTimeoutSec: Annotated[int, Field(strict=True, ge=1, le=3600)] = 300
    VerifyFindings: bool = False
    DiffMatchesClaims: bool = True
    # Huecos ASDD (por defecto apagados: los proyectos existentes no cambian de comportamiento)
    SpecLint: Literal["no", "avisar", "bloquear"] = "no"
    SpecLintRetries: Annotated[int, Field(strict=True, ge=0, le=3)] = 1
    BaselineCheck: bool = False
    EaCoverage: Literal["no", "avisar", "bloquear"] = "no"
    MaxContextChars: Annotated[int, Field(strict=True, ge=1000, le=200000)] = 12000
    MaxDiffChars: Annotated[int, Field(strict=True, ge=1000, le=1000000)] = 40000
    ContextExclude: list[str] = Field(default_factory=lambda: ["DEC-01-Backlog-en-GitHub"])
    ProtectedPaths: list[str] = Field(default_factory=lambda: [
        ".github/*", ".env*", "package-lock.json", "factory.psd1",
    ])
    AutoPR: bool = False
    PrRemote: str = "origin"
    PrDraft: bool = True
    AutoMergeBajo: bool = False

    @field_validator("MaxCallsPerProject", "MaxCallsPerTask",
                     "MaxCostUSDPerProject", "MaxCostUSDPerTask", mode="before")
    @classmethod
    def legacy_limits(cls, value, info):
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise ValueError("Limite no valido")
        if isinstance(value, str) and not re.fullmatch(
            r"\s*\+?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\s*", value
        ):
            raise ValueError("Limite no valido")
        exact = Decimal(str(value))
        if not exact.is_finite() or exact < 0:
            raise ValueError("Limite no valido")
        if "Calls" in info.field_name:
            if exact != exact.to_integral_value():
                raise ValueError("El limite de llamadas debe ser entero")
            return int(exact)
        number = float(exact)
        if not math.isfinite(number) or (exact > 0 and number == 0):
            raise ValueError("Limite fuera del rango monetario representable")
        return number


class Counter(CoreModel):
    calls: CounterInt = 0
    costUSD: Amount = 0.0
    unknown: CounterInt = 0

    @model_validator(mode="after")
    def coherent(self):
        if self.unknown > self.calls:
            raise ValueError("Costes desconocidos superiores a llamadas")
        return self


class Budget(CoreModel):
    version: Literal[1] = 1
    total: Counter = Field(default_factory=Counter)
    tasks: dict[str, Counter] = Field(default_factory=dict)
    pending: dict[str, str] = Field(default_factory=dict)

    @field_validator("version", mode="before")
    @classmethod
    def strict_version(cls, value):
        if type(value) is not int or value != 1:
            raise ValueError("Version de presupuesto no valida")
        return value

    @model_validator(mode="after")
    def coherent(self):
        if len(self.pending) > self.total.unknown:
            raise ValueError("Reservas sin contador conservador")
        for task in set(self.pending.values()) - {""}:
            if task not in self.tasks:
                raise ValueError("Reserva sin contador de tarea")
            if list(self.pending.values()).count(task) > self.tasks[task].unknown:
                raise ValueError("Reservas sin costes desconocidos de tarea")
        if sum(c.calls for c in self.tasks.values()) > self.total.calls:
            raise ValueError("Llamadas de tareas superiores al total")
        if sum(c.unknown for c in self.tasks.values()) > self.total.unknown:
            raise ValueError("Costes desconocidos de tareas superiores al total")
        # Addition order differs between project and task ledgers.
        if sum(c.costUSD for c in self.tasks.values()) > self.total.costUSD + 1e-9:
            raise ValueError("Costes de tareas superiores al total")
        return self


class Usage(CoreModel):
    ts: str = Field(min_length=1)
    engineVersion: str = Field(min_length=1)
    task: str = ""
    agent: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    promptVersion: str = Field(min_length=1)
    promptHash: str = Field(pattern=r"^[a-f0-9]{64}$")
    retry: bool = False
    wallMs: CounterInt
    timedOut: bool = False
    measured: bool = False
    usdKnown: bool = False
    costUSD: Amount | None = None
    input: CounterInt = 0
    output: CounterInt = 0
    cacheRead: CounterInt = 0
    cacheWrite: CounterInt = 0
    premiumRequests: CounterInt | None = None
    turns: CounterInt | None = None
    apiMs: CounterInt | None = None

    @model_validator(mode="after")
    def known_cost(self):
        if self.usdKnown != (self.costUSD is not None):
            raise ValueError("USD desconocido debe conservar null, no cero")
        return self
