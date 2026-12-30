"""Baut die Nachricht, die der Gast ueber Airbnb bekommt.

Wortlaut und Aufbau stammen aus der bisherigen Formulierung des Gastgebers,
ergaenzt um die konkreten Leistungen laut thunersee.ch und die praktischen
Hinweise zur Wohnung. Die Links stehen bewusst als nackter Text auf eigenen
Zeilen - Airbnb-Nachrichten koennen keinen verlinkten Text darstellen, wohl
aber eine URL.

Reihenfolge seit Dezember 2026: Begrüssung, dann die Hinweise zur Wohnung,
dann die Gästekarte, zuletzt der Kontakt. Was der Gast bei der Ankunft
braucht, steht damit oben.

Nur Deutsch. Die englische Kurzfassung ist im September 2026 auf Wunsch des
Gastgebers entfallen.
"""
from __future__ import annotations

from datetime import date

LEISTUNGEN = [
    "50% auf das Thun-Panorama, das Spiezer Zügli und die Panoramabrücke Sigriswil",
    "20% auf die BLS-Schifffahrt auf Thuner- und Brienzersee",
    "20% auf die Bergbahnen Niesen, Stockhorn und Niederhorn sowie die St. Beatus-Höhlen",
    "kostenlose öffentliche Stadtführungen in Thun",
]

#: Praktische Hinweise zur Wohnung, jeweils als (du, ihr) - die Nachricht
#: wechselt bei mehreren Gaesten durchgehend in den Plural.
HINWEISE = [
    ("Alle wichtigen Informationen (z.B. Self-Check-in) findest du in der "
     "Airbnb-App sowie im Gästebeschrieb in der Wohnung.",
     "Alle wichtigen Informationen (z.B. Self-Check-in) findet ihr in der "
     "Airbnb-App sowie im Gästebeschrieb in der Wohnung."),
    ("Rechts von der Treppe siehst du die Parkplätze. Du parkst auf der "
     "Nr. 15. Der Platz ist zudem mit einem Panorama-Loft-Schild "
     "gekennzeichnet. Die Kette kannst du einfach abnehmen.",
     "Rechts von der Treppe seht ihr die Parkplätze. Ihr parkt auf der "
     "Nr. 15. Der Platz ist zudem mit einem Panorama-Loft-Schild "
     "gekennzeichnet. Die Kette könnt ihr einfach abnehmen."),
    ("Wenn du die Wohnung betrittst, ist es vermutlich dunkel – bitte nicht "
     "erschrecken 😊. Wir haben die Vorhänge gezogen, damit es etwas kühler ist.",
     "Wenn ihr die Wohnung betretet, ist es vermutlich dunkel – bitte nicht "
     "erschrecken 😊. Wir haben die Vorhänge gezogen, damit es etwas kühler ist."),
    ("Falls du den Beamer benutzen möchtest: Neben dem Sofa findest du ein "
     "Kabel, mit dem du dein Telefon verbinden kannst. Danach einfach den "
     "Beamer mit der Fernbedienung einschalten und direkt Filme, Serien oder "
     "Videos über dein Smartphone schauen.",
     "Falls ihr den Beamer benutzen möchtet: Neben dem Sofa findet ihr ein "
     "Kabel, mit dem ihr euer Telefon verbinden könnt. Danach einfach den "
     "Beamer mit der Fernbedienung einschalten und direkt Filme, Serien oder "
     "Videos über euer Smartphone schauen."),
    ("Wenn du Abfall entsorgen möchtest, benutze bitte die offiziellen "
     "Abfallsäcke unter dem Spülbecken. Auf dem Parkplatz visavis der "
     "Hauptstrasse befindet sich ein Container, wo du den Müll entsorgen "
     "kannst. Es ist aber auch völlig in Ordnung, wenn du den Abfall in der "
     "Wohnung lässt.",
     "Wenn ihr Abfall entsorgen möchtet, benutzt bitte die offiziellen "
     "Abfallsäcke unter dem Spülbecken. Auf dem Parkplatz visavis der "
     "Hauptstrasse befindet sich ein Container, wo ihr den Müll entsorgen "
     "könnt. Es ist aber auch völlig in Ordnung, wenn ihr den Abfall in der "
     "Wohnung lässt."),
]

#: Schliesst die Nachricht ab, nach dem Teil zur Gästekarte.
KONTAKT = (
    "Bei Fragen kannst du uns jederzeit über die Airbnb-App kontaktieren "
    "oder telefonisch unter 0041 76 474 35 00 erreichen.",
    "Bei Fragen könnt ihr uns jederzeit über die Airbnb-App kontaktieren "
    "oder telefonisch unter 0041 76 474 35 00 erreichen.")


#: Der Zutritt steht nach dem Parkplatz, also an dieser Stelle der HINWEISE.
ZUTRITT_NACH = 2


def _zutritt(tuercode: str, mehrere: bool) -> str:
    """Hinweis zum Smartlock. Der Code selbst steht in .env (TUERCODE)."""
    if mehrere:
        return (
            f"Die Tür öffnet ihr mit einem Code, den ihr direkt an der Tür "
            f"eingebt: {tuercode}. Falls es beim ersten Mal nicht klappt, "
            "einfach nochmals probieren. Mit demselben Code schliesst ihr die "
            "Tür von aussen auch wieder ab, von innen genügt der Knopf auf dem "
            "Smartlock. Der Schlüssel liegt weiterhin in der Box, ist aber nur "
            "noch für Notfälle gedacht.")
    return (
        f"Die Tür öffnest du mit einem Code, den du direkt an der Tür "
        f"eingibst: {tuercode}. Falls es beim ersten Mal nicht klappt, "
        "einfach nochmals probieren. Mit demselben Code schliesst du die "
        "Tür von aussen auch wieder ab, von innen genügt der Knopf auf dem "
        "Smartlock. Der Schlüssel liegt weiterhin in der Box, ist aber nur "
        "noch für Notfälle gedacht.")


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
         personen: int | None = None, tuercode: str | None = None) -> str:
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
        f"begrüssen zu dürfen.")
    z.append("")

    # Zuerst die Wohnung: das braucht der Gast bei der Ankunft.
    hinweise = [ihr if mehrere else du for du, ihr in HINWEISE]
    if tuercode:
        hinweise.insert(ZUTRITT_NACH, _zutritt(tuercode, mehrere))
    for hinweis in hinweise:
        z += [hinweis, ""]

    # Danach die Gästekarte.
    z += ["— — —", ""]
    z.append(
        f"{karte} PanoramaCard Thunersee, um von "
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

    z += ["", "— — —", ""]
    z += [KONTAKT[1] if mehrere else KONTAKT[0], ""]
    z.append("Liebe Grüsse, Isabelle")
    return "\n".join(z)
