"""Paridad de console.test.js contra la consola nativa Python."""
import json
import shutil
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from factory_api import console_jobs
from factory_api.app import create_app
from factory_p0.inventory import ROOT

pytestmark = pytest.mark.usefixtures("no_external_network")
TOKEN = "abcdef01" * 8


class Console:
    def __init__(self, tmp):
        self.home = tmp / "p"
        self.engine = tmp / "engine"
        for folder in (self.home / "vault" / "prompts", self.home / ".factory", self.engine):
            folder.mkdir(parents=True)
        for name in ("VERSION", "package.json"):
            shutil.copy2(ROOT / "engine" / name, self.engine / name)
        shutil.copytree(ROOT / "engine" / "prompts", self.engine / "prompts")
        shutil.copy2(ROOT / "template" / "vault" / "prompts" / "status_update.md",
                     self.home / "vault" / "prompts" / "status_update.md")
        self.target = self.home / "target"
        self.target.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.target)], check=True)
        self.config("@{\n    TestCmd = 'node --test'\n    Provider = 'claude'\n    Model = 'fixture-model'\n}\n")
        self.providers("{}")
        registry = tmp / "projects.json"
        registry.write_text(json.dumps({"p": str(self.home)}), encoding="utf-8")
        self.client = TestClient(create_app(self.engine, registry, token=TOKEN), base_url="http://127.0.0.1:5680",
                                 headers={"x-factory-token": TOKEN})

    def config(self, text):
        (self.home / "factory.psd1").write_text(text, encoding="utf-8")

    def providers(self, text):
        (self.engine / "providers.json").write_text(text, encoding="utf-8")

    def post(self, url, body):
        return self.client.post(url, json=body)

    def wait(self, identifier):
        assert self.client.app.state.console.jobs[identifier].done.wait(60)
        return self.client.get("/api/console/job", params=dict(id=identifier)).json()


@pytest.fixture
def c(tmp_path):
    console = Console(tmp_path)
    with console.client:
        yield console


@pytest.fixture
def launches(monkeypatch):
    """Registra cada lanzamiento del worker y ejecuta en su lugar un proceso inocuo."""
    seen, real = [], console_jobs.subprocess.Popen

    class Recorder:
        def __init__(self, stdin, record):
            self._stdin, self._record = stdin, record

        def write(self, data):
            self._record["stdin"] += data
            return self._stdin.write(data)

        def __getattr__(self, name):
            return getattr(self._stdin, name)

    class Launch:
        def __new__(cls, argv, **kwargs):
            if list(argv[1:3]) != ["-m", "factory_api.console_worker"]:
                return real(argv, **kwargs)
            return super().__new__(cls)

        def __init__(self, argv, **kwargs):
            seen.append(dict(argv=argv, kwargs=kwargs, stdin=b""))
            self._process = real([sys.executable, "-c", "import sys; sys.stdin.buffer.read()"], **kwargs)
            self.stdin = Recorder(self._process.stdin, seen[-1])

        def __getattr__(self, name):
            return getattr(self._process, name)

    monkeypatch.setattr(console_jobs.subprocess, "Popen", Launch)
    return seen


def render_review(preview) -> str:
    module = (ROOT / "engine" / "dashboard" / "ui.js").as_uri()
    script = (f"const {{ executionReviewText }} = await import({json.dumps(module)});"
              f"console.log(executionReviewText({json.dumps(preview)}));")
    completed = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                               encoding="utf-8", timeout=30)
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="La revision la pinta el ui.js compartido")
def test_execution_preview_distinguishes_direct_api_billing_from_cli_subscriptions(c):
    c.providers(json.dumps({"account1": {"adaptador": "openai-api", "modelo": "fixture-model",
                                         "env": {"OPENAI_API_KEY": "private-test-value"}}}))
    c.config("@{\n    TestCmd = 'node --test'\n    Provider = 'claude'\n    Model = 'fixture-model'\n"
             "    Providers = @{ builder = 'account1' }\n}\n")
    response = c.post("/api/console/preview", {"project": "p", "action": "run", "args": {"max": 1}})
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["providers"]["builder"]["adapter"] == "openai-api"
    assert "API directa" in preview["providers"]["builder"]["billing"]
    assert "facturado" in preview["providers"]["builder"]["billing"]
    assert preview["providers"]["reviewer"]["billing"].startswith("CLI Claude")
    assert "no usa la suscripción del CLI" in render_review(preview)
    assert "private-test-value" not in response.text and "OPENAI_API_KEY" not in response.text


def test_server_uses_the_same_provider_file_for_configuration_review_and_execution(c, launches):
    c.config("@{ Provider='local1' }")
    c.providers(json.dumps({"local1": {"adaptador": "codex", "modelo": "fixture-model", "env": {}}}))
    body = {"project": "p", "action": "chat", "args": {"conv": "review1", "mensaje": "fixture"}}
    preview = c.post("/api/console/preview", body)
    assert preview.status_code == 200, preview.text
    assert preview.json()["providers"]["assistant"]["model"] == "fixture-model"
    version = preview.json()["version"]
    c.providers("{}")
    stale = c.post("/api/console/start", body | {"confirmar": True, "reviewedVersion": version})
    assert stale.status_code == 409
    assert not launches, "una revision obsoleta no lanza nada"
    started = c.post("/api/console/start", {"project": "p", "action": "status"})
    assert started.status_code == 202
    payload = json.loads(launches[-1]["stdin"])
    assert payload["engine"] == str(c.engine.resolve()), "el worker lee el mismo registro de proveedores"


def test_actions_launch_a_fixed_worker_with_arguments_as_data_never_a_shell(c, launches):
    for action, args in (("run", {"max": 2}), ("prompt", {"agent": "builder"}), ("tests", {})):
        body = {"project": "p", "action": action, "args": args}
        if action in ("run", "tests"):
            body |= {"confirmar": True, "reviewedVersion": c.post("/api/console/preview", body).json()["version"]}
        response = c.post("/api/console/start", body)
        assert response.status_code == 202, (action, response.text)
        launch = launches[-1]
        assert launch["argv"] == [sys.executable, "-m", "factory_api.console_worker"]
        assert "shell" not in launch["kwargs"]
        payload = json.loads(launch["stdin"])
        assert payload["action"] == action and payload["args"] == ({"max": 2} if action == "run" else args)
        assert c.client.app.state.console.jobs[response.json()["id"]].done.wait(30)


def test_vault_prompt_sends_file_and_sanitized_note_as_data(c, launches):
    body = {"project": "p", "action": "vault-prompt", "args": {"prompt": "status_update.md", "nota": 'a "b" `c`'}}
    preview = c.post("/api/console/preview", body)
    assert preview.status_code == 200, preview.text
    assert c.post("/api/console/start", body).status_code == 400, "gasta cuota: exige confirmar"
    response = c.post("/api/console/start", body | {"confirmar": True, "reviewedVersion": preview.json()["version"]})
    assert response.status_code == 202, response.text
    launch = launches[-1]
    assert launch["argv"] == [sys.executable, "-m", "factory_api.console_worker"]
    args = json.loads(launch["stdin"])["args"]
    assert args["prompt"] == "status_update.md" and args["nota"] == preview.json()["args"]["nota"]
    assert "`" not in " ".join(launch["argv"])
    other = c.post("/api/console/preview", body | {"args": {"prompt": "../x.md"}})
    assert other.status_code in (400, 404)


def test_chat_requires_confirmation_validates_conversation_and_keeps_text_out_of_the_command(c, launches):
    c.config("@{ Provider='claude'\n Model='fixture-model' }")
    body = {"project": "p", "action": "chat", "args": {"conv": "conv12345", "mensaje": "hola"}}
    assert c.post("/api/console/start", body).status_code == 400, "gasta cuota: exige confirmar"
    bad = {"project": "p", "action": "chat", "confirmar": True, "args": {"conv": "../x", "mensaje": "hola"}}
    assert c.post("/api/console/start", bad).status_code == 400
    version = c.post("/api/console/preview", body).json()["version"]
    assert c.post("/api/console/start", body | {"confirmar": True, "reviewedVersion": version}).status_code == 202
    assert "hola" not in " ".join(launches[-1]["argv"])
    assert json.loads(launches[-1]["stdin"])["args"]["mensaje"] == "hola"


def test_publish_simulates_without_confirmation_and_publishing_requires_it(c):
    listed = c.client.get("/api/console/actions").json()["acciones"]
    assert next(a for a in listed if a["id"] == "publicar")["publica"] is True
    publish = {"project": "p", "action": "publicar"}
    assert c.post("/api/console/start", publish | {"args": {"modo": "publicar"}}).status_code == 400
    assert c.post("/api/console/start", publish | {"args": {"modo": "otro"}}).status_code == 400
    preview = c.post("/api/console/preview", publish | {"args": {"modo": "publicar"}}).json()
    assert "Empuja" in preview["effects"]
    started = c.post("/api/console/start", publish | {"args": {"modo": "simular"}})
    assert started.status_code == 202, started.text
    result = c.wait(started.json()["id"])
    # El worker ejecuta la publicacion Python en modo simulacion; sin remoto falla igual que publish.ps1
    # (la simulacion completa con remoto GitHub esta en test_parity_publication.py).
    assert result["status"] == "error" and result["lineas"] == ["El repo no tiene el remoto 'origin'"]
    assert c.client.get("/api/console/actions").json()["actual"] is None
    assert subprocess.run(["git", "-C", str(c.target), "branch", "-a"], capture_output=True,
                          text=True).stdout == ""
