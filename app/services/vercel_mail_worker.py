from functools import lru_cache

from vercel.queue import Message, Topic, subscribe

from app import create_app
from app.routes.auth import deliver_password_mail
from app.services.mail_service import PASSWORD_MAIL_TOPIC, mail_ready

password_mail = Topic[dict[str, str]](PASSWORD_MAIL_TOPIC)


@lru_cache(maxsize=1)
def worker_app():
    return create_app()


@subscribe(topic=password_mail)
def send_password_mail(message: Message[dict[str, str]]) -> None:
    payload = message.payload
    with worker_app().app_context():
        if not mail_ready():
            raise RuntimeError("Password email delivery is not configured.")
        try:
            deliver_password_mail(payload["kind"], payload["email"], payload["reset_path"])
        except Exception as exc:
            raise RuntimeError(f"Password email task failed ({type(exc).__name__}).") from None
