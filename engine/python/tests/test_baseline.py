"""Hueco 2: tests de la rama base antes del primer builder (deuda previa)."""

import sys

from factory_core.storage import read_json

from huecos_fixture import make_pipeline

RED = f'"{sys.executable}" -c "raise SystemExit(1)"'
DIRTY = f'"{sys.executable}" -c "open(\'resto.tmp\', \'w\').write(\'x\')"'


def _builder():
    calls = []

    def respond(tools, prompt, invocation):
        if invocation.role == "builder":
            calls.append(prompt)
            tools.write_file("source.txt", "after")
            return "FICHEROS: source.txt\nRESULTADO: LISTO"
        return "VEREDICTO: OK\nRIESGO: bajo"
    return respond, calls


def test_red_base_pauses_before_the_builder_and_spends_no_round(tmp_path):
    respond, calls = _builder()
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\n", BaselineCheck=True, TestCmd=RED)
    core.next()
    result = core.step()
    assert result["paused"] is True and result["reason"] == "deuda-previa" and result["stage"] == "build"
    assert not calls
    state = core.status()
    assert state["round"] == 0 and state["status"] == "pausada" and state["baseline"]["ok"] is False
    assert (core.logs / "T-1-baseline.log").exists()
    assert read_json(core.project / ".factory" / "baseline.json")["ok"] is False


def test_red_base_is_rechecked_on_resume_and_green_is_cached(tmp_path):
    respond, calls = _builder()
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\n", BaselineCheck=True, TestCmd=RED)
    core.next()
    core.step()
    core.config = core.config.model_copy(update=dict(TestCmd=DIRTY))
    core.resume()
    result = core.step()
    assert result["ready"] is True and len(calls) == 1
    assert not (core.work / "T-1" / "resto.tmp").exists(), "los restos de los tests no llegan al builder"
    cache = read_json(core.project / ".factory" / "baseline.json")
    assert cache["ok"] is True and cache["commit"] == core.status()["baseCommit"]


def test_green_cache_skips_the_run_for_the_same_base(tmp_path):
    respond, _ = _builder()
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\n", BaselineCheck=True)
    core.next()
    base = core.repo.head()
    (core.project / ".factory").mkdir(parents=True, exist_ok=True)
    (core.project / ".factory" / "baseline.json").write_text(f'{{"commit": "{base}", "ok": true}}')
    core.config = core.config.model_copy(update=dict(TestCmd=RED))  # no se ejecuta: la cache verde manda
    result = core.step()
    assert result["ready"] is True and core.status()["baseline"] == dict(ok=True, commit=base, cache=True)


def test_off_by_default(tmp_path):
    respond, calls = _builder()
    core = make_pipeline(tmp_path, respond, task_text="id: T-1\nspec: SPEC-1\n", TestCmd=RED)
    core.next()
    assert core.step()["ready"] is True and "baseline" not in core.status()
