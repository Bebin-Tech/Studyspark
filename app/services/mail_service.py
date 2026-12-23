import smtplib
import ssl
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from threading import BoundedSemaphore
from urllib.parse import urlsplit

from flask import current_app

_workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="studyspark-mail")
_pending = BoundedSemaphore(24)
PASSWORD_MAIL_TOPIC = "studyspark-password-mail"


def mail_ready():
    config = current_app.config
    try:
        base = urlsplit(config["RESET_BASE_URL"])
        local = base.hostname in {"localhost", "127.0.0.1", "::1"}
        port = int(config["SMTP_PORT"])
    except ValueError:
        return False
    mode = config["SMTP_SECURITY"]
    authenticated = bool(config["SMTP_USERNAME"] or config["SMTP_PASSWORD"])
    return bool(
        base.hostname and base.path in {"", "/"}
        and not (base.username or base.password or base.query or base.fragment)
        and (base.scheme == "https" or (base.scheme == "http" and local))
        and config["SMTP_HOST"] and config["SMTP_FROM"] and 1 <= port <= 65535
        and (not config["VERCEL_HOSTED"] or (base.scheme == "https" and not local and port != 25))
        and mode in {"starttls", "tls", "plain"}
        and (mode != "plain" or (not authenticated and config["SMTP_HOST"] in {"localhost", "127.0.0.1", "::1"}))
        and (not authenticated or (config["SMTP_USERNAME"] and config["SMTP_PASSWORD"]))
    )


def enqueue(callback, *args):
    if not _pending.acquire(blocking=False):
        return False
    app = current_app._get_current_object()

    def deliver():
        try:
            with app.app_context():
                callback(*args)
        except Exception as exc:
            app.logger.warning("Password email task failed (%s)", type(exc).__name__)
        finally:
            _pending.release()

    try:
        _workers.submit(deliver)
    except RuntimeError:
        _pending.release()
        return False
    return True


def publish_password_mail(kind, email, reset_path):
    from vercel.queue.sync import QueueClient

    try:
        QueueClient(timeout=5).send(
            PASSWORD_MAIL_TOPIC,
            {"kind": kind, "email": email, "reset_path": reset_path},
            retention=600,
        )
    except Exception as exc:
        current_app.logger.warning("Password email queue publish failed (%s)", type(exc).__name__)
        return False
    return True


def send_mail(recipient, subject, body):
    config = current_app.config
    message = EmailMessage()
    message["From"] = config["SMTP_FROM"]
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    host, port = config["SMTP_HOST"], int(config["SMTP_PORT"])
    security = config["SMTP_SECURITY"]
    context = ssl.create_default_context()
    if security == "tls":
        connection = smtplib.SMTP_SSL(host, port, timeout=5, context=context)
    else:
        connection = smtplib.SMTP(host, port, timeout=5)
    with connection:
        if security == "starttls":
            connection.starttls(context=context)
        if config["SMTP_USERNAME"]:
            connection.login(config["SMTP_USERNAME"], config["SMTP_PASSWORD"])
        connection.send_message(message)
