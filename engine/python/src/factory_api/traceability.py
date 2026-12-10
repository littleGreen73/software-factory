import re

from .records import ProjectSource, norm_phase, rf_definitions, tec_records, unique


def traceability(source: ProjectSource, status: dict | None = None) -> dict:
    requirements = {}
    lines = []
    for relative, text in source.documents.items():
        if re.fullmatch(r"02_Requisitos_y_Consultoria/REQ-[^/]*\.md", relative) and "PLANTILLA" not in relative.upper():
            lines.extend(text.splitlines())
    for definition in rf_definitions("\n".join(lines)):
        requirements.setdefault(definition["id"], dict(id=definition["id"], titulo=definition["titulo"]))
    for line in lines:
        for identifier in re.findall(r"\bRF-[0-9]+\b", line, re.ASCII):
            requirements.setdefault(identifier, dict(id=identifier, titulo=""))
    specs_by_id = {spec["id"]: spec for spec in source.specs}
    queue = {task["id"]: task for task in source.tasks
             if task["k"] in ("pending", "done", "blocked", "discarded")}
    discarded = {identifier for identifier, task in queue.items() if task["k"] == "discarded"}
    tec = [task for task in tec_records(source.documents)
           if task["id"] not in discarded and task["id"] not in source.excluded_task_ids]
    tasks = []
    for task in tec:
        refs = [dict(spec=match[1], fr=match[2]) for match in
                re.finditer(r"(SPEC-[0-9]+)(?:/(FR-[0-9]+))?", task["rf"])]
        tasks.append(dict(id=task["id"], titulo=task["titulo"], fase=norm_phase(task["fase"]),
                          faseNombre=task["fase"], origen="TEC", entorno=task["entorno"], refs=refs,
                          rf=re.findall(r"RF-[0-9]+", task["rf"]),
                          cola=queue[task["id"]]["k"] if task["id"] in queue else "sin enviar",
                          depende=task.get("depende") or ""))
    in_tec = {task["id"] for task in tec}
    for identifier, task in queue.items():
        if identifier in in_tec or identifier in discarded:
            continue
        refs = [dict(spec=task["spec"], fr=None)] if task["spec"] else []
        tasks.append(dict(id=identifier, titulo=task["titulo"], fase=None, faseNombre="",
                          origen="cola", refs=refs, rf=[], cola=task["k"]))
    for task in tasks:
        if not task["fase"] and task["origen"] == "cola" and task["refs"]:
            task["fase"] = specs_by_id.get(task["refs"][0]["spec"], {}).get("fase")
        task["hecha"] = task["cola"] == "done"
    phases = {}
    def phase(code, name=""):
        key = code or "SIN-FASE"
        if key not in phases:
            phases[key] = dict(codigo=key, nombre=name or ("Sin fase asignada" if key == "SIN-FASE" else key),
                               rf={}, specs=[], tareas=[])
        result = phases[key]
        if name and result["nombre"] == key:
            result["nombre"] = name
        return result
    for item in (status or {}).get("fases", []):
        if item["codigo"]:
            phase(item["codigo"], item["nombre"])
    for task in tasks:
        if task["fase"]:
            phase(task["fase"], task["faseNombre"])
    for spec in source.specs:
        if spec["fase"] and not spec["factory"]:
            phase(spec["fase"], spec["faseRaw"])
    related = {}
    for task in tasks:
        for ref in task["refs"]:
            related.setdefault(ref["spec"], []).append((task, ref["fr"]))
    specs = []
    for spec in source.specs:
        matches = related.get(spec["id"], [])
        covered = {ref for _, ref in matches if ref}
        identifiers = unique(task["id"] for task, _ in matches)
        task_by_id = {task["id"]: task for task, _ in matches}
        summaries = [{key: task_by_id[identifier][key] for key in ("id", "titulo", "hecha", "cola", "fase")}
                     for identifier in identifiers]
        specs.append(dict(spec, tareas=summaries, frSinTarea=[fr for fr in spec["frs"] if fr not in covered]))
    for spec in specs:
        if not spec["factory"]:
            item = phase(spec["fase"], spec["faseRaw"])
            item["specs"].append(spec["id"])
            item["rf"].update(dict.fromkeys(spec["rf"]))
    for task in tasks:
        phase(task["fase"], task["faseNombre"])["tareas"].append(task["id"])
    gaps = []
    def gap(kind, level, text, ref):
        gaps.append(dict(tipo=kind, nivel=level, texto=text, ref=ref))
    with_spec = {ref for spec in specs if not spec["factory"] for ref in spec["rf"]}
    for ref in requirements.values():
        if ref["id"] not in with_spec:
            title = " · " + ref["titulo"] if ref["titulo"] else ""
            gap("rf-sin-spec", "warn", f'{ref["id"]}{title} no tiene ninguna spec', ref["id"])
    for spec in specs:
        if spec["factory"]:
            continue
        sid, title = spec["id"], spec["titulo"]
        if not spec["rf"]:
            gap("spec-sin-rf", "warn", f"{sid} · {title} no declara su requisito (RF)", sid)
        for ref in spec["rf"]:
            if requirements and ref not in requirements:
                gap("rf-inexistente", "warn", f"{sid} cita {ref}, que no está en el REQ", sid)
        if not spec["fase"]:
            gap("spec-sin-fase", "info", f"{sid} · {title} no declara su fase", sid)
        if spec["aprobada"] and not spec["tareas"]:
            gap("spec-sin-tareas", "warn", f"{sid} · {title} está aprobada pero no tiene tareas", sid)
        if spec["aprobada"] and spec["tareas"] and spec["frSinTarea"]:
            gap("fr-sin-tarea", "info", f'{sid}: {", ".join(spec["frSinTarea"])} sin tarea que los cite', sid)
        for task in spec["tareas"]:
            if spec["fase"] and task["fase"] and task["fase"] != spec["fase"]:
                gap("tarea-fase-distinta", "warn",
                    f'{task["id"]} está en la fase {task["fase"]} pero su {sid} es de la {spec["fase"]}', task["id"])
    for task in tasks:
        tid = task["id"]
        if not task["refs"] and not task["rf"]:
            gap("tarea-sin-rf", "warn", f'{tid} · {task["titulo"]} no cita ni RF ni spec', tid)
        elif not task["refs"]:
            gap("tarea-sin-spec", "info", f'{tid} cita {", ".join(task["rf"])} pero ninguna spec', tid)
        for ref in task["refs"]:
            spec = specs_by_id.get(ref["spec"])
            if spec is None:
                gap("spec-inexistente", "bad", f'{tid} cita {ref["spec"]}, que no existe', tid)
            elif ref["fr"] and ref["fr"] not in spec["frs"]:
                gap("fr-inexistente", "warn",
                    f'{tid} cita {ref["spec"]}/{ref["fr"]}, que no existe en la spec', tid)
    gaps.sort(key=lambda item: {"bad": 0, "warn": 1, "info": 2}[item["nivel"]])
    task_by_id = {task["id"]: task for task in tasks}
    spec_by_id = {spec["id"]: spec for spec in specs}
    summaries = []
    for item in phases.values():
        declared = any(entry["codigo"] == item["codigo"] for entry in (status or {}).get("fases", []))
        if not (item["rf"] or item["specs"] or item["tareas"] or declared):
            continue
        summaries.append(dict(codigo=item["codigo"], nombre=item["nombre"], rf=list(item["rf"]),
                              specs=dict(total=len(item["specs"]), ids=item["specs"],
                                         aprobadas=sum(spec_by_id[sid]["aprobada"] for sid in item["specs"])),
                              tareas=dict(total=len(item["tareas"]), ids=item["tareas"],
                                          hechas=sum(task_by_id[tid]["hecha"] for tid in item["tareas"]))))
    refs = [dict(ref, specs=[spec["id"] for spec in specs
                            if not spec["factory"] and ref["id"] in spec["rf"]]) for ref in requirements.values()]
    return dict(fases=summaries, rf=refs, specs=specs, tareas=tasks, huecos=gaps,
                autogeneradas=sum(spec["factory"] for spec in specs),
                resumen=dict(rf=len(requirements), specs=sum(not spec["factory"] for spec in specs),
                             specsAprobadas=sum(not spec["factory"] and spec["aprobada"] for spec in specs),
                             tareas=len(tasks), tareasHechas=sum(task["hecha"] for task in tasks), huecos=len(gaps)))
