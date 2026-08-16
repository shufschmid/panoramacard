"""Uebersetzt Airbnbs Laenderangaben in die Eintraege des Deskline-Auswahlfelds.

Airbnb und Deskline benennen Laender unterschiedlich, und bei US-Adressen nennt
Airbnb nur den Bundesstaat. Was hier nicht sicher zugeordnet werden kann, gibt
None zurueck - der Aufrufer bricht dann ab, statt etwas Falsches einzutragen.
"""
from __future__ import annotations

import json
from pathlib import Path

_DATEI = Path(__file__).parent / "data" / "laender_deskline.json"
DESKLINE: dict[str, str] = json.loads(_DATEI.read_text(encoding="utf-8"))

#: Wenn nirgends eine Herkunft steht - kommt bei rund 38 % der Buchungen vor.
UNBEKANNT = "XX Unbekannt"

USA = "Vereinigte Staaten von Amerika"

#: Airbnb-Schreibweise -> Deskline-Schreibweise
ALIASE = {
    "Russland": "Russische Föderation",
    "Vereinigtes Königreich": "Großbritannien",
    "Grossbritannien": "Großbritannien",
    "England": "Großbritannien",
    "Schottland": "Großbritannien",
    "Wales": "Großbritannien",
    "Nordirland": "Großbritannien",
    "Südkorea": "Korea (Südkorea)",
    "Nordkorea": "Korea (Nordkorea)",
    "Saudi-Arabien": "Saudi Arabien",
    "USA": USA,
    "Vereinigte Staaten": USA,
    "Tschechien": "Tschechische Republik",
    "Niederlande": "Niederlande",
    "Türkei": "Türkei",
}

#: US-Bundesstaaten - Airbnb schreibt bei US-Adressen "Stadt, Bundesstaat"
#: ohne Land. Deutsche und englische Schreibweisen, weil Airbnb mischt.
US_STAATEN = {
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Kalifornien",
    "Colorado", "Connecticut", "Delaware", "Florida", "Georgia", "Hawaii",
    "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana",
    "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota",
    "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada",
    "New Hampshire", "New Jersey", "New Mexico", "Neumexiko", "New York",
    "North Carolina", "Nordkarolina", "North Dakota", "Norddakota", "Ohio",
    "Oklahoma", "Oregon", "Pennsylvania", "Pennsylvanien", "Rhode Island",
    "South Carolina", "Südkarolina", "South Dakota", "Süddakota", "Tennessee",
    "Texas", "Utah", "Vermont", "Virginia", "Virginien", "Washington",
    "West Virginia", "Wisconsin", "Wyoming", "District of Columbia",
}


def deskline_land(airbnb_wert: str | None) -> tuple[str, str] | None:
    """Liefert (Bezeichnung, Wert) fuer das Deskline-Auswahlfeld.

    `airbnb_wert` ist die letzte Komponente der Airbnb-Herkunftszeile,
    z. B. "Frankreich" aus "Lyon, Frankreich". None bedeutet: keine Angabe
    vorhanden -> "XX Unbekannt".

    Gibt None zurueck, wenn die Angabe da ist, aber nicht zugeordnet werden
    kann. Dann muss der Aufrufer abbrechen und nachfragen.
    """
    if not airbnb_wert or not airbnb_wert.strip():
        return (UNBEKANNT, DESKLINE[UNBEKANNT])

    wert = " ".join(airbnb_wert.split())

    if wert in DESKLINE:
        return (wert, DESKLINE[wert])
    if wert in ALIASE:
        ziel = ALIASE[wert]
        return (ziel, DESKLINE[ziel])
    # Achtung: "Georgia" ist ein US-Bundesstaat, "Georgien" das Land.
    if wert in US_STAATEN:
        return (USA, DESKLINE[USA])

    return None
