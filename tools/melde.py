"""ECHTE Meldung von Hand - auf demselben Weg wie der taegliche Lauf.

Legt den Meldeschein an, verschickt die Gaestekarten, wartet auf die Kartenmail
und legt die Gastnachricht ins Postfach. Vor allem aber traegt es alles in die
Ablage ein: Frueher fehlte genau das, und der naechste Lauf meldete dieselbe
Buchung ein zweites Mal.

Gedacht fuer Buchungen, die der Lauf bewusst liegen laesst, etwa nach einer
Aenderungsmail. Die Ueberschneidungssperre bleibt in Kraft - wer sie umgehen
will, traegt erst die fehlende Stornierung nach (tools/storniere.py).

Aufruf:  python tools/melde.py BESTAETIGUNGSCODE
"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.ablauf import (Bericht, benachrichtige, melde,
                                 warte_auf_kartenmail)
from panoramacard.db import Ablage
from panoramacard.deskline import Deskline, DesklineFehler, Umgebung
from panoramacard.postfach import lies_env
from panoramacard.pruefungen import kollidiert

ROOT = pathlib.Path(__file__).resolve().parents[1]
if len(sys.argv) < 2:
    sys.exit(__doc__)
code = sys.argv[1]

env = lies_env(ROOT/".env")
db = Ablage(ROOT/"daten"/"panoramacard.sqlite")

b = db.buchung(code)
if b is None:
    sys.exit(f"Buchung {code} ist nicht in der Ablage. Erst: python tools/sync.py")
if b["blatt_nr"]:
    sys.exit(f"{code} ist schon gemeldet: Meldeschein {b['blatt_nr']}. "
             "Es wird nicht doppelt gemeldet.")
if b["storniert_am"]:
    sys.exit(f"{code} ist storniert ({b['storniert_am']}). Stornierte Buchungen "
             "werden nicht gemeldet. Falls das falsch ist: "
             f"python tools/storniere.py {code} --rueckgaengig")
konflikte = kollidiert(db.buchungen(), code)
if konflikte:
    print(f"ABBRUCH: {code} ueberschneidet sich mit einer anderen aktiven Buchung.")
    for k in konflikte:
        print(f"   {k['code']}  {k['nachname']}  {k['anreise']}..{k['abreise']}")
    sys.exit("Es gibt nur eine Wohnung - vermutlich fehlt eine Stornierungsmail.")

print(f"Buchung  : {b['code']}")
print(f"Gast     : {b['nachname']} / {b['vorname']}")
print(f"Zeitraum : {b['anreise']} bis {b['abreise']}")
print(f"Personen : {b['personen']}")
print(f"Herkunft : {b['herkunft'] or '(keine)'} / Ort: {b['stadt'] or 'unbekannt'}")
if b["geaendert_am"]:
    print(f"Hinweis  : Airbnb meldete eine Aenderung am {b['geaendert_am']} - "
          "Daten oben bitte gegen Airbnb geprueft haben.")
print()

bericht = Bericht()
blatt = None
u = Umgebung.aus_env(ROOT/".env")
try:
    with Deskline(u, headless=True, shots=ROOT/"screenshots") as dl:
        print("Anmelden und melden ...")
        dl.login()
        blatt = melde(dl, db, b, bericht)
        if blatt:
            print(f"Meldeschein {blatt} gespeichert. Karten verschicken ...")
            r = dl.karten_versenden(blatt, env["MAIL_ADDRESS"], dry_run=False)
            for nr in r["karten"]:
                db.merke_karte(nr, code, blatt)
            print("Karten:", ", ".join(r["karten"]))
except DesklineFehler as e:
    bericht.problem(f"Fehler bei {b['vorname']} {b['nachname']}", str(e))

if blatt:
    print("Auf die Kartenmail von feratel warten ...")
    warte_auf_kartenmail(env, db, [k["kartennummer"] for k in db.karten(code)])
    if not benachrichtige(env, db, code, bericht):
        bericht.problem(
            f"Karten nicht eingetroffen: {b['vorname']} {b['nachname']}",
            f"Meldeschein {blatt} steht, die Kartenmail von feratel ist aber "
            "nicht angekommen. Der naechste Lauf fasst nach.")

print()
for g in bericht.gemeldet:
    print("gemeldet     :", g)
for n in bericht.benachrichtigt:
    print("Mail an dich :", n)
for betreff, text in bericht.probleme:
    print(f"PROBLEM      : {betreff}")
    print(text)
    print()
db.close()
