"""Blendet eine Buchung im Dashboard aus. Ruehrt Deskline nicht an.

Fuer Altlasten und Sonderfaelle, die von Hand erledigt wurden und die
Arbeitsliste nur noch zustellen.

Aufruf:  python tools/ausblenden.py CODE [CODE...] [--rueckgaengig]
"""
import pathlib, sys
from datetime import datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.db import Ablage

ROOT = pathlib.Path(__file__).resolve().parents[1]
zurueck = "--rueckgaengig" in sys.argv
codes = [a for a in sys.argv[1:] if not a.startswith("--")]
db = Ablage(ROOT/"daten"/"panoramacard.sqlite")
for code in codes:
    b = db.buchung(code)
    if not b:
        print(f"  {code}: nicht in der Ablage"); continue
    db.setze(code, ausgeblendet_am=None if zurueck else
             datetime.now().isoformat(timespec="seconds"))
    zustand = "wieder sichtbar" if zurueck else "ausgeblendet"
    print(f"  {code}  {b['nachname']} {b['anreise']}..{b['abreise']}: {zustand}")
    if b["blatt_nr"] and not zurueck:
        print(f"      Meldeschein {b['blatt_nr']} bleibt in Deskline bestehen.")
db.close()
