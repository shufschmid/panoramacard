"""Kleine SQLite-Ablage, die Buchung, Meldeschein und Karten verknuepft.

Der Schluessel ist der Airbnb-Bestaetigungscode. Er verhindert Doppel-
meldungen und traegt die Blatt-Nr., ueber die spaeter die Karten gefunden
werden. Kartennummern tauchen sowohl in Deskline als auch in der
feratel-Mail auf - darueber laufen die Links zusammen.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS buchungen (
    code            TEXT PRIMARY KEY,
    nachname        TEXT,
    vorname         TEXT,
    anreise         TEXT,
    abreise         TEXT,
    personen        INTEGER,
    herkunft        TEXT,
    land_deskline   TEXT,
    stadt           TEXT,
    thread_id       TEXT,
    blatt_nr        TEXT,
    gemeldet_am     TEXT,
    versendet_am    TEXT,
    fehler          TEXT,
    geaendert_am    TEXT,
    benachrichtigt_am TEXT,
    storniert_am    TEXT,
    ausgeblendet_am TEXT,
    gesehen_am      TEXT
);
CREATE TABLE IF NOT EXISTS merker (
    schluessel      TEXT PRIMARY KEY,
    wert            TEXT
);
CREATE TABLE IF NOT EXISTS postfach_stand (
    ordner          TEXT PRIMARY KEY,
    uidvalidity     TEXT,
    letzte_uid      INTEGER
);
CREATE TABLE IF NOT EXISTS karten (
    kartennummer    TEXT PRIMARY KEY,
    code            TEXT,
    blatt_nr        TEXT,
    name            TEXT,
    mobile_url      TEXT,
    pdf_url         TEXT,
    mail_am         TEXT,
    FOREIGN KEY (code) REFERENCES buchungen(code)
);
"""


def _iso(w) -> str | None:
    if w is None:
        return None
    if isinstance(w, (date, datetime)):
        return w.isoformat()
    return str(w)


class Ablage:
    def __init__(self, pfad: Path):
        self.pfad = pfad
        pfad.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(pfad)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        # Nachruesten fuer Ablagen, die vor dieser Spalte entstanden sind
        spalten = {r[1] for r in self.con.execute("PRAGMA table_info(buchungen)")}
        if "geaendert_am" not in spalten:
            self.con.execute("ALTER TABLE buchungen ADD COLUMN geaendert_am TEXT")
        if "benachrichtigt_am" not in spalten:
            self.con.execute("ALTER TABLE buchungen ADD COLUMN benachrichtigt_am TEXT")
        if "storniert_am" not in spalten:
            self.con.execute("ALTER TABLE buchungen ADD COLUMN storniert_am TEXT")
        if "ausgeblendet_am" not in spalten:
            self.con.execute("ALTER TABLE buchungen ADD COLUMN ausgeblendet_am TEXT")
        self.con.commit()

    def close(self):
        self.con.close()

    # ------------------------------------------------------------- Buchungen
    def merke_buchung(self, b) -> bool:
        """Legt eine Buchung an, falls neu. Gibt True zurueck, wenn sie neu war.

        Bereits bekannte Buchungen werden NICHT ueberschrieben - sonst
        verloere man Blatt-Nr. und Versandzeitpunkt.
        """
        vorhanden = self.con.execute(
            "SELECT 1 FROM buchungen WHERE code = ?", (b.code,)).fetchone()
        if vorhanden:
            return False
        self.con.execute(
            """INSERT INTO buchungen
               (code, nachname, vorname, anreise, abreise, personen,
                herkunft, stadt, thread_id, gesehen_am)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (b.code, b.nachname, b.vorname, _iso(b.anreise), _iso(b.abreise),
             b.personen, b.herkunft, b.stadt, b.thread_id,
             datetime.now().isoformat(timespec="seconds")))
        self.con.commit()
        return True

    def setze(self, code: str, **felder) -> None:
        if not felder:
            return
        zuweisung = ", ".join(f"{k} = ?" for k in felder)
        self.con.execute(f"UPDATE buchungen SET {zuweisung} WHERE code = ?",
                         (*[_iso(v) for v in felder.values()], code))
        self.con.commit()

    def buchung(self, code: str) -> sqlite3.Row | None:
        return self.con.execute(
            "SELECT * FROM buchungen WHERE code = ?", (code,)).fetchone()

    def buchungen(self) -> list[sqlite3.Row]:
        return self.con.execute(
            "SELECT * FROM buchungen ORDER BY anreise DESC").fetchall()

    def offen(self, bis: date) -> list[sqlite3.Row]:
        """Buchungen, die noch nicht gemeldet sind und bald anreisen."""
        return self.con.execute(
            """SELECT * FROM buchungen
               WHERE gemeldet_am IS NULL AND anreise <= ?
               ORDER BY anreise""", (_iso(bis),)).fetchall()

    # ---------------------------------------------------------------- Karten
    def merke_karte(self, kartennummer: str, code: str | None,
                    blatt_nr: str | None, name: str | None = None) -> None:
        self.con.execute(
            """INSERT INTO karten (kartennummer, code, blatt_nr, name)
               VALUES (?,?,?,?)
               ON CONFLICT(kartennummer) DO UPDATE SET
                 code = COALESCE(excluded.code, karten.code),
                 blatt_nr = COALESCE(excluded.blatt_nr, karten.blatt_nr),
                 name = COALESCE(excluded.name, karten.name)""",
            (kartennummer, code, blatt_nr, name))
        self.con.commit()

    def merke_links(self, kartennummer: str, name: str | None,
                    mobile_url: str, pdf_url: str | None) -> None:
        """Traegt die Links aus der feratel-Mail nach.

        Die Karte wurde beim Versand schon angelegt; hier kommen nur die
        Adressen dazu. Ist sie unbekannt, legen wir sie trotzdem an - dann
        sieht man in der Oberflaeche, dass etwas nicht zusammenpasst.
        """
        self.con.execute(
            """INSERT INTO karten (kartennummer, name, mobile_url, pdf_url, mail_am)
               VALUES (?,?,?,?,?)
               ON CONFLICT(kartennummer) DO UPDATE SET
                 name = COALESCE(karten.name, excluded.name),
                 mobile_url = excluded.mobile_url,
                 pdf_url = excluded.pdf_url,
                 mail_am = excluded.mail_am""",
            (kartennummer, name, mobile_url, pdf_url,
             datetime.now().isoformat(timespec="seconds")))
        self.con.commit()

    # ---------------------------------------------------------------- Merker
    def merker(self, schluessel: str) -> str | None:
        z = self.con.execute("SELECT wert FROM merker WHERE schluessel = ?",
                             (schluessel,)).fetchone()
        return z["wert"] if z else None

    def setze_merker(self, schluessel: str, wert: str) -> None:
        self.con.execute(
            """INSERT INTO merker (schluessel, wert) VALUES (?,?)
               ON CONFLICT(schluessel) DO UPDATE SET wert = excluded.wert""",
            (schluessel, wert))
        self.con.commit()

    # -------------------------------------------------------- Postfach-Stand
    def stand(self, ordner: str) -> tuple[int, str | None]:
        z = self.con.execute(
            "SELECT letzte_uid, uidvalidity FROM postfach_stand WHERE ordner = ?",
            (ordner,)).fetchone()
        return (z["letzte_uid"], z["uidvalidity"]) if z else (0, None)

    def merke_stand(self, ordner: str, uidvalidity: str, letzte_uid: int) -> None:
        self.con.execute(
            """INSERT INTO postfach_stand (ordner, uidvalidity, letzte_uid)
               VALUES (?,?,?)
               ON CONFLICT(ordner) DO UPDATE SET
                 uidvalidity = excluded.uidvalidity,
                 letzte_uid = excluded.letzte_uid""",
            (ordner, uidvalidity, letzte_uid))
        self.con.commit()

    def karten(self, code: str) -> list[sqlite3.Row]:
        return self.con.execute(
            "SELECT * FROM karten WHERE code = ? ORDER BY kartennummer",
            (code,)).fetchall()

    def karten_ohne_links(self) -> list[sqlite3.Row]:
        return self.con.execute(
            "SELECT * FROM karten WHERE mobile_url IS NULL").fetchall()
