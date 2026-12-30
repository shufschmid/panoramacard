"""Schickt fuer jede Buchung mit neuen Kartenlinks eine Mail an den Gastgeber.

Aufruf:  python tools/benachrichtige.py [--vorschau] [CODE]
--vorschau zeigt die Mail nur an, ohne sie zu verschicken.
Jede Buchung wird hoechstens einmal gemeldet (Spalte benachrichtigt_am).
"""
import pathlib, sys
from datetime import date, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.postfach import lies_env
from panoramacard.db import Ablage
from panoramacard.nachricht import text as gastnachricht
from panoramacard.versand import sende

ROOT = pathlib.Path(__file__).resolve().parents[1]
env = lies_env(ROOT/".env")
db = Ablage(ROOT/"daten"/"panoramacard.sqlite")
vorschau = "--vorschau" in sys.argv
nur = next((a for a in sys.argv[1:] if not a.startswith("--")), None)

def kurz(iso): return date.fromisoformat(iso).strftime("%d.%m.") if iso else "?"

versendet = 0
for b in db.buchungen():
    if nur and b["code"] != nur: continue
    if b["benachrichtigt_am"] and not nur: continue
    karten = [k for k in db.karten(b["code"]) if k["mobile_url"]]
    if not karten: continue

    koerper = gastnachricht(
        b["vorname"], b["anreise"], b["abreise"],
        [(k["name"], k["mobile_url"]) for k in karten],
        karten[0]["pdf_url"], personen=b["personen"],
        tuercode=env.get("TUERCODE"))
    gast = f"{b['vorname'] or ''} {b['nachname'] or ''}".strip()
    betreff = f"Gästekarte bereit: {gast}, {kurz(b['anreise'])}–{kurz(b['abreise'])}"

    kopf = (f"Buchung {b['code']} · Meldeschein {b['blatt_nr']} · "
            f"{len(karten)} Karte(n)\n"
            f"Airbnb-Verlauf: https://www.airbnb.ch/hosting/thread/{b['thread_id']}\n"
            f"{'-'*66}\n\n")

    if vorschau:
        print(f"=== An {env['BENACHRICHTIGUNG_AN']}\n=== {betreff}\n")
        print(kopf + koerper)
        continue

    sende(env, env["BENACHRICHTIGUNG_AN"], betreff, kopf + koerper)
    db.setze(b["code"], benachrichtigt_am=datetime.now().isoformat(timespec="seconds"))
    versendet += 1
    print(f"  gesendet: {betreff}")

print(f"\n{versendet} Mail(s) verschickt" if not vorschau else "\n(nur Vorschau)")
db.close()
