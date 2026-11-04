import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


CONFIRMATION = "SEND NOTIFICATION"
EVENTS = {"task-submitted", "task-paused", "task-resumed"}


class NotificationError(ValueError):
    pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def _post(url: str, payload: dict) -> bytes:
    request = Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                      headers={"Content-Type": "application/json"}, method="POST")
    try:
        with build_opener(_NoRedirect).open(request, timeout=10) as response:
            if not 200 <= response.status < 300:
                raise NotificationError(f"El destino de notificacion respondio HTTP {response.status}")
            data = response.read(65537)
            if len(data) > 65536:
                raise NotificationError("Respuesta de notificacion demasiado grande")
            return data
    except HTTPError as error:
        raise NotificationError(f"El destino de notificacion respondio HTTP {error.code}") from None
    except (URLError, TimeoutError, OSError):
        raise NotificationError("No se pudo completar la notificacion") from None


def send_notification(channel: str, event: str, project: str, environment=None) -> dict:
    environment = os.environ if environment is None else environment
    if event not in EVENTS or not project.strip() or len(project) > 100:
        raise NotificationError("Evento o proyecto de notificacion no valido")
    payload = {"event": event, "project": project}
    if channel == "webhook":
        url = environment.get("FACTORY_NOTIFY_WEBHOOK_URL", "")
        parsed = urlparse(url)
        try:
            port = parsed.port
        except ValueError:
            port = 0
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.fragment or port == 0):
            raise NotificationError("Configura FACTORY_NOTIFY_WEBHOOK_URL con una URL HTTPS valida")
        _post(url, payload)
    elif channel == "telegram":
        token = environment.get("FACTORY_TELEGRAM_BOT_TOKEN", "")
        chat_id = environment.get("FACTORY_TELEGRAM_CHAT_ID", "")
        valid_chat = re.fullmatch(r"-?[0-9]{1,20}|@[A-Za-z0-9_]{5,32}", chat_id)
        if (not re.fullmatch(r"[0-9]{5,}:[A-Za-z0-9_-]{20,}", token)
                or not valid_chat):
            raise NotificationError("Configura FACTORY_TELEGRAM_BOT_TOKEN y FACTORY_TELEGRAM_CHAT_ID")
        response = _post(f"https://api.telegram.org/bot{token}/sendMessage",
                         {"chat_id": chat_id, "text": f"Factory: {event} ({project})"})
        try:
            result = json.loads(response)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise NotificationError("Telegram devolvio una respuesta no valida") from None
        if not isinstance(result, dict) or result.get("ok") is not True:
            raise NotificationError("Telegram no confirmo la entrega")
    else:
        raise NotificationError("Canal de notificacion no disponible")
    return {"sent": True, "channel": channel, **payload}
