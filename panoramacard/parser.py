"""Liest Airbnb-Buchungsbestaetigungen und liefert strukturierte Buchungen.

Grundsatz: Im Zweifel scheitern, nie raten. Jedes Feld, das nicht sicher
erkannt wird, landet in `problems` - der Aufrufer bricht dann ab.
"""
from __future__ import annotations

import email
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from email.header import decode_header, make_header
from email.message import Message

MONATE = {
    "Jan.": 1, "Feb.": 2, "März": 3, "Apr.": 4, "Mai": 5, "Juni": 6,
    "Juli": 7, "Aug.": 8, "Sept.": 9, "Okt.": 10, "Nov.": 11, "Dez.": 12,
}
WOCHENTAGE = {"Mo.": 0, "Di.": 1, "Mi.": 2, "Do.": 3, "Fr.": 4, "Sa.": 5, "So.": 6}

RE_CODE = re.compile(r"hosting/reservations/details/([A-Z0-9]{8,12})")
RE_THREAD = re.compile(r"hosting/thread/(\d+)")
RE_BETREFF = re.compile(r"Buchung bestätigt\s*[–—-]\s*(.+?)\s+kommt am\b")
RE_ANREDE = re.compile(r"^Sende (.+?) eine Nachricht")
# "Seit 2024 auf Airbnb" - Mitgliedschaft, keine Herkunft. Erstmals im
# Oktober 2026 beobachtet, bei einem Gast ohne Bewertungen.
RE_MITGLIED = re.compile(r"^Seit\s+\d{4}\s+auf\s+Airbnb\s*$")
RE_NAECHTE = re.compile(r"x\s+(\d+)\s+Nächte")
RE_PERSONEN = re.compile(r"(\d+)\s+(Erwachsene[rn]?|Kinder|Kind|Kleinkinder|Kleinkind)")
RE_DATUM = re.compile(
    r"(Mo\.|Di\.|Mi\.|Do\.|Fr\.|Sa\.|So\.)\s*,?\s*(\d{1,2})\.\s*"
    r"(Jan\.|Feb\.|März|Apr\.|Mai|Juni|Juli|Aug\.|Sept\.|Okt\.|Nov\.|Dez\.)"
)


@dataclass
class Buchung:
    code: str | None = None
    thread_id: str | None = None
    voller_name: str | None = None
    vorname: str | None = None
    nachname: str | None = None
    herkunft: str | None = None          # "Lyon, Frankreich" oder "China" oder None
    stadt: str | None = None
    land: str | None = None
    anreise: date | None = None
    abreise: date | None = None
    naechte: int | None = None
    erwachsene: int = 0
    kinder: int = 0
    kleinkinder: int = 0
    mail_datum: datetime | None = None
    problems: list[str] = field(default_factory=list)

    @property
    def personen(self) -> int:
        return self.erwachsene + self.kinder + self.kleinkinder

    @property
    def ok(self) -> bool:
        return not self.problems


def _kopf(msg: Message, name: str) -> str:
    roh = msg.get(name, "") or ""
    try:
        return str(make_header(decode_header(roh)))
    except Exception:
        return roh


def _klartext(msg: Message) -> str:
    """Bevorzugt text/plain; faellt auf text/html zurueck."""
    for wunsch in ("text/plain", "text/html"):
        for teil in msg.walk():
            if teil.get_content_type() == wunsch:
                roh = teil.get_payload(decode=True) or b""
                zeichensatz = teil.get_content_charset() or "utf-8"
                return roh.decode(zeichensatz, "replace")
    return ""


def _zeilen(text: str) -> list[str]:
    """Normalisiert Whitespace (Airbnb nutzt reichlich geschuetzte Leerzeichen)."""
    out = []
    for zeile in text.splitlines():
        z = " ".join(zeile.split())
        if z:
            out.append(z)
    return out


def _jahr_ergaenzen(tag: int, monat: int, wochentag: int, referenz: date) -> date | None:
    """Airbnb schreibt Daten ohne Jahr. Wir waehlen das Jahr, dessen Wochentag
    passt und das nicht in der Vergangenheit liegt."""
    treffer = []
    for jahr in (referenz.year, referenz.year + 1, referenz.year - 1):
        try:
            kandidat = date(jahr, monat, tag)
        except ValueError:
            continue  # z.B. 29. Februar
        if kandidat.weekday() != wochentag:
            continue
        if (kandidat - referenz).days < -14:
            continue
        treffer.append(kandidat)
    return min(treffer) if treffer else None


def parse(roh: bytes) -> Buchung:
    msg = email.message_from_bytes(roh)
    b = Buchung()

    try:
        b.mail_datum = email.utils.parsedate_to_datetime(msg.get("Date"))
    except Exception:
        b.problems.append("Mail-Datum unlesbar")

    text = _klartext(msg)
    if not text:
        b.problems.append("Kein lesbarer Nachrichtentext")
        return b
    zeilen = _zeilen(text)
    ganz = "\n".join(zeilen)

    # --- Identifikatoren
    if m := RE_CODE.search(ganz):
        b.code = m.group(1)
    else:
        b.problems.append("Bestaetigungscode nicht gefunden")
    if m := RE_THREAD.search(ganz):
        b.thread_id = m.group(1)

    # --- Name: voller Name aus dem Betreff, Vorname aus "Sende X eine Nachricht"
    if m := RE_BETREFF.search(_kopf(msg, "Subject")):
        b.voller_name = m.group(1).strip()
    else:
        b.problems.append("Gastname im Betreff nicht gefunden")

    i_sende = None
    for i, z in enumerate(zeilen):
        if m := RE_ANREDE.match(z):
            b.vorname = m.group(1).strip()
            i_sende = i
            break
    if b.vorname and b.voller_name:
        if b.voller_name.startswith(b.vorname):
            rest = b.voller_name[len(b.vorname):].strip()
            b.nachname = rest or None
        if not b.nachname:
            b.problems.append(
                f"Name nicht trennbar: {b.voller_name!r} / Vorname {b.vorname!r}")
    elif not b.vorname:
        b.problems.append("Vorname (aus 'Sende ... eine Nachricht') nicht gefunden")

    # --- Herkunft: Zeile direkt vor "Sende ..." - fehlt bei manchen Gaesten.
    # Eine Mitgliedschaftszeile kann dazwischen stehen; sie wird
    # uebersprungen, damit weder sie als Land gilt noch eine Herkunft
    # darueber verloren geht.
    if i_sende:
        j = i_sende - 1
        while j > 0 and RE_MITGLIED.match(zeilen[j]):
            j -= 1
        davor = zeilen[j]
        ist_verifizierung = davor.startswith("Identität verifiziert") or "Bewertung" in davor
        ist_technisch = davor.startswith(("http", "[http"))
        if not ist_verifizierung and not ist_technisch:
            b.herkunft = davor
            if "," in davor:
                stadt, land = davor.rsplit(",", 1)
                b.stadt, b.land = stadt.strip(), land.strip()
            else:
                b.land = davor.strip()

    # --- Reisedaten
    i_check = next((i for i, z in enumerate(zeilen) if z.startswith("Check-in")), None)
    if i_check is None:
        b.problems.append("Check-in-Block nicht gefunden")
    else:
        umgebung = " ".join(zeilen[i_check:i_check + 4])
        funde = RE_DATUM.findall(umgebung)
        if len(funde) < 2:
            b.problems.append(f"Reisedaten nicht erkannt: {umgebung[:70]!r}")
        else:
            referenz = (b.mail_datum.date() if b.mail_datum else date.today())
            for idx, (wt, tag, mon) in enumerate(funde[:2]):
                d = _jahr_ergaenzen(int(tag), MONATE[mon], WOCHENTAGE[wt], referenz)
                if d is None:
                    b.problems.append(f"Jahr nicht bestimmbar fuer {wt} {tag}. {mon}")
                elif idx == 0:
                    b.anreise = d
                else:
                    b.abreise = d

    # --- Personen
    i_gaeste = next((i for i, z in enumerate(zeilen) if z == "GÄSTE"), None)
    if i_gaeste is None:
        b.problems.append("GAESTE-Block nicht gefunden")
    else:
        for anzahl, art in RE_PERSONEN.findall(zeilen[i_gaeste + 1]):
            n = int(anzahl)
            if art.startswith("Erwachsene"):
                b.erwachsene = n
            elif art.startswith("Kleinkind"):
                b.kleinkinder = n
            else:
                b.kinder = n
        if b.personen == 0:
            b.problems.append(f"Personenzahl unklar: {zeilen[i_gaeste + 1]!r}")

    # --- Naechte als unabhaengige Gegenprobe
    if m := RE_NAECHTE.search(ganz):
        b.naechte = int(m.group(1))
        if b.anreise and b.abreise:
            gerechnet = (b.abreise - b.anreise).days
            if gerechnet != b.naechte:
                b.problems.append(
                    f"Naechte widerspruechlich: Text sagt {b.naechte}, "
                    f"Daten ergeben {gerechnet}")

    return b
