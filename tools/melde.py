"""ECHTE Meldung: legt einen Meldeschein an und speichert ihn.

Aufruf:  python tools/melde.py BESTAETIGUNGSCODE
Prueft nach dem Speichern den Abgabenbetrag gegen Personen x Naechte x 3.50.
"""
import imaplib, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.parser import parse
from panoramacard.deskline import Deskline, Umgebung
from panoramacard.laender import deskline_land

TAXE = 3.50
ROOT = pathlib.Path(__file__).resolve().parents[1]
code = sys.argv[1]

env = {}
for line in (ROOT/".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1); env[k.strip()] = v.strip()

M = imaplib.IMAP4_SSL(env["MAIL_IMAP_HOST"], int(env["MAIL_IMAP_PORT"]))
M.login(env["MAIL_ADDRESS"], env["MAIL_PASSWORD"]); M.select("INBOX", readonly=True)
ok, ids = M.search(None, "ALL")
b = None
for num in ids[0].split():
    ok, d = M.fetch(num, "(BODY.PEEK[])")
    k = parse(d[0][1])
    if k.code == code: b = k; break
M.logout()
if b is None: sys.exit(f"Buchung {code} nicht gefunden")

# Sperre: bei ueberschneidenden aktiven Buchungen fehlt uns eine Storno-Mail.
from panoramacard.db import Ablage
from panoramacard.pruefungen import kollidiert
_db = Ablage(ROOT/"daten"/"panoramacard.sqlite")
_konflikte = kollidiert(_db.buchungen(), code)
_db.close()
if _konflikte:
    print(f"ABBRUCH: {code} ueberschneidet sich mit einer anderen aktiven Buchung.")
    for k in _konflikte:
        print(f"   {k['code']}  {k['nachname']}  {k['anreise']}..{k['abreise']}")
    print("Es gibt nur eine Wohnung - vermutlich fehlt eine Stornierungsmail.")
    sys.exit(1)

land = deskline_land(b.land)
erwartet = b.personen * b.naechte * TAXE
print(f"Buchung  : {b.code}")
print(f"Gast     : {b.nachname} / {b.vorname}")
print(f"Zeitraum : {b.anreise} bis {b.abreise} ({b.naechte} Naechte)")
print(f"Personen : {b.personen}")
print(f"Herkunft : {b.herkunft or '(keine)'} -> {land[0]} / Ort: {b.stadt or 'unbekannt'}")
print(f"Erwarteter Abgabenbetrag: {erwartet:.2f}\n")

u = Umgebung.aus_env(ROOT/".env")
with Deskline(u, headless=True, shots=ROOT/"screenshots") as dl:
    print("Anmelden ..."); dl.login()
    print("Formular oeffnen ..."); dl.oeffne_neumeldung()
    print("Ausfuellen ...")
    dl.fuelle(b, dry_run=False)
    print("Kontrolle vor dem Speichern:")
    for k2, v in dl.letzte_werte.items(): print(f"    {k2:26} {v!r}")
    print("\nSPEICHERN (echte Meldung) ...")
    betrag = dl.speichern_und_bleiben()
    print("Abgabenbetrag laut Deskline:", betrag)
    dl.page.screenshot(path=str(ROOT/"screenshots"/f"gespeichert_{b.code}.png"), full_page=True)
    if betrag and f"{erwartet:.2f}" in betrag.replace(",", "."):
        print(f"✓ Betrag stimmt mit {erwartet:.2f} ueberein")
    else:
        print(f"!! ACHTUNG: erwartet {erwartet:.2f} - bitte pruefen")
