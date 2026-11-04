import json
from urllib.error import HTTPError

import pytest

from factory_cli.ci_status import CIStatusError, read_ci_status
from factory_cli.notifications import NotificationError, send_notification


class Response:
    def __init__(self, status=200, body=b""):
        self.status = status
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, size=-1):
        return self.body[:size]


class Opener:
    def __init__(self, response):
        self.response = response
        self.request = None

    def open(self, request, timeout):
        self.request = request
        assert timeout == 10
        return self.response


def test_webhook_sends_only_minimal_event_payload_and_requires_https(monkeypatch):
    opener = Opener(Response(204))
    monkeypatch.setattr("factory_cli.notifications.build_opener", lambda handler: opener)
    result = send_notification(
        "webhook", "task-paused", "demo",
        {"FACTORY_NOTIFY_WEBHOOK_URL": "https://hooks.example/secret?token=private"},
    )
    assert result == {"sent": True, "channel": "webhook",
                      "event": "task-paused", "project": "demo"}
    assert json.loads(opener.request.data) == {"event": "task-paused", "project": "demo"}
    with pytest.raises(NotificationError):
        send_notification("webhook", "task-paused", "demo",
                          {"FACTORY_NOTIFY_WEBHOOK_URL": "http://hooks.example/hook"})


def test_telegram_does_not_expose_delivery_token_in_result(monkeypatch):
    opener = Opener(Response(body=b'{"ok":true,"result":{}}'))
    monkeypatch.setattr("factory_cli.notifications.build_opener", lambda handler: opener)
    token = "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi"
    result = send_notification("telegram", "task-submitted", "demo",
                               {"FACTORY_TELEGRAM_BOT_TOKEN": token,
                                "FACTORY_TELEGRAM_CHAT_ID": "42"})
    assert token not in json.dumps(result)
    assert opener.request.full_url == f"https://api.telegram.org/bot{token}/sendMessage"
    assert json.loads(opener.request.data) == {
        "chat_id": "42", "text": "Factory: task-submitted (demo)"}


def test_notification_errors_are_sanitized_and_unconfigured_channels_do_not_send(monkeypatch):
    class FailedOpener:
        def open(self, request, timeout):
            raise HTTPError(request.full_url, 500, "failure", {}, None)

    monkeypatch.setattr("factory_cli.notifications.build_opener", lambda handler: FailedOpener())
    with pytest.raises(NotificationError, match="HTTP 500") as error:
        send_notification("telegram", "task-paused", "demo", {
            "FACTORY_TELEGRAM_BOT_TOKEN": "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi",
            "FACTORY_TELEGRAM_CHAT_ID": "42",
        })
    assert "ABCDEFGHIJKLMNOPQRSTUVWXYZ" not in str(error.value)
    with pytest.raises(NotificationError):
        send_notification("telegram", "task-paused", "demo", {})


def test_ci_status_reads_only_and_summarizes_pr_checks(monkeypatch):
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        class Result:
            returncode = 0
            stdout = json.dumps({"statusCheckRollup": [
                {"name": "python", "status": "COMPLETED", "conclusion": "SUCCESS"},
                {"context": "linkage", "state": "PENDING"},
            ]}).encode()
        return Result()

    monkeypatch.setattr("factory_cli.ci_status.subprocess.run", run)
    result = read_ci_status("littleGreen73/software-factory", 26)
    assert result["status"] == "en_curso"
    assert result["checks"] == [
        {"name": "python", "status": "COMPLETED", "conclusion": "SUCCESS"},
        {"name": "linkage", "status": "PENDING", "conclusion": "PENDING"},
    ]
    assert calls[0][0] == [
        "gh", "pr", "view", "26", "--repo", "littleGreen73/software-factory",
        "--json", "statusCheckRollup",
    ]
    assert calls[0][1]["check"] is False


@pytest.mark.parametrize(("checks", "expected"), [
    ([], "sin_checks"),
    ([{"name": "windows", "status": "COMPLETED", "conclusion": "SUCCESS"}], "correcto"),
    ([{"name": "windows", "status": "COMPLETED", "conclusion": "FAILURE"}], "fallido"),
    ([{"name": "windows", "status": "IN_PROGRESS", "conclusion": ""}], "en_curso"),
])
def test_ci_status_distinguishes_empty_passed_failed_and_running(checks, expected, monkeypatch):
    class Result:
        returncode = 0
        stdout = json.dumps({"statusCheckRollup": checks}).encode()
    monkeypatch.setattr("factory_cli.ci_status.subprocess.run", lambda *args, **kwargs: Result())
    assert read_ci_status("org/repo", 1)["status"] == expected


def test_ci_status_rejects_bad_arguments_and_errors_without_echoing_cli_output(monkeypatch):
    with pytest.raises(CIStatusError):
        read_ci_status("../repo", 1)

    class Result:
        returncode = 1
        stdout = b""
        stderr = b"private credential detail"
    monkeypatch.setattr("factory_cli.ci_status.subprocess.run", lambda *args, **kwargs: Result())
    with pytest.raises(CIStatusError) as error:
        read_ci_status("org/repo", 1)
    assert "private credential" not in str(error.value)


@pytest.mark.parametrize("stdout", [b"[]", b"{}", b'{"statusCheckRollup": {}}', b"not-json"])
def test_ci_status_rejects_malformed_check_summaries(stdout, monkeypatch):
    class Result:
        returncode = 0
    result = Result()
    result.stdout = stdout
    monkeypatch.setattr("factory_cli.ci_status.subprocess.run", lambda *args, **kwargs: result)
    with pytest.raises(CIStatusError):
        read_ci_status("org/repo", 1)
