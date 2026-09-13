"""IMAP-Zugriff auf das Automatisierungs-Postfach. Ausschliesslich lesend."""
from __future__ import annotations

import email
import imaplib
from contextlib import contextmanager
from email.message import Message
from pathlib import Path

ORDNER = ("INBOX", "INBOX.spam")   # Weitergeleitetes landet gern im Spam
AIRBNB = "automated@airbnb.com"
FERATEL = "ttc01@feratel.tv"


def lies_env(pfad: Path) -> dict[str, str]:
    werte = {}
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        if "=" in zeile and not zeile.strip().startswith("#"):
            k, v = zeile.split("=", 1)
            werte[k.strip()] = v.strip()
    return werte


@contextmanager
def postfach(env: dict[str, str]):
    M = imaplib.IMAP4_SSL(env["MAIL_IMAP_HOST"], int(env.get("MAIL_IMAP_PORT", 993)))
    M.login(env["MAIL_ADDRESS"], env["MAIL_PASSWORD"])
    try:
        yield M
    finally:
        # Das Abbauen darf den Lauf nicht mitreissen. Steht die Verbindung
        # nicht mehr, wirft schon logout() - und zwar nachdem alle Mails
        # gelesen und verbucht sind. Am 13.09.2026 ist daran ein kompletter
        # Lauf gestorben, obwohl die Arbeit fertig war.
        for schritt in (M.close, M.logout):
            try:
                schritt()
            except Exception:
                pass


def neue_nachrichten(M: imaplib.IMAP4_SSL, ordner: str, letzte_uid: int,
                     uidvalidity_alt: str | None) -> tuple[str, list[tuple[int, Message]]]:
    """Liefert alle Nachrichten eines Ordners mit UID groesser als `letzte_uid`.

    Aendert der Server seine UIDVALIDITY, sind alte UIDs bedeutungslos - dann
    lesen wir den Ordner einmal komplett neu. Das ist unbedenklich, weil alle
    Verarbeitungsschritte mehrfach ausfuehrbar sind.
    """
    ok, daten = M.select(ordner, readonly=True)
    if ok != "OK":
        return (uidvalidity_alt or "", [])
    ok, roh = M.status(ordner, "(UIDVALIDITY)")
    uidvalidity = ""
    if ok == "OK" and roh and roh[0]:
        teil = roh[0].decode(errors="replace")
        if "UIDVALIDITY" in teil:
            uidvalidity = teil.split("UIDVALIDITY")[1].strip(" ()").split()[0]
    ab = 1 if uidvalidity != (uidvalidity_alt or uidvalidity) else letzte_uid + 1

    # 'UID' muss als Suchschluessel mitgegeben werden: eine nackte Zahlenmenge
    # meint auch innerhalb von UID SEARCH die *Sequenznummern*. Solange nie eine
    # Mail geloescht wird, sind beide gleich und der Fehler faellt nicht auf.
    # Danach laufen sie auseinander, und die Suche liefert stumm nichts mehr.
    ok, ids = M.uid("SEARCH", None, "UID", f"{ab}:*")
    if ok != "OK" or not ids or not ids[0]:
        return (uidvalidity, [])

    ergebnis = []
    for roh_uid in ids[0].split():
        uid = int(roh_uid)
        if uid < ab:            # IMAP liefert bei "n:*" auch die hoechste UID
            continue
        ok, daten = M.uid("FETCH", roh_uid, "(BODY.PEEK[])")
        if ok == "OK" and daten and daten[0]:
            ergebnis.append((uid, email.message_from_bytes(daten[0][1])))
    return (uidvalidity, ergebnis)


def hoechste_uid(M: imaplib.IMAP4_SSL, ordner: str) -> int:
    """Hoechste tatsaechlich vorhandene UID eines Ordners, 0 wenn leer.

    Gegenprobe zum Lesestand: nach einem Abgleich muessen beide gleich sein.
    Ist hier eine hoehere UID vorhanden, hat der Abruf Post uebersehen.
    """
    ok, _ = M.select(ordner, readonly=True)
    if ok != "OK":
        return 0
    ok, ids = M.uid("SEARCH", None, "ALL")
    if ok != "OK" or not ids or not ids[0]:
        return 0
    return max(int(x) for x in ids[0].split())


def hole(M: imaplib.IMAP4_SSL, absender: str) -> list[Message]:
    """Alle Nachrichten eines Absenders aus INBOX und Spam-Ordner."""
    nachrichten: list[Message] = []
    for ordner in ORDNER:
        try:
            M.select(ordner, readonly=True)
        except Exception:
            continue
        ok, ids = M.search(None, "FROM", absender)
        if not ok or not ids or not ids[0]:
            continue
        for num in ids[0].split():
            ok, daten = M.fetch(num, "(BODY.PEEK[])")
            if ok and daten and daten[0]:
                nachrichten.append(email.message_from_bytes(daten[0][1]))
    return nachrichten
