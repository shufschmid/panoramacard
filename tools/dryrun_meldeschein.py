"""Trockenlauf: fuellt den Meldeschein einer Buchung aus, OHNE zu speichern -
und beweist das hinterher, indem es in der Meldeschein-Liste nachsieht.

Die Gegenprobe ist kein Luxus. Dieser Trockenlauf hat schon zweimal eine
echte Meldung erzeugt, ohne dass es jemand bemerkte. Nimmt die Buchung aus
der Ablage, so wie es der taegliche Lauf tut.

Aufruf:  python tools/dryrun_meldeschein.py BESTAETIGUNGSCODE
"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.ablauf import _als_buchung
from panoramacard.db import Ablage
from panoramacard.deskline import Deskline, Umgebung

ROOT = pathlib.Path(__file__).resolve().parents[1]
if len(sys.argv) < 2:
    sys.exit(__doc__)
code = sys.argv[1]

db = Ablage(ROOT/"daten"/"panoramacard.sqlite")
b = db.buchung(code)
db.close()
if b is None:
    sys.exit(f"Buchung {code} ist nicht in der Ablage. Erst: python tools/sync.py")
if b["blatt_nr"]:
    sys.exit(f"{code} ist schon gemeldet (Meldeschein {b['blatt_nr']}). Ein "
             "Trockenlauf dafuer waere sinnlos und die Gegenprobe nicht eindeutig.")

buchung = _als_buchung(b)
print(f"Buchung  : {b['code']}")
print(f"Gast     : Nachname {b['nachname']!r} / Vorname {b['vorname']!r}")
print(f"Zeitraum : {b['anreise']} bis {b['abreise']}  ({buchung.naechte} Naechte)")
print(f"Personen : {b['personen']}")
print(f"Herkunft : {b['herkunft'] or '(keine)'}  /  Ort: {b['stadt'] or 'unbekannt'}\n")

u = Umgebung.aus_env(ROOT/".env")
with Deskline(u, headless=True, shots=ROOT/"screenshots") as dl:
    print("Anmelden ..."); dl.login()
    vorher = dl.finde_blatt_nr(b["nachname"], b["anreise"], b["abreise"])
    if vorher:
        sys.exit(f"ABBRUCH: In Deskline steht schon Meldeschein {vorher} zu dieser "
                 "Buchung, die Ablage weiss nichts davon. Erst klaeren:\n"
                 f"    sqlite: blatt_nr fuer {code} auf {vorher} setzen, oder den "
                 "Meldeschein in Deskline loeschen.")
    print("Formular oeffnen ..."); dl.oeffne_neumeldung()
    print("Ausfuellen (Trockenlauf, es wird NICHT gespeichert) ...")
    bild = dl.fuelle(buchung, dry_run=True)
    print("Screenshot:", bild)
    print("Gegenprobe in der Meldeschein-Liste ...")
    nachher = dl.finde_blatt_nr(b["nachname"], b["anreise"], b["abreise"])

if nachher:
    print(f"\n!! ACHTUNG: Der Trockenlauf hat GESPEICHERT - Meldeschein {nachher}.")
    print("   Entweder in Deskline loeschen oder in die Ablage uebernehmen und")
    print(f"   die Karten verschicken: python tools/karten_senden.py {nachher} --echt")
    sys.exit(2)
print("\nGegenprobe bestanden: kein Meldeschein entstanden. Wirklich trocken.")
