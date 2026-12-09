"""Account emails: sign-up confirmation and password reset links, sent over SMTP.

Only these two kinds of message exist, each to the address the person typed themselves.
The SMTP password is never logged or returned; a failure is reported by its kind only."""

from __future__ import annotations

import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

import anyio

from ezo_api.settings import Settings

TIMEOUT_SECONDS = 20


class MailError(RuntimeError):
    """Sending failed; `kind` is safe to show (no server reply text, no credentials)."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


@dataclass(frozen=True, slots=True)
class Mail:
    to: str
    subject: str
    text: str


class Mailer:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def configured(self) -> bool:
        s = self.settings
        return bool(s.smtp_host and s.smtp_user and s.smtp_password)

    def _sender(self) -> str:
        s = self.settings
        name, address = parseaddr(s.email_from or "")
        if not address:
            return formataddr(("Hamroh", s.smtp_user or ""))
        return formataddr((name or "Hamroh", address))

    def _send_blocking(self, mail: Mail) -> None:
        s = self.settings
        assert s.smtp_host and s.smtp_user and s.smtp_password
        message = EmailMessage()
        message["From"] = self._sender()
        message["To"] = mail.to
        message["Subject"] = mail.subject
        message.set_content(mail.text)
        context = ssl.create_default_context()
        try:
            if s.smtp_port == 465:
                with smtplib.SMTP_SSL(
                    s.smtp_host, s.smtp_port, timeout=TIMEOUT_SECONDS, context=context
                ) as smtp:
                    smtp.login(s.smtp_user, s.smtp_password.get_secret_value())
                    smtp.send_message(message)
            else:
                with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=TIMEOUT_SECONDS) as smtp:
                    smtp.starttls(context=context)
                    smtp.login(s.smtp_user, s.smtp_password.get_secret_value())
                    smtp.send_message(message)
        except smtplib.SMTPAuthenticationError as exc:
            raise MailError("smtp_auth_failed") from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise MailError("recipient_refused") from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise MailError("smtp_unavailable") from exc

    async def send(self, mail: Mail) -> None:
        if not self.configured:
            raise MailError("not_configured")
        await anyio.to_thread.run_sync(self._send_blocking, mail)
