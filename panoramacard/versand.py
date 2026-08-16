"""Verschickt die fertige Gastnachricht per Mail an den Gastgeber.

Bewusst reiner Text: Die Nachricht wird anschliessend in Airbnb eingefuegt,
und dort gibt es keine verlinkten Texte - nur nackte URLs. Wuerde hier HTML
verschickt, kaeme beim Kopieren Formatierung mit, die Airbnb verschluckt.
"""
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from email.utils import formatdate


def sende(env: dict[str, str], an: str, betreff: str, koerper: str) -> None:
    msg = EmailMessage()
    msg["From"] = env["MAIL_ADDRESS"]
    msg["To"] = an
    msg["Subject"] = betreff
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(koerper)          # text/plain, kein HTML

    host = env.get("MAIL_SMTP_HOST", env["MAIL_IMAP_HOST"])
    port = int(env.get("MAIL_SMTP_PORT", 465))
    with smtplib.SMTP_SSL(host, port, timeout=30) as s:
        s.login(env["MAIL_ADDRESS"], env["MAIL_PASSWORD"])
        s.send_message(msg)
