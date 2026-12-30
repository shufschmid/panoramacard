"""Der tägliche Ablauf: Postfach lesen, faellige Buchungen melden, Karten
verschicken, Nachricht bereitstellen - und bei Problemen Bescheid geben.

Grundhaltung: Vor jedem Schreibzugriff auf Deskline wird geprueft. Was nicht
sicher ist, wird nicht gemeldet, sondern gemailt. Ausnahme ist die
Betragskontrolle - den Betrag berechnet Deskline erst beim Speichern.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .db import Ablage
from .deskline import Deskline, DesklineFehler, Umgebung
from .kartenmail import lies as lies_karten
from .laender import deskline_land
from .nachricht import text as gastnachricht
from .parser import parse
from .postfach import (AIRBNB, FERATEL, ORDNER, hoechste_uid,
                       neue_nachrichten, postfach)
from .pruefungen import kollidiert
from .versand import sende

VORLAUF_TAGE = 3
TAXE = 3.50
RE_CODE = re.compile(r"reservations/details/([A-Z0-9]{8,12})")
#: So oft darf Deskline stumm scheitern, bevor gemailt wird. Kurze
#: Stoerungen sind dort normal, und drei Tage Vorlauf fangen sie ab.
FEHLVERSUCHE_BIS_MAIL = 3


@dataclass
class Bericht:
    gemeldet: list[str] = field(default_factory=list)
    benachrichtigt: list[str] = field(default_factory=list)
    probleme: list[tuple[str, str]] = field(default_factory=list)   # (Betreff, Text)
    hinweise: list[str] = field(default_factory=list)   # nur Protokoll, keine Mail
    gelesen: int = 0

    def problem(self, betreff: str, text: str) -> None:
        self.probleme.append((betreff, text))


# ------------------------------------------------------------------ Postfach
def mailabgleich(env: dict, db: Ablage, alles: bool = False) -> dict:
    """Liest neue Mails und pflegt die Ablage. Mehrfach ausfuehrbar."""
    zahl = dict(gelesen=0, neu=0, geaendert=0, storniert=0, karten=0,
                uebersprungen=[])
    with postfach(env) as M:
        for ordner in ORDNER:
            letzte, gueltig = (0, None) if alles else db.stand(ordner)
            try:
                uidvalidity, eingang = neue_nachrichten(M, ordner, letzte, gueltig)
            except Exception:
                continue
            hoechste = letzte
            for uid, msg in eingang:
                zahl["gelesen"] += 1
                hoechste = max(hoechste, uid)
                vorlage = msg.get("X-Template") or ""
                von = (msg.get("From") or "").lower()
                roh = msg.as_bytes()

                if AIRBNB in von and vorlage == "BOOKING_CONFIRMATION_TO_HOST":
                    b = parse(roh)
                    if b.ok and db.merke_buchung(b):
                        zahl["neu"] += 1
                elif AIRBNB in von and vorlage == "ALTERATION_ACCEPTED":
                    for c in set(RE_CODE.findall(roh.decode("utf-8", "replace"))):
                        if db.buchung(c):
                            db.setze(c, geaendert_am=msg.get("Date"))
                            zahl["geaendert"] += 1
                elif AIRBNB in von and vorlage.startswith("CANCELLATIONS_"):
                    for c in set(RE_CODE.findall(roh.decode("utf-8", "replace"))):
                        z = db.buchung(c)
                        if z and not z["storniert_am"]:
                            db.setze(c, storniert_am=msg.get("Date"))
                            zahl["storniert"] += 1
                elif FERATEL in von:
                    km = lies_karten(msg)
                    for k in km.karten:
                        db.merke_links(k.nummer, k.name, k.mobile_url, km.pdf_url)
                        zahl["karten"] += 1
            if eingang:
                db.merke_stand(ordner, uidvalidity, hoechste)

            # Wachhund. Nach dem Abgleich muss unser Lesestand die hoechste
            # vorhandene UID sein. Liegt Post darueber, hat der Abruf sie
            # uebersehen - und zwar lautlos, ohne Fehlermeldung. Genau so
            # stand der Abruf im August eine Woche still, waehrend der Lauf
            # jeden Morgen zufrieden "gelesen 0" meldete.
            stand, _ = db.stand(ordner)
            try:
                vorhanden = hoechste_uid(M, ordner)
            except Exception:
                vorhanden = 0      # Verbindung weg; der naechste Lauf prueft erneut
            if vorhanden > stand:
                zahl["uebersprungen"].append((ordner, stand, vorhanden))

    for row in db.buchungen():
        if not row["blatt_nr"]:
            continue
        for k in db.con.execute(
                "SELECT * FROM karten WHERE blatt_nr = ? AND code IS NULL",
                (row["blatt_nr"],)).fetchall():
            db.merke_karte(k["kartennummer"], row["code"], row["blatt_nr"])
    return zahl


# -------------------------------------------------------------- Faelligkeit
def _offen(b) -> bool:
    return (not b["gemeldet_am"] and not b["blatt_nr"]
            and not b["storniert_am"] and not b["ausgeblendet_am"]
            and b["anreise"] and b["abreise"])


def faellige(db: Ablage, vorlauf: int = VORLAUF_TAGE) -> list:
    """Buchungen, deren Anreise bevorsteht und die noch nicht gemeldet sind.

    Bewusst nur kuenftige Anreisen. Wer schon da ist und nie gemeldet wurde,
    wird nicht stillschweigend nachgemeldet - das ist eine Entscheidung des
    Gastgebers, keine Nachtarbeit eines Skripts.
    """
    heute = date.today().isoformat()
    grenze = (date.today() + timedelta(days=vorlauf)).isoformat()
    return [b for b in db.buchungen()
            if _offen(b) and heute <= b["anreise"] <= grenze]


def verpasste(db: Ablage) -> list:
    """Schon angereist oder abgereist, aber nie gemeldet."""
    heute = date.today().isoformat()
    return [b for b in db.buchungen() if _offen(b) and b["anreise"] < heute]


def nachzufassen(db: Ablage) -> list:
    """Gemeldet, aber die Gastnachricht steht noch aus.

    Meist wartet hier nur die Kartenmail von feratel. Der Lauf, der den
    Meldeschein anlegt, gibt ihr fuenf Minuten; braucht sie laenger, faellt
    die Buchung ohne diesen Nachlauf aus jeder Liste heraus - gemeldet, also
    nicht mehr faellig, und niemand schaut sie je wieder an.

    Nach der Abreise nicht mehr: die Karte gilt dann nicht mehr, und eine
    Meldung darueber waere nur noch Rauschen.
    """
    heute = date.today().isoformat()
    return [b for b in db.buchungen()
            if b["blatt_nr"] and not b["benachrichtigt_am"]
            and not b["storniert_am"] and not b["ausgeblendet_am"]
            and b["abreise"] and b["abreise"] >= heute]


def _hindernis(db: Ablage, b) -> str | None:
    """Grund, warum diese Buchung NICHT gemeldet werden darf - oder None."""
    if b["geaendert_am"]:
        return ("Airbnb hat eine Buchungsänderung gemeldet. Die Änderungsmail "
                "nennt keine Details, deshalb sind Reisedaten und Personenzahl "
                "unsicher. Bitte in Airbnb prüfen und danach\n"
                f"    python tools/melde.py {b['code']}")
    konflikte = kollidiert(db.buchungen(), b["code"])
    if konflikte:
        zeilen = "\n".join(
            f"    {k['code']}  {k['nachname']}  {k['anreise']} bis {k['abreise']}"
            for k in konflikte)
        return ("Der Zeitraum überschneidet sich mit einer anderen aktiven "
                f"Buchung:\n{zeilen}\n"
                "Es gibt nur eine Wohnung - vermutlich fehlt eine Stornomail.")
    if deskline_land(b["land_deskline"] or _land_aus(b)) is None:
        return (f"Das Land {_land_aus(b)!r} lässt sich keinem Deskline-Eintrag "
                "zuordnen. Bitte in panoramacard/laender.py ergänzen.")
    return None


def _land_aus(b) -> str | None:
    if not b["herkunft"]:
        return None
    return b["herkunft"].rsplit(",", 1)[-1].strip()


# ------------------------------------------------------------------- Melden
def _als_buchung(b):
    """Datenbankzeile in die Form bringen, die Deskline.fuelle erwartet."""
    from .parser import Buchung
    return Buchung(
        code=b["code"], nachname=b["nachname"], vorname=b["vorname"],
        stadt=b["stadt"], land=_land_aus(b),
        anreise=date.fromisoformat(b["anreise"]),
        abreise=date.fromisoformat(b["abreise"]),
        erwachsene=b["personen"] or 1,
        naechte=(date.fromisoformat(b["abreise"])
                 - date.fromisoformat(b["anreise"])).days)


def melde(dl: Deskline, db: Ablage, b, bericht: Bericht) -> str | None:
    """Legt den Meldeschein an und liefert die Blatt-Nr. zurueck."""
    gast = f"{b['vorname']} {b['nachname']}"
    dl.oeffne_neumeldung()
    dl.fuelle(_als_buchung(b), dry_run=False)
    betrag_text = dl.speichern_und_bleiben() or ""
    dl.page.click("button:visible:text-is('Schließen')")
    dl.page.wait_for_timeout(2500)

    erwartet = (b["personen"] or 1) * (
        date.fromisoformat(b["abreise"]) - date.fromisoformat(b["anreise"])).days * TAXE
    blatt = dl.finde_blatt_nr(b["nachname"], b["anreise"], b["abreise"])
    if not blatt:
        bericht.problem(
            f"Gemeldet, aber Meldeschein nicht wiedergefunden: {gast}",
            "Das Speichern lief durch, in der Liste ist der Eintrag aber nicht "
            "auffindbar. Bitte in Deskline nachsehen.")
        return None

    db.setze(b["code"], blatt_nr=blatt,
             gemeldet_am=datetime.now().isoformat(timespec="seconds"))
    bericht.gemeldet.append(f"{gast} ({blatt})")

    if f"{erwartet:.2f}" not in betrag_text.replace(",", "."):
        bericht.problem(
            f"⚠ Gemeldet, aber Betrag stimmt nicht: {gast}",
            f"Meldeschein {blatt} ist gespeichert.\n"
            f"Erwartet: {erwartet:.2f} ({b['personen']} Personen x Nächte x {TAXE})\n"
            f"Deskline sagt: {betrag_text or '(nichts abzulesen)'}\n\n"
            "Bitte in Deskline prüfen und gegebenenfalls korrigieren.")
    return blatt


# ------------------------------------------------------------------- Karten
def warte_auf_kartenmail(env: dict, db: Ablage, kartennummern: list[str],
                         minuten: int = 5) -> bool:
    """Fragt das Postfach wiederholt ab, bis die Links da sind."""
    ende = time.time() + minuten * 60
    while time.time() < ende:
        time.sleep(20)
        mailabgleich(env, db)
        fehlt = [nr for nr in kartennummern if not (db.con.execute(
            "SELECT mobile_url FROM karten WHERE kartennummer = ?",
            (nr,)).fetchone() or [None])[0]]
        if not fehlt:
            return True
    return False


def benachrichtige(env: dict, db: Ablage, code: str, bericht: Bericht) -> bool:
    b = db.buchung(code)
    karten = [k for k in db.karten(code) if k["mobile_url"]]
    if not karten:
        return False
    koerper = gastnachricht(
        b["vorname"], b["anreise"], b["abreise"],
        [(k["name"], k["mobile_url"]) for k in karten],
        karten[0]["pdf_url"], personen=b["personen"],
        tuercode=env.get("TUERCODE"))
    if not env.get("TUERCODE"):
        bericht.problem(
            "Türcode fehlt in der Gastnachricht",
            f"{b['vorname']} {b['nachname']}, {b['anreise']} bis {b['abreise']}\n"
            "In .env steht kein TUERCODE. Die Nachricht ging ohne den Hinweis "
            "zum Zutritt raus - bitte von Hand ergänzen.")
    gast = f"{b['vorname']} {b['nachname']}"
    kurz = lambda i: date.fromisoformat(i).strftime("%d.%m.")
    kopf = (f"Buchung {b['code']} · Meldeschein {b['blatt_nr']} · "
            f"{len(karten)} Karte(n)\n"
            f"Airbnb-Verlauf: https://www.airbnb.ch/hosting/thread/{b['thread_id']}\n"
            f"{'-' * 66}\n\n")
    sende(env, env["BENACHRICHTIGUNG_AN"],
          f"Gästekarte bereit: {gast}, {kurz(b['anreise'])}–{kurz(b['abreise'])}",
          kopf + koerper)
    db.setze(code, benachrichtigt_am=datetime.now().isoformat(timespec="seconds"),
             versendet_am=datetime.now().isoformat(timespec="seconds"))
    bericht.benachrichtigt.append(gast)
    return True


# -------------------------------------------------------------------- Lauf
def lauf(env: dict, db: Ablage, *, trocken: bool = False,
         vorlauf: int = VORLAUF_TAGE) -> Bericht:
    bericht = Bericht()
    try:
        abgleich = mailabgleich(env, db)
    except Exception as e:
        # Ohne frische Post wird nichts gemeldet - eine Stornierung koennte
        # sonst uebersehen werden. Kurze Stoerungen sind normal und bekommen
        # dieselbe Nachsicht wie Deskline: erst nach drei Laeufen eine Mail.
        n = int(db.merker("postfach_fehlversuche") or 0) + 1
        db.setze_merker("postfach_fehlversuche", str(n))
        bericht.hinweise.append(
            f"Postfach nicht erreichbar ({type(e).__name__}), Fehlversuch {n}")
        if n >= FEHLVERSUCHE_BIS_MAIL:
            bericht.problem(
                f"Postfach seit {n} Läufen nicht erreichbar",
                f"{type(e).__name__}: {e}\n\nSolange das Postfach nicht "
                "lesbar ist, wird nichts gemeldet - eine Stornierung koennte "
                f"sonst uebersehen werden. Kurze Stoerungen sind normal, {n} "
                "Fehlversuche in Folge nicht mehr.")
        return bericht
    db.setze_merker("postfach_fehlversuche", "0")
    bericht.gelesen = abgleich["gelesen"]

    for ordner, stand, vorhanden in abgleich["uebersprungen"]:
        bericht.problem(
            f"Postfach steht: {ordner} wird nicht mehr vollstaendig gelesen",
            f"Im Ordner {ordner} liegt Post oberhalb unseres Lesestands:\n"
            f"    gelesen bis UID {stand}, vorhanden bis UID {vorhanden}\n\n"
            "Diese Nachrichten hat der Abruf nicht gesehen. Buchungen, "
            "Stornos und Gaestekarten daraus fehlen in der Ablage. Ein "
            "leerer Abruf meldet keinen Fehler, deshalb diese Gegenprobe."
            "\n\nAlles neu einlesen:\n"
            "    python tools/sync.py --alles")

    # Nachfassen, wo der Meldeschein steht und die Nachricht noch aussteht.
    # Erst nach dem Mailabgleich sind die Kartenlinks da - und vor jedem
    # vorzeitigen Ausstieg, sonst greift es an ruhigen Tagen nie.
    for b in nachzufassen(db):
        if not trocken and benachrichtige(env, db, b["code"], bericht):
            continue
        bericht.problem(
            f"Karten fehlen weiterhin: {b['vorname']} {b['nachname']}",
            f"Meldeschein {b['blatt_nr']} steht seit {b['gemeldet_am'] or '?'}, "
            "die Kartenmail von feratel ist immer noch nicht angekommen.\n"
            f"Anreise {b['anreise']}, Abreise {b['abreise']}.\n\n"
            "Karten in Deskline von Hand nachschicken:\n"
            f"    python tools/karten_senden.py {b['blatt_nr']} --echt\n"
            "Oder ausblenden, wenn es sich erledigt hat:\n"
            f"    python tools/ausblenden.py {b['code']}")

    # Storniert, aber Meldeschein steht noch
    for b in db.buchungen():
        if b["storniert_am"] and b["blatt_nr"] and not b["ausgeblendet_am"]:
            bericht.problem(
                f"Storniert nach Meldung: Meldeschein {b['blatt_nr']} löschen",
                f"{b['vorname']} {b['nachname']}, {b['anreise']} bis {b['abreise']}\n"
                f"Die Buchung wurde storniert, der Meldeschein {b['blatt_nr']} "
                "steht aber weiterhin in Deskline.")

    for b in verpasste(db):
        if b["abreise"] >= date.today().isoformat():
            bericht.problem(
                f"Gast im Haus, nicht gemeldet: {b['vorname']} {b['nachname']}",
                f"Anreise war am {b['anreise']}, Abreise {b['abreise']}.\n"
                "Die Automatisierung meldet nicht rückwirkend. Wenn du es "
                "nachholen willst:\n"
                f"    python tools/melde.py {b['code']}\n"
                "Sonst ausblenden mit:\n"
                f"    python tools/ausblenden.py {b['code']}")

    dran = faellige(db, vorlauf)
    if not dran:
        return bericht

    offen = []
    for b in dran:
        grund = _hindernis(db, b)
        if grund:
            bericht.problem(
                f"Nicht gemeldet: {b['vorname']} {b['nachname']}, "
                f"{b['anreise']} bis {b['abreise']}", grund)
        else:
            offen.append(b)
    if not offen or trocken:
        for b in offen:
            bericht.gemeldet.append(f"(Trockenlauf) {b['vorname']} {b['nachname']}")
        return bericht

    u = Umgebung.aus_env(env["_ENV_PFAD"])
    try:
        with Deskline(u, headless=True) as dl:
            dl.login()
            db.setze_merker("deskline_fehlversuche", "0")
            if dl.mfa_uebersprungen:
                bericht.problem(
                    "Deskline: Zwei-Faktor-Authentifizierung einrichten",
                    "Deskline verlangt nach dem Login die Einrichtung der "
                    "Zwei-Faktor-Authentifizierung. Der Lauf hat «Vorerst "
                    "überspringen» geklickt und normal weitergearbeitet.\n\n"
                    "Das geht nur, solange feratel den Knopf anbietet. Diese "
                    "Erinnerung kommt bei jedem Lauf mit Deskline-Anmeldung, "
                    "bis die Einrichtung erledigt ist.")
            for b in offen:
                try:
                    blatt = melde(dl, db, b, bericht)
                    if not blatt:
                        continue
                    ergebnis = dl.karten_versenden(blatt, env["MAIL_ADDRESS"],
                                                   dry_run=False)
                    for nr in ergebnis["karten"]:
                        db.merke_karte(nr, b["code"], blatt)
                except DesklineFehler as e:
                    bericht.problem(
                        f"Fehler bei {b['vorname']} {b['nachname']}", str(e))
    except Exception as e:
        n = int(db.merker("deskline_fehlversuche") or 0) + 1
        db.setze_merker("deskline_fehlversuche", str(n))
        if n >= FEHLVERSUCHE_BIS_MAIL:
            bericht.problem(
                f"Deskline seit {n} Läufen nicht erreichbar",
                f"{type(e).__name__}: {e}\n\nKurze Störungen sind normal, "
                f"{n} Fehlversuche in Folge nicht mehr.")
        return bericht

    # Auf die Kartenmails warten und benachrichtigen
    for b in offen:
        z = db.buchung(b["code"])
        if not z["blatt_nr"]:
            continue
        nummern = [k["kartennummer"] for k in db.karten(b["code"])]
        if nummern:
            warte_auf_kartenmail(env, db, nummern)
        if not benachrichtige(env, db, b["code"], bericht):
            bericht.problem(
                f"Karten nicht eingetroffen: {z['vorname']} {z['nachname']}",
                f"Meldeschein {z['blatt_nr']} steht, die Kartenmail von feratel "
                "ist aber nicht angekommen. Beim nächsten Lauf wird nachgefasst.")
    return bericht


def melde_probleme(env: dict, bericht: Bericht) -> None:
    for betreff, text in bericht.probleme:
        sende(env, env["BENACHRICHTIGUNG_AN"], betreff,
              text + "\n\n-- \nPanoramaCard-Automatisierung")
