"""Holt die Kartenliste aus Deskline und verknuepft sie mit den Buchungen.

Zuordnung ueber Reisedatum + Nachname - beides steht in beiden Quellen.
Was nicht eindeutig passt, bleibt liegen und wird gemeldet.
"""
import pathlib, sys
from datetime import datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.deskline import Deskline, Umgebung
from panoramacard.db import Ablage

ROOT = pathlib.Path(__file__).resolve().parents[1]
db = Ablage(ROOT/"daten"/"panoramacard.sqlite")
u = Umgebung.aus_env(ROOT/".env")

def iso(d): return datetime.strptime(d, "%d.%m.%Y").date().isoformat()

with Deskline(u, headless=True, shots=ROOT/"screenshots") as dl:
    dl.login()
    karten = dl.karten_liste()
print(f"{len(karten)} Karten in Deskline\n")

buchungen = db.buchungen()
zugeordnet, offen = 0, []
for k in karten:
    von, bis = iso(k["von"]), iso(k["bis"])
    passend = [b for b in buchungen
               if b["anreise"] == von and b["abreise"] == bis
               and b["nachname"] and b["nachname"].lower() in k["gast"].lower()]
    if len(passend) == 1:
        b = passend[0]
        db.merke_karte(k["kartennummer"], b["code"], k["blatt_nr"], k["gast"])
        db.setze(b["code"], blatt_nr=k["blatt_nr"])
        zugeordnet += 1
        print(f"  {k['kartennummer']:12} -> {b['code']}  {b['nachname']:14} Blatt {k['blatt_nr']}")
    else:
        db.merke_karte(k["kartennummer"], None, k["blatt_nr"], k["gast"])
        offen.append((k["kartennummer"], k["gast"], k["von"], len(passend)))

print(f"\nZugeordnet: {zugeordnet}")
if offen:
    print("Nicht eindeutig zuordenbar:")
    for nr, gast, von, n in offen:
        print(f"  {nr:12} {gast:24} {von}  ({n} Treffer)")
db.close()
