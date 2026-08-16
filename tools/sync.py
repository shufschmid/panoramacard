"""Liest neue Mails und pflegt die Ablage: Buchungen, Aenderungen, Stornos, Karten.

Der Abruf ist inkrementell - je Ordner wird die zuletzt gelesene UID gemerkt.
Alle Schritte sind mehrfach ausfuehrbar, ein erneutes Einlesen schadet also
nicht. Mit --alles wird der Merker ignoriert und alles neu gelesen.

Aufruf:  python tools/sync.py [--alles] [--still]
"""
import pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.postfach import lies_env, postfach, neue_nachrichten, ORDNER, AIRBNB, FERATEL
from panoramacard.parser import parse
from panoramacard.kartenmail import lies as lies_karten
from panoramacard.pruefungen import ueberschneidungen
from panoramacard.db import Ablage

ROOT = pathlib.Path(__file__).resolve().parents[1]
alles = "--alles" in sys.argv
still = "--still" in sys.argv
env = lies_env(ROOT/".env")
db = Ablage(ROOT/"daten"/"panoramacard.sqlite")

RE_CODE = re.compile(r"reservations/details/([A-Z0-9]{8,12})")
zahl = dict(gelesen=0, neu=0, geaendert=0, storniert=0, karten=0)

def absender(msg):
    return (msg.get("From") or "").lower()

with postfach(env) as M:
    for ordner in ORDNER:
        letzte, gueltig = (0, None) if alles else db.stand(ordner)
        try:
            uidvalidity, posteingang = neue_nachrichten(M, ordner, letzte, gueltig)
        except Exception as e:
            print(f"  {ordner}: nicht lesbar ({type(e).__name__})")
            continue
        if not posteingang:
            if not still: print(f"  {ordner}: nichts Neues")
            continue

        hoechste = letzte
        for uid, msg in posteingang:
            zahl["gelesen"] += 1
            hoechste = max(hoechste, uid)
            vorlage = msg.get("X-Template") or ""
            von = absender(msg)

            if AIRBNB in von and vorlage == "BOOKING_CONFIRMATION_TO_HOST":
                b = parse(msg.as_bytes())
                if not b.ok:
                    print(f"  ! {b.voller_name}: {b.problems}")
                elif db.merke_buchung(b):
                    zahl["neu"] += 1
            elif AIRBNB in von and vorlage == "ALTERATION_ACCEPTED":
                for c in set(RE_CODE.findall(msg.as_bytes().decode("utf-8", "replace"))):
                    if db.buchung(c):
                        db.setze(c, geaendert_am=msg.get("Date")); zahl["geaendert"] += 1
            elif AIRBNB in von and vorlage.startswith("CANCELLATIONS_"):
                for c in set(RE_CODE.findall(msg.as_bytes().decode("utf-8", "replace"))):
                    if db.buchung(c) and not db.buchung(c)["storniert_am"]:
                        db.setze(c, storniert_am=msg.get("Date")); zahl["storniert"] += 1
            elif FERATEL in von:
                km = lies_karten(msg)
                for k in km.karten:
                    db.merke_links(k.nummer, k.name, k.mobile_url, km.pdf_url)
                    zahl["karten"] += 1

        db.merke_stand(ordner, uidvalidity, hoechste)
        if not still:
            print(f"  {ordner}: {len(posteingang)} neue Nachricht(en) bis UID {hoechste}")

# Karten den Buchungen zuordnen, sobald die Blatt-Nr. bekannt ist
zugeordnet = 0
for row in db.buchungen():
    if not row["blatt_nr"]: continue
    for k in db.con.execute(
            "SELECT * FROM karten WHERE blatt_nr = ? AND code IS NULL",
            (row["blatt_nr"],)).fetchall():
        db.merke_karte(k["kartennummer"], row["code"], row["blatt_nr"])
        zugeordnet += 1

print(f"\ngelesen {zahl['gelesen']} · neu {zahl['neu']} · geändert {zahl['geaendert']} · "
      f"storniert {zahl['storniert']} · Kartenlinks {zahl['karten']} · zugeordnet {zugeordnet}")

paare = ueberschneidungen(db.buchungen())
if paare:
    print(f"\n!! {len(paare)} ÜBERSCHNEIDUNG(EN) - es gibt nur eine Wohnung:")
    for a, b in paare:
        print(f"   {a['code']} {a['nachname']} {a['anreise']}..{a['abreise']}"
              f"   <->   {b['code']} {b['nachname']} {b['anreise']}..{b['abreise']}")
db.close()
