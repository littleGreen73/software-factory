import json
import re


_FIELDS = {
    "triaje": ("tier", "motivo", "evidencias", "dudas"),
    "documentation": ("audiencia", "documentos", "dudas"),
    "release_manager": ("version", "tipo", "notas", "bloqueos"),
    "knowledge_curator": ("lecciones", "propuestas", "dudas"),
}
_SEMVER = r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"


def _reject_constant(value):
    raise ValueError(f"Constante JSON no valida: {value}")


def validate_advice(agent: str, text: str) -> dict:
    if agent not in _FIELDS:
        raise ValueError("Asesor no disponible")
    try:
        if len(text.encode("utf-8")) > 200_000:
            raise ValueError("La respuesta del asesor es demasiado grande")
    except UnicodeEncodeError:
        raise ValueError("La respuesta del asesor no contiene Unicode valido") from None
    try:
        result = json.loads(text, parse_constant=_reject_constant)
    except (json.JSONDecodeError, TypeError) as error:
        raise ValueError("El asesor no devolvio JSON valido") from error
    fields = _FIELDS[agent]
    if not isinstance(result, dict) or set(result) != set(fields):
        raise ValueError("La respuesta del asesor no cumple su contrato")

    arrays = {
        key: value for key, value in result.items()
        if key in {"evidencias", "dudas", "documentos", "notas", "bloqueos",
                   "lecciones", "propuestas"}
    }
    if any(not isinstance(value, list) or any(
            not isinstance(item, str) or not item.strip() for item in value)
           for value in arrays.values()):
        raise ValueError("Las listas del asesor deben contener solo textos no vacios")

    if agent == "triaje":
        if type(result["tier"]) is not int or result["tier"] not in range(4):
            raise ValueError("El tier debe ser un entero entre 0 y 3")
        if not isinstance(result["motivo"], str) or not result["motivo"].strip():
            raise ValueError("El motivo del triaje no puede estar vacio")
        if not result["evidencias"]:
            raise ValueError("El triaje debe citar evidencias")
    elif agent == "documentation":
        audience = result["audiencia"]
        if not isinstance(audience, str) or audience not in {"interna", "externa", "ambas"} \
                or not result["documentos"]:
            raise ValueError("La propuesta documental no cumple su contrato")
    elif agent == "release_manager":
        version, kind = result["version"], result["tipo"]
        stable = isinstance(version, str) and re.fullmatch(_SEMVER, version)
        candidate = isinstance(version, str) and re.fullmatch(_SEMVER + r"-rc\.(0|[1-9][0-9]*)", version)
        if not isinstance(kind, str) or not result["notas"] or not (
                kind == "estable" and stable and not result["bloqueos"]
                or kind == "rc" and candidate):
            raise ValueError("La recomendacion de release no cumple su contrato")
    elif not result["lecciones"] and not result["dudas"]:
        raise ValueError("El curador debe devolver lecciones o dudas")
    return result
