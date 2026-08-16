"""Plausibilitaetspruefungen ueber den gesamten Buchungsbestand.

Es gibt genau eine Wohnung. Zwei aktive Buchungen duerfen sich deshalb
niemals ueberschneiden - Auschecken und Einchecken am selben Tag ist
erlaubt, mehr nicht. Findet sich doch eine Ueberschneidung, fehlt uns
mit hoher Wahrscheinlichkeit eine Stornierung oder eine Aenderung.
"""
from __future__ import annotations

from datetime import date


def _tag(iso: str | None) -> date | None:
    return date.fromisoformat(iso) if iso else None


def kollidiert(buchungen, code: str) -> list[dict]:
    """Aktive Buchungen, die sich mit `code` ueberschneiden.

    Vor jeder Meldung aufzurufen: Airbnb vergibt denselben Zeitraum nicht
    zweimal. Ueberschneiden sich zwei Buchungen trotzdem, wurde eine davon
    storniert und uns fehlt die Mail dazu - dann darf nicht gemeldet werden.
    """
    return [b for a, b in ueberschneidungen(buchungen) if a["code"] == code] + \
           [a for a, b in ueberschneidungen(buchungen) if b["code"] == code]


def ueberschneidungen(buchungen, ab_datum: date | None = None) -> list[tuple[dict, dict]]:
    """Paare aktiver Buchungen, deren Zeitraeume sich ueberlappen.

    Mit `ab_datum` lassen sich abgeschlossene Aufenthalte ausblenden. Aus einer
    Ueberschneidung in der Vergangenheit kann keine falsche Meldung mehr
    entstehen - meist fehlt dort nur eine laengst geloeschte Stornomail.
    """
    aktiv = []
    for b in buchungen:
        if b["storniert_am"]:
            continue
        anreise, abreise = _tag(b["anreise"]), _tag(b["abreise"])
        if anreise and abreise:
            aktiv.append((anreise, abreise, b))
    aktiv.sort(key=lambda x: x[0])

    treffer = []
    for i in range(len(aktiv)):
        an_i, ab_i, b_i = aktiv[i]
        for j in range(i + 1, len(aktiv)):
            an_j, ab_j, b_j = aktiv[j]
            if an_j >= ab_i:      # spaetere Buchung beginnt fruehestens beim Auszug
                break
            if an_i < ab_j:
                if ab_datum is None or max(ab_i, ab_j) >= ab_datum:
                    treffer.append((b_i, b_j))
    return treffer
