"""Trockenlauf: fuellt den Meldeschein einer Buchung aus, OHNE zu speichern.

Aufruf:  python tools/dryrun_meldeschein.py [BESTAETIGUNGSCODE]
"""
import imaplib, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.parser import parse
from panoramacard.deskline import Deskline, Umgebung
from panoramacard.laender import deskline_land

ROOT = pathlib.Path(__file__).resolve().parents[1]
gesucht = sys.argv[1] if len(sys.argv) > 1 else "HMYSQRR3YD"

env = {}
for line in (ROOT/".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1); env[k.strip()] = v.strip()

M = imaplib.IMAP4_SSL(env["MAIL_IMAP_HOST"], int(env["MAIL_IMAP_PORT"]))
M.login(env["MAIL_ADDRESS"], env["MAIL_PASSWORD"]); M.select("INBOX", readonly=True)
ok, ids = M.search(None, "ALL")
buchung = None
for num in ids[0].split():
    ok, d = M.fetch(num, "(BODY.PEEK[])")
    b = parse(d[0][1])
    if b.code == gesucht:
        buchung = b; break
M.logout()
if buchung is None:
    sys.exit(f"Buchung {gesucht} nicht im Postfach gefunden")

land = deskline_land(buchung.land)
print(f"Buchung  : {buchung.code}")
print(f"Gast     : Nachname {buchung.nachname!r} / Vorname {buchung.vorname!r}")
print(f"Zeitraum : {buchung.anreise} bis {buchung.abreise}  ({buchung.naechte} Naechte)")
print(f"Personen : {buchung.personen}  (E{buchung.erwachsene} K{buchung.kinder} B{buchung.kleinkinder})")
print(f"Herkunft : {buchung.herkunft or '(keine)'}  ->  {land[0]}")
print(f"Stadt    : {buchung.stadt or 'unbekannt'}\n")

u = Umgebung.aus_env(ROOT/".env")
with Deskline(u, headless=True, shots=ROOT/"screenshots") as dl:
    print("Anmelden ..."); dl.login()
    print("Formular oeffnen ..."); dl.oeffne_neumeldung()
    print("Ausfuellen (Trockenlauf, es wird NICHT gespeichert) ...")
    bild = dl.fuelle(buchung, dry_run=True)
    print("Screenshot:", bild)
