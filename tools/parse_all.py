"""Laeuft ueber alle Mails im Postfach und zeigt, was der Parser erkennt."""
import imaplib, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.parser import parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
env = {}
for line in (ROOT/".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1); env[k.strip()] = v.strip()

M = imaplib.IMAP4_SSL(env["MAIL_IMAP_HOST"], int(env["MAIL_IMAP_PORT"]))
M.login(env["MAIL_ADDRESS"], env["MAIL_PASSWORD"]); M.select("INBOX", readonly=True)
ok, ids = M.search(None, "ALL")

gut = schlecht = 0
ohne_herkunft = []
probleme = []
print(f"{'Code':<11} {'Nachname / Vorname':<30} {'Anreise':<11} {'Abr.':<11} {'P':<4} Herkunft")
print("-" * 108)
for num in ids[0].split():
    ok, d = M.fetch(num, "(BODY.PEEK[])")
    b = parse(d[0][1])
    if b.ok:
        gut += 1
        pers = f"{b.erwachsene}E" + (f"+{b.kinder}K" if b.kinder else "") + (f"+{b.kleinkinder}B" if b.kleinkinder else "")
        print(f"{b.code:<11} {(str(b.nachname)+' / '+str(b.vorname))[:29]:<30} "
              f"{b.anreise!s:<11} {b.abreise!s:<11} {pers:<4} {b.herkunft or '— FEHLT —'}")
        if not b.herkunft: ohne_herkunft.append(b.code)
    else:
        schlecht += 1
        probleme.append((num.decode(), b.voller_name, b.problems))

print("-" * 108)
print(f"\nErkannt: {gut}   Fehlgeschlagen: {schlecht}")
print(f"Ohne Herkunftsangabe: {len(ohne_herkunft)}  {ohne_herkunft}")
if probleme:
    print("\nProbleme:")
    for n, name, ps in probleme:
        print(f"  [{n}] {name}")
        for p in ps: print(f"        - {p}")
M.logout()
