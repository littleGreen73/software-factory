import re
from decimal import Decimal, InvalidOperation

from factory_core.configuration import LiteralParser, TOKEN, load_configuration, parse_psd1
from factory_core.models import Configuration
from factory_core.mutations import ensure_no_mutation
from factory_core.storage import atomic_write, file_lock
from .markdown import MarkdownError, linked, local_factory
from .provider_store import INTEGRATED, ProviderStore

ROLES = ("spec_writer", "builder", "reviewer", "assistant", "vault_prompt")
LIMITS = {
    "MaxCallsPerTask": (True, 0, 10000),
    "MaxCallsPerProject": (True, 0, 1000000),
    "MaxCostUSDPerTask": (False, 0, 100000),
    "MaxCostUSDPerProject": (False, 0, 1000000),
    "MaxRounds": (True, 1, 20),
}


def literal(value):
    if type(value) is bool:
        return "$true" if value else "$false"
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    if isinstance(value, list):
        return "@(" + ", ".join(literal(item) for item in value) + ")"
    if isinstance(value, dict):
        return "@{ " + "; ".join(key + " = " + literal(item) for key, item in value.items()) + " }"
    if type(value) is int or isinstance(value, Decimal):
        return str(value)
    raise ValueError("Valor de configuracion no admitido")


def replace_settings(source: str, updates: dict, removals: tuple[str, ...] = ()) -> str:
    """Replace or remove top-level literal values, preserving other PSD1 bytes."""
    original = parse_psd1(source)
    offset = int(source.startswith("\ufeff"))
    tokens = [(match.lastgroup, match.group(), match.start() + offset, match.end() + offset)
              for match in TOKEN.finditer(source[offset:]) if match.lastgroup not in ("space", "comment")]
    position = 0
    while tokens[position][0] == "sep":
        position += 1
    position += 1  # root table
    spans, entry_spans = {}, {}
    while True:
        while tokens[position][0] == "sep":
            position += 1
        if tokens[position][1] == "}":
            end = tokens[position][2]
            break
        kind, key, key_start, _ = tokens[position]
        key = LiteralParser.string(key) if kind == "string" else key
        position += 2  # key and '=' already validated by the literal parser
        while tokens[position][0] == "sep":
            position += 1
        start = tokens[position][2]
        depth = 1 if tokens[position][0] in ("table", "array") else 0
        position += 1
        while depth:
            kind, raw, _, _ = tokens[position]
            depth += int(kind in ("table", "array")) - int(raw in ("}", ")"))
            position += 1
        spans[key.casefold()] = (start, tokens[position - 1][3])
        entry_spans.setdefault(key.casefold(), []).append((key_start, tokens[position - 1][3]))
    changes, missing = [], []
    expected = dict(original)
    removed = {key.casefold() for key in removals}
    for key, value in updates.items():
        if key.casefold() in removed:
            continue
        existing = next((name for name in original if name.casefold() == key.casefold()), None)
        expected[existing or key] = value
        if key.casefold() in spans:
            start, finish = spans[key.casefold()]
            changes.append((start, finish, literal(value)))
        else:
            missing.append(f"    {key} = {literal(value)}")
    for key in removed:
        existing = next((name for name in expected if name.casefold() == key), None)
        if existing is not None:
            del expected[existing]
        changes.extend((start, finish, "") for start, finish in entry_spans.get(key, ()))
    if missing:
        newline = "\r\n" if "\r\n" in source else "\n"
        lead = "" if source[:end].endswith(("\n", "\r")) else newline
        changes.append((end, end, lead + newline.join(missing) + newline))
    for start, finish, value in sorted(changes, reverse=True):
        source = source[:start] + value + source[finish:]
    # Decimal limits are written exactly but read back as float (e.g. 0.29).
    expected = {key: float(value) if isinstance(value, Decimal) else value for key, value in expected.items()}
    if parse_psd1(source) != expected:
        raise ValueError("El cambio de configuracion no conserva los demas ajustes")
    return source


def assigned(body: dict, valid: set[str]) -> dict:
    roles, fallback = body.get("porRol", {}), body.get("respaldo", [])
    if not isinstance(roles, dict) or set(roles) - set(ROLES) or not isinstance(fallback, list) or len(fallback) > 20:
        raise MarkdownError(400, "Asignacion de proveedores no valida")
    if any(not isinstance(value, str) or value not in valid for value in [*roles.values(), *fallback] if value):
        raise MarkdownError(400, "Proveedor desconocido")
    if any(not isinstance(value, str) for value in [*roles.values(), *fallback]):
        raise MarkdownError(400, "Asignacion de proveedores no valida")
    return dict(Providers={role: roles[role] for role in ROLES if roles.get(role)},
                ProviderFallback=[value for value in fallback if value])


def limits(body: dict) -> dict:
    values = body.get("limites")
    if not isinstance(values, dict) or set(values) - set(LIMITS):
        raise MarkdownError(400, "Limites no validos")
    result = {}
    for key, value in values.items():
        if value == "":
            continue
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise MarkdownError(400, "Limite no valido")
        try:
            if isinstance(value, str) and not re.fullmatch(r"\s*\+?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\s*", value):
                raise InvalidOperation
            number = Decimal(str(value).strip())
            integer, minimum, maximum = LIMITS[key]
            if not number.is_finite() or not minimum <= number <= maximum or (
                number != (number.to_integral_value() if integer else number.quantize(Decimal("0.01")))
            ):
                raise InvalidOperation
        except InvalidOperation:
            raise MarkdownError(400, f"{key}: limite fuera de rango o precision admitida") from None
        result[key] = int(number) if integer else number
    if not result:
        raise MarkdownError(400, "No hay limites que guardar")
    return result


def update_project(request, body: dict, operation: str):
    if set(body) - ({"project", "porRol", "respaldo"} if operation == "asignar" else {"project", "limites"}):
        raise MarkdownError(400, "Parametros de configuracion desconocidos")
    selected = request.app.state.registry.project(body.get("project"))
    engine, home = request.app.state.engine, selected.home
    global_lock = local_factory(engine) / "global-run.lock"
    state_lock, settings_lock = (local_factory(home) / name for name in ("state.lock", "configuration.lock"))
    path = home / "factory.psd1"
    if any(linked(item) for item in (global_lock, state_lock, settings_lock, path)):
        raise MarkdownError(409, "La configuracion y sus bloqueos no pueden ser enlaces")
    with file_lock(global_lock), file_lock(state_lock), file_lock(settings_lock):
        ensure_no_mutation(engine)
        if path.stat().st_size > 1_000_000:
            raise MarkdownError(413, "Configuracion demasiado grande")
        before = path.read_bytes()
        updates = assigned(body, set(INTEGRATED) | set(ProviderStore(engine).load())) if operation == "asignar" else limits(body)
        removals = tuple(key for key, value in updates.items() if operation == "asignar" and not value)
        text = replace_settings(before.decode("utf-8"), updates, removals)
        config = Configuration.model_validate(load_configuration(path).model_dump() | {
            key: float(value) if isinstance(value, Decimal) else value for key, value in updates.items()
        })
        if path.read_bytes() != before:
            raise MarkdownError(409, "La configuracion cambio; revisala de nuevo")
        atomic_write(path, text.encode("utf-8"), backup=True)
    return dict(ok=True) if operation == "asignar" else dict(limites={key: getattr(config, key) for key in LIMITS})
