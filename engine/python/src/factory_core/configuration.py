import math
import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from .models import Configuration
from .storage import read_json

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,40}")
TOKEN = re.compile(
    r"(?P<space>[ \t]+)|(?P<comment>\#[^\r\n]*|<\#.*?\#>)|"
    r"(?P<sep>[\r\n;]+)|(?P<table>@\{)|(?P<array>@\()|"
    r"(?P<string>'(?:''|[^'])*'|\"(?:`.|[^\"`])*\")|"
    r"(?P<constant>\$(?:true|false|null)\b)|"
    r"(?P<number>[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|"
    r"(?P<word>[A-Za-z_][A-Za-z0-9_-]*)|(?P<symbol>[}=,)])",
    re.S | re.I,
)


class ConfigurationError(ValueError):
    pass


class LiteralParser:
    """Only PSD1 data literals; never evaluate PowerShell or interpolate strings."""

    def __init__(self, source: str):
        if len(source) > 1_000_000:
            raise ConfigurationError("Configuracion demasiado grande")
        self.tokens = []
        cursor = 0
        source = source.removeprefix("\ufeff")
        while cursor < len(source):
            token = TOKEN.match(source, cursor)
            if token is None:
                raise ConfigurationError("Sintaxis PSD1 no literal o no admitida")
            cursor = token.end()
            if token.lastgroup not in ("space", "comment"):
                self.tokens.append((token.lastgroup, token.group()))
        self.tokens.append(("end", ""))
        self.position = 0

    def peek(self):
        return self.tokens[self.position]

    def take(self, expected: str | None = None):
        token = self.peek()
        if token[0] == "end" or expected is not None and token[1] != expected:
            raise ConfigurationError("Estructura PSD1 incompleta o no admitida")
        self.position += 1
        return token

    def separators(self):
        while self.peek()[0] == "sep":
            self.take()

    @staticmethod
    def string(raw: str) -> str:
        if raw.startswith("'"):
            return raw[1:-1].replace("''", "'")
        text, index = "", 1
        escapes = {"n": "\n", "r": "\r", "t": "\t", "`": "`", '"': '"', "$": "$"}
        while index < len(raw) - 1:
            char = raw[index]
            if char == "$":
                raise ConfigurationError("Interpolacion PSD1 no permitida; usa comillas simples")
            if char == "`":
                index += 1
                if raw[index] not in escapes:
                    raise ConfigurationError("Escape PSD1 no admitido")
                char = escapes[raw[index]]
            text += char
            index += 1
        return text

    def value(self, depth: int = 0):
        if depth > 64:
            raise ConfigurationError("Configuracion demasiado anidada")
        kind, raw = self.take()
        if kind == "string":
            return self.string(raw)
        if kind == "constant":
            return {"$true": True, "$false": False, "$null": None}[raw.lower()]
        if kind == "number":
            value = float(raw) if re.search(r"[.eE]", raw) else int(raw)
            if isinstance(value, float) and not math.isfinite(value):
                raise ConfigurationError("Numero PSD1 no finito")
            return value
        if kind == "array":
            values = []
            self.separators()
            while self.peek()[1] != ")":
                values.append(self.value(depth + 1))
                if self.peek()[1] == ",":
                    self.take(",")
                elif self.peek()[0] != "sep" and self.peek()[1] != ")":
                    raise ConfigurationError("Separador de array PSD1 no valido")
                self.separators()
            self.take(")")
            return values
        if kind == "table":
            values, keys = {}, set()
            self.separators()
            while self.peek()[1] != "}":
                key_kind, key = self.take()
                if key_kind not in ("word", "string"):
                    raise ConfigurationError("Clave PSD1 no valida")
                key = self.string(key) if key_kind == "string" else key
                if key.casefold() in keys:
                    raise ConfigurationError("Clave PSD1 duplicada")
                keys.add(key.casefold())
                self.take("=")
                self.separators()
                values[key] = self.value(depth + 1)
                if self.peek()[0] != "sep" and self.peek()[1] != "}":
                    raise ConfigurationError("Separador de tabla PSD1 no valido")
                self.separators()
            self.take("}")
            return values
        raise ConfigurationError("Solo se admiten valores PSD1 literales")

    def parse(self) -> dict:
        self.separators()
        result = self.value()
        self.separators()
        if not isinstance(result, dict) or self.peek()[0] != "end":
            raise ConfigurationError("Se necesita una unica tabla PSD1 literal")
        return result


def parse_psd1(source: str) -> dict:
    return LiteralParser(source).parse()


def load_configuration(path: Path) -> Configuration:
    if path.stat().st_size > 1_000_000:
        raise ConfigurationError("Configuracion demasiado grande")
    values = parse_psd1(path.read_text(encoding="utf-8-sig"))
    canonical = {key.casefold(): key for key in Configuration.model_fields}
    values = {canonical.get(key.casefold(), key): value for key, value in values.items()}
    for key in ("Providers", "Models", "ProviderModels"):
        if isinstance(values.get(key), dict):
            values[key] = {name.casefold(): value for name, value in values[key].items()}
    try:
        return Configuration.model_validate(values)
    except ValidationError:
        raise ConfigurationError("Configuracion no valida; revisa sus tipos y limites") from None


@dataclass(frozen=True)
class Project:
    name: str
    home: Path
    vault: Path
    target: Path
    config: Configuration

    @property
    def work(self) -> Path:
        return self.home / "work"


class ProjectRegistry:
    def __init__(self, path: Path):
        self.path = path

    def entries(self) -> dict[str, str]:
        values = read_json(self.path) if self.path.exists() else {}
        if not isinstance(values, dict) or any(
            not NAME.fullmatch(name) or not isinstance(home, str)
            or not Path(home).is_absolute() for name, home in values.items()
        ):
            raise ConfigurationError("Registro de proyectos no valido")
        if len({name.casefold() for name in values}) != len(values):
            raise ConfigurationError("Nombres de proyecto ambiguos")
        return values

    def project(self, name: str) -> Project:
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise ConfigurationError("Nombre de proyecto no valido")
        entries = self.entries()
        if name not in entries:
            raise FileNotFoundError("Proyecto no registrado")
        home = Path(entries[name]).resolve(strict=True)
        config = load_configuration(home / "factory.psd1")
        vault = (home / "vault").resolve(strict=True)
        if not vault.is_dir():
            raise ConfigurationError("Falta la boveda del proyecto")
        return Project(name, home, vault, home / "target", config)
