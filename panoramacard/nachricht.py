"""Baut die Nachricht, die der Gast ueber Airbnb bekommt.

Wortlaut und Aufbau stammen aus der bisherigen Formulierung des Gastgebers,
ergaenzt um die konkreten Leistungen laut thunersee.ch. Die Links stehen
bewusst als nackter Text auf eigenen Zeilen - Airbnb-Nachrichten koennen
keinen verlinkten Text darstellen, wohl aber eine URL.
"""
from __future__ import annotations

from datetime import date

LEISTUNGEN = [
    "50% auf das Thun-Panorama, das Spiezer Zügli und die Panoramabrücke Sigriswil",
    "20% auf die BLS-Schifffahrt auf Thuner- und Brienzersee",
    "20% auf die Bergbahnen Niesen, Stockhorn und Niederhorn sowie die St. Beatus-Höhlen",
    "kostenlose öffentliche Stadtführungen in Thun",
]


def _kurz(iso: str | None) -> str:
    if not iso:
        return "?"
    return date.fromisoformat(iso).strftime("%d.%m.%Y")


def _lesbar(name: str) -> str:
    """Deskline listet Karten als "Vorname, Nachname" - fuer den Gast drehen."""
    if "," in name:
        vorne, hinten = name.split(",", 1)
        return f"{vorne.strip()} {hinten.strip()}".strip()
    return name.strip()


def text(vorname: str | None, anreise: str | None, abreise: str | None,
         links: list[tuple[str | None, str]], pdf_url: str | None = None,
         personen: int | None = None, englisch: bool = True) -> str:
    anrede = vorname or "zusammen"
    von, bis = _kurz(anreise), _kurz(abreise)
    anzahl = personen or max(1, len(links))
    mehrere = anzahl > 1

    if anzahl == 1:
        wen = "dich"
    elif anzahl == 2:
        wen = "dich und deine Begleitperson"
    else:
        wen = f"dich und deine {anzahl - 1} Begleitpersonen"

    karte = "Nutzt eure Gästekarten" if mehrere else "Nutze deine Gästekarte"
    besitz = "Die Karten sind" if mehrere else "Die Karte ist"
    gaeste = "als Gäste" if mehrere else "als Gast"
    fahren = ("Damit fahrt ihr gratis mit den Bussen der STI im ganzen Netz "
              "(ausser Linie 252 Thun–Escholzmatt) und erhaltet unter anderem:"
              if mehrere else
              "Damit fährst du gratis mit den Bussen der STI im ganzen Netz "
              "(ausser Linie 252 Thun–Escholzmatt) und erhältst unter anderem:")
    finden = "findet ihr" if mehrere else "findest du"
    aufruf = ("Um die mobilen Gästekarten auf dem Smartphone zu speichern, "
              "klickt bitte auf die folgenden Links:") if mehrere else (
              "Um die mobile Gästekarte auf dem Smartphone zu speichern, "
              "klicke bitte auf den folgenden Link:")

    z: list[str] = [f"Hallo {anrede}", ""]
    z.append(
        f"Es freut uns, {wen} vom {von} bis {bis} {gaeste} am Thunersee "
        f"begrüssen zu dürfen. {karte} PanoramaCard Thunersee, um von "
        f"den vielfältigen Angeboten sowie der freien Fahrt auf ausgewählten "
        f"Buslinien zu profitieren.")
    z.append("")
    z.append(fahren)
    z.append("")
    z += [f"- {l}" for l in LEISTUNGEN]
    z.append("")
    z.append("Die Karte gilt ab der ersten Übernachtung, auch am An- und "
             "Abreisetag. Alle Erlebnisse mit Mehrwert sowie weitere "
             f"Informationen {finden} unter www.panoramacard.ch.")
    z.append("")
    z.append(aufruf)
    z.append("")
    for name, url in links:
        if mehrere and name:
            z.append(_lesbar(name))
        z.append(url)
        z.append("")
    if pdf_url:
        z.append("Zum Ausdrucken (print@home):")
        z.append(pdf_url)
        z.append("")
    z.append(f"{besitz} persönlich und nicht übertragbar.")

    if englisch:
        z += ["", "— — —", ""]
        z.append(f"Hi {anrede}")
        z.append("")
        z.append(
            f"we're glad to welcome you to Lake Thun from {von} to {bis}. "
            f"Your PanoramaCard Thunersee gives you free travel on the entire "
            f"STI bus network plus discounts on boat trips, mountain railways, "
            f"the St. Beatus Caves and more. Tap the link above to save the "
            f"card to your phone (Apple Wallet, or PassWallet on Android). "
            f"It is valid from your first night, including arrival and "
            f"departure day.")

    z += ["", "Liebe Grüsse / Best regards"]
    return "\n".join(z)
