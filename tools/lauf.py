"""Der taegliche Lauf. Fuer den Windows-Aufgabenplaner gedacht.

Aufruf:  python tools/lauf.py [--trocken] [--tage N]
--trocken meldet nichts, zeigt aber, was faellig waere.
"""
import pathlib, sys, traceback
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from panoramacard.postfach import lies_env
from panoramacard.db import Ablage
from panoramacard.ablauf import lauf, melde_probleme, VORLAUF_TAGE
from panoramacard.versand import sende

ROOT = pathlib.Path(__file__).resolve().parents[1]
trocken = "--trocken" in sys.argv
tage = VORLAUF_TAGE
if "--tage" in sys.argv:
    tage = int(sys.argv[sys.argv.index("--tage") + 1])

env = lies_env(ROOT/".env")
env["_ENV_PFAD"] = ROOT/".env"
db = Ablage(ROOT/"daten"/"panoramacard.sqlite")
try:
    b = lauf(env, db, trocken=trocken, vorlauf=tage)
    print(f"gelesen {b.gelesen} · gemeldet {len(b.gemeldet)} · "
          f"benachrichtigt {len(b.benachrichtigt)} · Probleme {len(b.probleme)}")
    for g in b.gemeldet: print("  gemeldet:", g)
    for n in b.benachrichtigt: print("  Mail an dich:", n)
    for betreff, _ in b.probleme: print("  PROBLEM:", betreff)
    for h in b.hinweise: print("  Hinweis:", h)
    if not trocken:
        melde_probleme(env, b)
except Exception:
    spur = traceback.format_exc()
    print(spur)
    if not trocken:
        try:
            sende(env, env["BENACHRICHTIGUNG_AN"],
                  "PanoramaCard: Lauf abgebrochen", spur)
        except Exception:
            pass
finally:
    db.close()
