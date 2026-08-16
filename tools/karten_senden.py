"""Verschickt die Gaestekarten eines Meldescheins.

Aufruf:  python tools/karten_senden.py BLATT_NR [--echt]
Ohne --echt nur Trockenlauf: Dialog oeffnen, pruefen, wieder schliessen.
"""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.deskline import Deskline, Umgebung

ROOT = pathlib.Path(__file__).resolve().parents[1]
blatt = sys.argv[1]
echt = "--echt" in sys.argv

env = {}
for line in (ROOT/".env").read_text(encoding="utf-8").splitlines():
    if "=" in line and not line.strip().startswith("#"):
        k, v = line.split("=", 1); env[k.strip()] = v.strip()
ziel = env["MAIL_ADDRESS"]

print(f"Blatt {blatt} -> {ziel}   ({'ECHTER VERSAND' if echt else 'Trockenlauf'})\n")
u = Umgebung.aus_env(ROOT/".env")
with Deskline(u, headless=True, shots=ROOT/"screenshots") as dl:
    dl.login()
    r = dl.karten_versenden(blatt, ziel, dry_run=not echt)
    print("Karten im Dialog:", r["karten"])
    print("Versendet:", r["versendet"])
