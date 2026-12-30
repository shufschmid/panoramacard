"""Kleine Oberflaeche fuer den Alltag: welche Buchung ist wo, und wo sind die Links.

Start:  python web/app.py     ->  http://127.0.0.1:5000
Nur lesend - Meldungen und Kartenversand laufen weiterhin ueber die
Werkzeuge in tools/, damit hier kein Klick versehentlich etwas ausloest.
"""
from __future__ import annotations

import pathlib
import sys
from datetime import date, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from flask import Flask, render_template_string, jsonify

from panoramacard.db import Ablage
from panoramacard.nachricht import text as nachrichtentext
from panoramacard.postfach import lies_env

ROOT = pathlib.Path(__file__).resolve().parents[1]
DB = ROOT / "daten" / "panoramacard.sqlite"

app = Flask(__name__)


def zeilen():
    db = Ablage(DB)
    heute = date.today()
    tuercode = lies_env(ROOT / ".env").get("TUERCODE")
    aus = []
    for b in db.buchungen():
        karten = db.karten(b["code"])
        mit_links = [k for k in karten if k["mobile_url"]]
        anreise = date.fromisoformat(b["anreise"]) if b["anreise"] else None
        abreise = date.fromisoformat(b["abreise"]) if b["abreise"] else None
        if b["storniert_am"] and b["blatt_nr"]:
            status, klasse = "Meldeschein löschen", "wartet"
        elif b["storniert_am"]:
            status, klasse = "storniert", "storno"
        elif b["blatt_nr"] and mit_links:
            status, klasse = "Karten bereit", "bereit"
        elif b["blatt_nr"]:
            status, klasse = "gemeldet, Karten offen", "wartet"
        elif abreise and abreise < heute:
            status, klasse = "vorbei", "alt"
        elif anreise and abreise and anreise <= heute <= abreise:
            status, klasse = "im Haus", "wartet"
        else:
            status, klasse = "offen", "offen"
        aus.append({
            "code": b["code"],
            "gast": f"{b['vorname'] or ''} {b['nachname'] or ''}".strip(),
            "vorname": b["vorname"],
            "anreise": b["anreise"], "abreise": b["abreise"],
            "personen": b["personen"],
            "herkunft": b["herkunft"] or "—",
            "blatt": b["blatt_nr"], "status": status, "klasse": klasse,
            "anzahl_karten": len(karten), "anzahl_links": len(mit_links),
            "thread": b["thread_id"],
            "nachricht": nachrichtentext(
                b["vorname"], b["anreise"], b["abreise"],
                [(k["name"], k["mobile_url"]) for k in mit_links],
                mit_links[0]["pdf_url"] if mit_links else None,
                personen=b["personen"], tuercode=tuercode,
                ) if (mit_links and not b["storniert_am"]) else None,
            "bald": bool(anreise and heute <= anreise <= heute + timedelta(days=14)),
            "geaendert": bool(b["geaendert_am"]),
            "storniert": bool(b["storniert_am"]),
            "ausgeblendet": bool(b["ausgeblendet_am"]),
            "grund": ("storniert" if b["storniert_am"]
                      else "von Hand erledigt" if b["ausgeblendet_am"] else "vorbei"),
            "kuenftig": bool(b["abreise"] and date.fromisoformat(b["abreise"]) >= heute),
        })
    db.close()
    # Stornos gehoeren nicht in die Arbeitsliste - ausser es haengt noch ein
    # Meldeschein daran. Der muss in Deskline weg und darf nicht untergehen.
    # Die Arbeitsliste zeigt, was ansteht. Abgereistes, Storniertes und
    # von Hand Ausgeblendetes wandert in die eingeklappte Liste am Fuss.
    # Ausnahme: ein Storno mit noch offenem Meldeschein bleibt sichtbar -
    # der muss in Deskline weg.
    def gehoert_nach_unten(r):
        if r["ausgeblendet"]:
            return True
        if r["storniert"]:
            return not r["blatt"]
        return not r["kuenftig"]

    haupt = [r for r in aus if not gehoert_nach_unten(r)]
    erledigt = [r for r in aus if gehoert_nach_unten(r)]

    haupt.sort(key=lambda r: r["anreise"] or "")
    erledigt.sort(key=lambda r: r["anreise"] or "", reverse=True)
    return haupt, erledigt


SEITE = """<!doctype html><html lang="de"><head><meta charset="utf-8">
<title>PanoramaCard · Panorama-Loft am See</title>
<style>
 :root{--bg:#fbfbfa;--fg:#22201d;--mut:#6b665f;--lin:#e4e1db;--kar:#fff;
       --ok:#0f7b52;--warn:#9a6300;--alt:#8a8378;--akz:#1667c2}
 @media (prefers-color-scheme:dark){:root{--bg:#171614;--fg:#eceae6;--mut:#9a948a;
       --lin:#302d29;--kar:#201e1b;--ok:#5fc79b;--warn:#d9a441;--alt:#7d766c;--akz:#79b2f2}}
 *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--fg);
  font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
 .hu{max-width:1180px;margin:0 auto;padding:32px 20px 64px}
 h1{font-size:22px;margin:0 0 4px} .sub{color:var(--mut);margin:0 0 28px;font-size:14px}
 table{width:100%;border-collapse:collapse} th{text-align:left;font-size:12px;
  text-transform:uppercase;letter-spacing:.05em;color:var(--mut);
  padding:0 12px 8px;font-weight:600;border-bottom:1px solid var(--lin)}
 td{padding:12px;border-bottom:1px solid var(--lin);vertical-align:top}
 tr.bald td{background:var(--kar)}
 .gast{font-weight:600} .code{font:12px ui-monospace,monospace;color:var(--mut)}
 .zeit{white-space:nowrap} .mut{color:var(--mut)}
 .st{display:inline-block;padding:2px 9px;border-radius:99px;font-size:12px;
  font-weight:600;white-space:nowrap;border:1px solid currentColor}
 .bereit{color:var(--ok)} .wartet{color:var(--warn)} .offen{color:var(--akz)} .alt{color:var(--alt)}
 .storno{color:var(--alt)} tr.storno-zeile .gast{text-decoration:line-through}
 tr.storno-zeile td{opacity:.5}
 .storno-liste{margin-top:34px;color:var(--mut);font-size:13px}
 .storno-liste summary{cursor:pointer;color:var(--mut)}
 .storno-liste ul{margin:10px 0 0;padding-left:20px;line-height:1.9}
 .hinweis{background:var(--kar);border:1px solid var(--warn);border-radius:9px;
  padding:12px 16px;margin:0 0 22px;font-size:14px}
 button,a.knopf{font:inherit;font-size:13px;padding:5px 11px;border-radius:7px;
  border:1px solid var(--lin);background:var(--kar);color:var(--fg);cursor:pointer;
  text-decoration:none;display:inline-block;white-space:nowrap}
 button:hover,a.knopf:hover{border-color:var(--akz);color:var(--akz)}
 button[disabled]{opacity:.35;cursor:default} button[disabled]:hover{border-color:var(--lin);color:var(--fg)}
 .wrap{overflow-x:auto}
 td:last-child{white-space:nowrap;width:1%}
 td:last-child button,td:last-child a.knopf{margin-left:6px}
 .warnung{color:var(--warn);font-size:12px;font-weight:600;margin-top:4px;cursor:help}
 tr.vorbei td{opacity:.62}
</style></head><body><div class="hu">
<h1>PanoramaCard · Panorama-Loft am See</h1>
<p class="sub">{{ zeilen|length }} aktive Buchungen · <span class="st bereit">Karten bereit</span>
 heisst: Links sind da und können an den Gast geschickt werden.</p>
{% if konflikte %}<div class="hinweis"><b>⚠ Überschneidende Buchungen</b> — es gibt nur eine
Wohnung, also fehlt vermutlich eine Stornierung:<ul>
{% for a, b in konflikte %}<li>{{ a.nachname }} {{ a.anreise }}–{{ a.abreise }}
 ({{ a.code }}) ↔ {{ b.nachname }} {{ b.anreise }}–{{ b.abreise }} ({{ b.code }})</li>{% endfor %}
</ul></div>{% endif %}
<div class="wrap"><table>
<thead><tr><th>Gast</th><th>Zeitraum</th><th>Pers.</th><th>Herkunft</th>
<th>Meldeschein</th><th>Status</th><th></th></tr></thead><tbody>
{% for r in zeilen %}
<tr class="{{ 'bald' if r.bald and not r.storniert }} {{ '' if r.kuenftig else 'vorbei' }} {{ 'storno-zeile' if r.storniert }}">
 <td><div class="gast">{{ r.gast }}</div><div class="code">{{ r.code }}</div></td>
 <td class="zeit">{{ r.anreise }}<br><span class="mut">{{ r.abreise }}</span></td>
 <td>{{ r.personen }}</td>
 <td class="mut">{{ r.herkunft }}</td>
 <td class="code">{{ r.blatt or '—' }}</td>
 <td><span class="st {{ r.klasse }}">{{ r.status }}</span>
     {% if r.anzahl_karten %}<div class="code">{{ r.anzahl_links }}/{{ r.anzahl_karten }} Links</div>{% endif %}
     {% if r.geaendert %}<div class="warnung" title="Airbnb meldete eine Buchungsänderung. Die Mail enthält keine Details – Personenzahl und Daten in Airbnb prüfen.">⚠ nachträglich geändert</div>{% endif %}</td>
 <td style="text-align:right">
   <button {% if not r.nachricht %}disabled{% endif %}
     onclick="kopieren(this,'{{ r.code }}')">Nachricht kopieren</button>
   {% if r.thread %}<a class="knopf" target="_blank"
     href="https://www.airbnb.ch/hosting/thread/{{ r.thread }}">→ Airbnb</a>{% endif %}
 </td>
</tr>
{% endfor %}
</tbody></table></div>
{% if erledigt %}
<details class="storno-liste"><summary>{{ erledigt|length }} ausgeblendete Buchungen</summary>
<ul>{% for r in erledigt %}<li>{{ r.anreise }} – {{ r.abreise }} · {{ r.gast }}
 <span class="code">{{ r.code }}</span> · {{ r.grund }}</li>{% endfor %}</ul></details>
{% endif %}
</div>
<script>
async function kopieren(btn, code){
  const r = await fetch('/nachricht/' + code);
  const d = await r.json();
  if(!d.text){ btn.textContent = 'keine Links'; return; }
  await navigator.clipboard.writeText(d.text);
  const alt = btn.textContent; btn.textContent = 'kopiert ✓';
  setTimeout(() => btn.textContent = alt, 1600);
}
</script></body></html>"""


@app.get("/")
def uebersicht():
    from panoramacard.pruefungen import ueberschneidungen
    db = Ablage(DB)
    konflikte = ueberschneidungen(db.buchungen(), ab_datum=date.today())
    db.close()
    aktiv, erledigt = zeilen()
    return render_template_string(SEITE, zeilen=aktiv, erledigt=erledigt,
                                  konflikte=konflikte)


@app.get("/nachricht/<code>")
def nachricht(code: str):
    aktiv, erledigt = zeilen()
    for r in aktiv + erledigt:
        if r["code"] == code:
            return jsonify({"text": r["nachricht"]})
    return jsonify({"text": None}), 404


if __name__ == "__main__":
    print(f"Ablage: {DB}")
    print("Oberflaeche: http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
