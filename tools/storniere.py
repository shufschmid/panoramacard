"""Markiert eine Buchung von Hand als storniert.

Fuer Faelle, in denen die Stornomail fehlt - etwa weil sie vor Einrichtung
der Weiterleitung eintraf. Aendert nur die lokale Ablage, nichts in Deskline.

Aufruf:  python tools/storniere.py CODE [--rueckgaengig]
"""
import pathlib, sys
from datetime import datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.db import Ablage
from panoramacard.pruefungen import ueberschneidungen

ROOT = pathlib.Path(__file__).resolve().parents[1]
code = sys.argv[1]
zurueck = "--rueckgaengig" in sys.argv
db = Ablage(ROOT/"daten"/"panoramacard.sqlite")
b = db.buchung(code)
if not b: sys.exit(f"{code} nicht in der Ablage")

db.setze(code, storniert_am=None if zurueck else
         datetime.now().isoformat(timespec="seconds") + " (von Hand)")
print(f"{code} {b['nachname']} {b['anreise']}..{b['abreise']}: "
      f"{'wieder aktiv' if zurueck else 'als storniert markiert'}")
if b["blatt_nr"]:
    print(f"  ACHTUNG: dazu existiert Meldeschein {b['blatt_nr']} in Deskline "
          f"- der muss dort separat entfernt werden.")

paare = ueberschneidungen(db.buchungen())
print(f"\nVerbleibende Überschneidungen: {len(paare)}")
for a, c in paare[:20]:
    print(f"   {a['code']} {a['nachname']} {a['anreise']}..{a['abreise']}"
          f"   <->   {c['code']} {c['nachname']} {c['anreise']}..{c['abreise']}")
db.close()
