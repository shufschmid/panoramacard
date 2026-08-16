"""Liest die Kartenlinks aus den Mails von PanoramaCard Thunersee.

Die Mail ist dreisprachig, jeder Link steht also dreimal drin. Und ihre
Formulierungen aendern sich mit der Kartenzahl ('die Gaestekarte' /
'die Gaestekarten', nummerierte Liste oder nicht). Deshalb greifen wir
ueber die URL-Muster zu, nicht ueber den Linktext.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from email.message import Message

RE_MOBILE = re.compile(
    r"https://card-mobile-identification\.feratel\.com/v1/\w+/mobile\?m=[A-Za-z0-9_-]+")
RE_PDF = re.compile(
    r"https://card\.feratel\.com/\w+/CCInterfaceServlet/getBulkPDF\?c=[A-Za-z0-9_-]+")
# "MobileCard für Begleitung v. Badis - CARD-Nr. 547654087"
# "1. MobileCard - Imogen Simmonds - CARD-Nr. 713055914"
RE_BESCHRIFTUNG = re.compile(
    r"MobileCard\s*(?:\d+\.\s*)?(?:für|for|pour|-)?\s*(.*?)\s*-\s*CARD-Nr\.\s*(\d+)")


@dataclass
class Karte:
    nummer: str
    name: str | None
    mobile_url: str


@dataclass
class Kartenmail:
    karten: list[Karte]
    pdf_url: str | None


def _klartext(msg: Message) -> str:
    for wunsch in ("text/plain", "text/html"):
        for teil in msg.walk():
            if teil.get_content_type() == wunsch:
                roh = teil.get_payload(decode=True) or b""
                return roh.decode(teil.get_content_charset() or "utf-8", "replace")
    return ""


def lies(msg: Message) -> Kartenmail:
    text = _klartext(msg).replace(" ", " ")
    text = re.sub(r"=\r?\n", "", text)          # weiche Zeilenumbrueche
    text = text.replace("=3D", "=")             # quoted-printable Reste

    # Nummer -> Beschriftung, aus dem sichtbaren Linktext
    namen: dict[str, str] = {}
    for name, nummer in RE_BESCHRIFTUNG.findall(text):
        sauber = " ".join(name.split()).strip(" -")
        if sauber and nummer not in namen:
            namen[nummer] = sauber

    # Reihenfolge erhalten, Dreisprachigkeit entfernen
    gesehen: dict[str, str] = {}
    for url in RE_MOBILE.findall(text):
        gesehen.setdefault(url, "")

    karten: list[Karte] = []
    nummern = list(namen)
    for i, url in enumerate(gesehen):
        nummer = nummern[i] if i < len(nummern) else None
        karten.append(Karte(nummer=nummer or f"unbekannt-{i}",
                            name=namen.get(nummer) if nummer else None,
                            mobile_url=url))

    pdfs = list(dict.fromkeys(RE_PDF.findall(text)))
    return Kartenmail(karten=karten, pdf_url=pdfs[0] if pdfs else None)
