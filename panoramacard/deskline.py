"""Bedient den feratel-Deskline-WebClient.

Sicherheitsprinzip: `dry_run=True` fuellt das Formular vollstaendig aus,
speichert es aber nicht. Gespeichert wird nur, wenn der Aufrufer das
ausdruecklich verlangt - eine Meldung geht an die Meldebehoerde.
"""
from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

from .laender import deskline_land
from .parser import Buchung

PLZ_UNBEKANNT = "1111"
#: Deskline schlaegt zu jeder PLZ einen Ort nach. Loest sich ein Platzhalter
#: auf, brauchen wir einen, der ins Leere greift: fuer Russland wird aus 1111
#: die Moskauer PLZ 111141 und aus dem Wohnort 'Moscow'.
PLZ_PLATZHALTER = (PLZ_UNBEKANNT, "000000")
TEXT_UNBEKANNT = "unbekannt"
BEGLEITUNG_VORNAME = "Begleitung v."
#: Zwischenseite nach dem Login, die zur Einrichtung der 2FA auffordert.
MFA_SEITE = "/Account/MfaSecurityEnhancement"
#: Wohin die Anmeldung fuehren darf: ans Ziel oder auf die 2FA-Zwischenseite.
#: Nur am Pfad gemessen - die Zwischenseite traegt den Rueckweg als returnUrl.
RE_NACH_LOGIN = re.compile(
    r"^https://[^/?#]+/[^?#]*(visitorregistrationforms/|"
    + re.escape(MFA_SEITE.lstrip("/")) + ")")


class DesklineFehler(RuntimeError):
    """Etwas stimmte nicht - lieber abbrechen als falsch melden."""


@dataclass
class Umgebung:
    login_route: str
    benutzer: str
    passwort: str
    property_guid: str

    @classmethod
    def aus_env(cls, pfad: Path) -> "Umgebung":
        werte = {}
        for zeile in pfad.read_text(encoding="utf-8").splitlines():
            if "=" in zeile and not zeile.strip().startswith("#"):
                k, v = zeile.split("=", 1)
                werte[k.strip()] = v.strip()
        return cls(
            login_route=werte["DESKLINE_LOGIN_ROUTE"],
            benutzer=werte["DESKLINE_USER"],
            passwort=werte["DESKLINE_PASS"],
            property_guid=werte["DESKLINE_PROPERTY_GUID"],
        )

    @property
    def gaestemeldungen_url(self) -> str:
        return ("https://webclient4.deskline.net/GRI/de/visitorregistrationforms"
                f"/guestregistration/{self.property_guid}")


def _de(d: date) -> str:
    return d.strftime("%d.%m.%Y")


class Deskline:
    def __init__(self, umgebung: Umgebung, *, headless: bool = True,
                 shots: Path | None = None):
        self.u = umgebung
        self.headless = headless
        self.shots = shots or Path.cwd() / "screenshots"
        self.shots.mkdir(parents=True, exist_ok=True)
        self._pw = None
        self.page: Page | None = None
        #: Wahr, sobald login() die 2FA-Aufforderung ueberspringen musste.
        self.mfa_uebersprungen = False

    # ---------------------------------------------------------------- Aufbau
    def __enter__(self) -> "Deskline":
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless)
        self._ctx = self._browser.new_context(
            viewport={"width": 1700, "height": 1400}, locale="de-CH",
            timezone_id="Europe/Zurich")
        self.page = self._ctx.new_page()
        return self

    def __exit__(self, *exc):
        with contextlib.suppress(Exception):
            self._browser.close()
        with contextlib.suppress(Exception):
            self._pw.stop()

    # ----------------------------------------------------------- Anmeldung
    def login(self) -> None:
        p = self.page
        # Wichtig: ueber /GRI/de/login einsteigen. /GRI/de setzt eine
        # Ruecksprungadresse, die es in der Anwendung nicht gibt -> 404.
        p.goto(self.u.login_route, wait_until="domcontentloaded", timeout=60_000)
        p.wait_for_selector("#Password", timeout=30_000)
        p.fill("#Username", self.u.benutzer)
        p.fill("#Password", self.u.passwort)
        p.click("button:has-text('Login')")
        # Nicht auf die Uhr warten, sondern auf das Ziel: der OIDC-Rueckweg
        # laeuft ueber mehrere Weiterleitungen und dauert unterschiedlich lang.
        # Seit Dezember 2026 schiebt feratel davor die Aufforderung, die
        # Zwei-Faktor-Authentifizierung einzurichten.
        try:
            p.wait_for_url(RE_NACH_LOGIN, timeout=60_000)
        except Exception as e:
            raise DesklineFehler(f"Anmeldung fuehrte nach {p.url}") from e
        if MFA_SEITE in p.url:
            self._mfa_ueberspringen()
        p.wait_for_load_state("load", timeout=60_000)
        p.wait_for_timeout(2000)

    def _mfa_ueberspringen(self) -> None:
        """Klickt 'Vorerst überspringen' - mit dem Gastgeber so abgemacht.

        Nur genau diesen Knopf. Bietet feratel ihn nicht mehr an, ist die
        Einrichtung Pflicht geworden, und das kann nur der Gastgeber tun.
        """
        p = self.page
        knopf = p.locator("button:visible:has-text('Vorerst überspringen')")
        try:
            knopf.wait_for(timeout=15_000)
        except Exception as e:
            raise DesklineFehler(
                "Deskline verlangt die Zwei-Faktor-Authentifizierung und "
                "bietet 'Vorerst überspringen' nicht mehr an. Sie muss von "
                "Hand eingerichtet werden.") from e
        knopf.click()
        self.mfa_uebersprungen = True
        try:
            p.wait_for_url("**/visitorregistrationforms/**", timeout=60_000)
        except Exception as e:
            raise DesklineFehler(
                f"Nach 'Vorerst überspringen' fuehrte die Anmeldung nach "
                f"{p.url.split('?')[0]}") from e

    def oeffne_neumeldung(self) -> None:
        p = self.page
        p.goto(self.u.gaestemeldungen_url, wait_until="domcontentloaded", timeout=60_000)
        p.wait_for_timeout(5000)
        p.click("button:visible:has-text('Neuer Meldeschein')")
        p.wait_for_timeout(1200)
        p.click(":visible:text('Individualgast')")
        p.wait_for_selector("#mainGuestSurname", timeout=30_000)
        p.wait_for_timeout(2500)

    # ------------------------------------------------------------ Bausteine
    def _datum(self, feld_id: str, wert: date) -> None:
        p = self.page
        feld = p.locator(f"#{feld_id}")
        feld.click()
        feld.fill("")
        feld.type(_de(wert), delay=20)
        p.keyboard.press("Escape")      # Kalender-Popup schliessen
        p.wait_for_timeout(250)

    def _dropdown(self, select_id: str, bezeichnung: str) -> None:
        """Bedient ein bootstrap-select: Knopf oeffnen, Eintrag anklicken.

        Wir klicken die sichtbare Liste statt den verborgenen <select> zu
        setzen - nur so bekommt Angular die Aenderung sicher mit.
        """
        p = self.page
        self._plz_dialog_schliessen(300)
        feld = p.locator(f"#{select_id}")
        if feld.count() == 0:
            raise DesklineFehler(f"Auswahlfeld {select_id} nicht gefunden")
        # Das bootstrap-select-Widget ist ein Geschwister des <select>, nicht
        # dessen Elternelement. Also den naechsten Vorfahren nehmen, der den
        # Aufklapp-Knopf enthaelt.
        gruppe = feld.locator(
            "xpath=ancestor::div[.//button[contains(@class,'dropdown-toggle')]][1]")
        if gruppe.count() == 0:
            raise DesklineFehler(f"Aufklapp-Widget zu {select_id} nicht gefunden")
        gruppe.locator("button.dropdown-toggle").first.click()
        p.wait_for_timeout(400)

        suche = gruppe.locator("input[type='search'], .bs-searchbox input")
        if suche.count() and suche.first.is_visible():
            suche.first.fill(bezeichnung)
            p.wait_for_timeout(400)

        eintrag = gruppe.locator("ul.dropdown-menu li a span.text").filter(
            has_text=bezeichnung)
        treffer = [eintrag.nth(i) for i in range(eintrag.count())
                   if eintrag.nth(i).inner_text().strip() == bezeichnung]
        if not treffer:
            raise DesklineFehler(
                f"Eintrag {bezeichnung!r} in {select_id} nicht gefunden")
        treffer[0].click()
        p.wait_for_timeout(400)

        gewaehlt = gruppe.locator("button.dropdown-toggle .filter-option").first.inner_text().strip()
        if bezeichnung not in gewaehlt:
            raise DesklineFehler(
                f"{select_id}: erwartet {bezeichnung!r}, angezeigt {gewaehlt!r}")

    def _plz_dialog_schliessen(self, warten_ms: int = 1200) -> bool:
        """Deskline schlaegt zu einer PLZ passende Land/Ort-Kombinationen vor.

        Wir uebernehmen die nicht - das waere erfundene Information - sondern
        schliessen den Dialog und behalten unsere eigenen Werte. Solange er
        offen ist, blockiert er jeden weiteren Klick.
        """
        p = self.page
        dialog = p.locator("#zipCodeCityCountryModal")
        # Der Dialog erscheint verzoegert nach dem Verlassen des PLZ-Felds.
        with contextlib.suppress(Exception):
            dialog.wait_for(state="visible", timeout=warten_ms)
        with contextlib.suppress(Exception):
            if dialog.is_visible():
                dialog.locator("button:visible:has-text('Schließen')").first.click()
                dialog.wait_for(state="hidden", timeout=10_000)
                p.wait_for_timeout(300)
                return True
        return False

    def _felder_beruhigt(self, praefix: str, ruhe_ms: int = 2600,
                         hoechstens_ms: int = 9000) -> tuple[str, str]:
        """Liest PLZ und Ort, bis sie eine Weile unveraendert bleiben.

        Deskline schreibt das Ergebnis seiner Ort-Suche verzoegert in die
        Felder, rund zwei Sekunden nach dem Verlassen der PLZ. Wer sofort
        zurueckliest, sieht noch die eigenen Werte und merkt nicht, dass sie
        gleich ueberschrieben werden.
        """
        p = self.page
        takt = 300
        werte = (p.input_value(f"#{praefix}ZipCode"),
                 p.input_value(f"#{praefix}City"))
        ruhig = verstrichen = 0
        while verstrichen < hoechstens_ms:
            p.wait_for_timeout(takt)
            verstrichen += takt
            jetzt = (p.input_value(f"#{praefix}ZipCode"),
                     p.input_value(f"#{praefix}City"))
            ruhig = ruhig + takt if jetzt == werte else 0
            werte = jetzt
            if ruhig >= ruhe_ms:
                break
        return werte

    def _adresse(self, praefix: str, stadt: str | None) -> None:
        """Traegt Strasse, PLZ und Ort ein.

        Zwei Fallen, und beide entscheidet die Reihenfolge.

        Zum einen oeffnet Deskline beim Verlassen des PLZ-Felds einen
        Auswahldialog, und dessen Schliessen leert die Felder wieder.

        Zum anderen schlaegt Deskline zur PLZ eine Ort-Kombination nach und
        schreibt das Ergebnis verzoegert in beide Felder: findet es nichts,
        leert es den Ort, findet es etwas, ersetzt es ihn. Frueher wurden
        PLZ und Ort zusammen gesetzt und danach wiederholt - ein Rennen
        gegen diese Abfrage, das bei Russland jedes Mal verloren ging.

        Deshalb jetzt: erst die PLZ, das Nachschlagen auslaufen lassen, dann
        den Ort. Danach gibt es nichts mehr, was ihn ueberschreiben koennte.
        Loest sich ein Platzhalter auf, kommt der naechste an die Reihe -
        leer lassen geht nicht, ohne PLZ verweigert Deskline das Speichern.
        """
        p = self.page
        ort = stadt or TEXT_UNBEKANNT
        for plz in PLZ_PLATZHALTER:
            for _ in range(2):
                p.fill(f"#{praefix}Street", TEXT_UNBEKANNT)
                p.fill(f"#{praefix}City", "")
                p.fill(f"#{praefix}ZipCode", plz)
                p.click(f"#{praefix}Street")   # PLZ verlassen, solange der Ort leer ist
                self._plz_dialog_schliessen(1500)
                if self._felder_beruhigt(praefix)[0].strip() != plz:
                    break                      # aufgeloest - dieser Platzhalter taugt nicht
                p.fill(f"#{praefix}City", ort)
                self._plz_dialog_schliessen(800)
                ist_plz, ist_ort = self._felder_beruhigt(praefix)
                if ist_plz.strip() == plz and ist_ort.strip() == ort:
                    return
        raise DesklineFehler(
            f"{praefix}: PLZ/Ort liessen sich nicht setzen "
            f"(PLZ={p.input_value(f'#{praefix}ZipCode')!r}, "
            f"Ort={p.input_value(f'#{praefix}City')!r})")

    def gelesene_werte(self, anzahl_begleiter: int) -> dict[str, str]:
        """Liest zurueck, was wirklich im Formular steht."""
        p = self.page
        felder = ["Arrival", "PlannedDeparture", "Departure", "Surname",
                  "FirstName", "ZipCode", "City", "Street"]
        werte = {f"mainGuest{f}": p.input_value(f"#mainGuest{f}") for f in felder}
        for i in range(anzahl_begleiter):
            for f in ["Surname", "FirstName", "ZipCode", "City", "Street"]:
                werte[f"guest{i}{f}"] = p.input_value(f"#guest{i}{f}")
        return werte

    def _gk_zustimmungen_setzen(self) -> int:
        """Hakt alle 'Zustimmung Gastdaten-Weitergabe an GK' an."""
        p = self.page
        gesetzt = 0
        felder = p.locator("input[type='checkbox']:visible")
        for i in range(felder.count()):
            box = felder.nth(i)
            umfeld = box.locator("xpath=ancestor::*[self::div or self::label][1]")
            with contextlib.suppress(Exception):
                if "Weitergabe an GK" in umfeld.inner_text():
                    if not box.is_checked():
                        box.check()
                    gesetzt += 1
        return gesetzt

    def _telefonvorwahlen_entfernen(self) -> int:
        """Entfernt die automatisch eingetragene Landesvorwahl aus dem Telefonfeld.

        Deskline setzt beim Waehlen des Landes die Vorwahl ins Telefonfeld
        ('+33 ', bei 'XX Unbekannt' nur ein Leerzeichen). Ohne nachfolgende
        Nummer weist die Validierung das Speichern mit 'Ungueltige
        Telefonnummer' zurueck. Eine echte Nummer bleibt unangetastet.
        """
        import re
        p = self.page
        felder = p.locator("input[ng-model$='.Phone']")
        if felder.count() == 0:
            return 0
        if not felder.first.is_visible():           # unter 'Mehr Details'
            umschalter = p.locator("a:visible:has-text('Mehr Details')")
            for i in range(umschalter.count()):
                with contextlib.suppress(Exception):
                    umschalter.nth(i).click()
                    p.wait_for_timeout(500)
        nur_vorwahl = re.compile(r"^\+?\d{0,4}\s*$")
        geleert = 0
        felder = p.locator("input[ng-model$='.Phone']:visible")
        for i in range(felder.count()):
            with contextlib.suppress(Exception):
                if nur_vorwahl.match(felder.nth(i).input_value() or ""):
                    felder.nth(i).fill("")
                    geleert += 1
        return geleert

    def _gast_bloecke(self) -> int:
        """Anzahl der Begleitpersonen-Bloecke (ohne Hauptgast)."""
        return self.page.locator("input[id^='guest'][id$='Surname']:visible").count()

    def _gast_entfernen(self) -> None:
        """Entfernt den letzten Begleitpersonen-Block.

        Bewusst ueber das Namensfeld des Blocks angesteuert - ein pauschales
        'letzter Loeschen-Link' koennte den Hauptgast treffen.
        """
        p = self.page
        n = self._gast_bloecke()
        if n == 0:
            return
        feld = p.locator(f"#guest{n - 1}Surname")
        block = feld.locator("xpath=ancestor::div[.//a[contains(., 'Löschen')]][1]")
        if block.count() == 0:
            raise DesklineFehler(f"Block von guest{n - 1} nicht gefunden")
        block.locator("a:has-text('Löschen')").first.click()
        p.wait_for_timeout(1200)
        if self._gast_bloecke() != n - 1:
            raise DesklineFehler("Begleitpersonen-Block liess sich nicht entfernen")
        if p.locator("#mainGuestSurname").count() == 0:
            raise DesklineFehler("Hauptgast-Block wurde versehentlich entfernt")

    def speichern_und_bleiben(self) -> str | None:
        """Speichert die Meldung und liest den Abgabenbetrag zurueck.

        Das ist eine echte Meldung an die Meldebehoerde. Der Betrag wird erst
        beim Speichern berechnet und dient uns danach als Gegenprobe.
        """
        p = self.page
        p.click("button:visible:has-text('Änderungen speichern und bleiben')")
        p.wait_for_timeout(6000)
        self._plz_dialog_schliessen(300)
        with contextlib.suppress(Exception):
            zeile = p.locator("text=Abgabenbetrag").first.locator("xpath=ancestor::div[1]")
            return " ".join(zeile.inner_text().split())
        return None

    # -------------------------------------------------------------- Ausfuellen
    def fuelle(self, b: Buchung, *, dry_run: bool = True) -> Path:
        if not b.ok:
            raise DesklineFehler(f"Buchung unvollstaendig: {b.problems}")
        land = deskline_land(b.land)
        if land is None:
            raise DesklineFehler(f"Land {b.land!r} nicht zuordenbar")
        land_bez = land[0]
        p = self.page

        # --- Reisedaten
        self._datum("mainGuestArrival", b.anreise)
        self._datum("mainGuestPlannedDeparture", b.abreise)
        self._datum("mainGuestDeparture", b.abreise)

        # --- Hauptgast
        p.fill("#mainGuestSurname", b.nachname or TEXT_UNBEKANNT)
        p.fill("#mainGuestFirstName", b.vorname or TEXT_UNBEKANNT)
        # Land vor der Adresse: sonst sucht Deskline die PLZ weltweit ab.
        self._dropdown("mainGuestCountryPicker", land_bez)
        self._dropdown("mainGuestNationalityPicker", land_bez)
        self._adresse("mainGuest", b.stadt)

        # --- Begleitpersonen: so viele Bloecke wie Personen minus Hauptgast
        gewuenscht = max(0, b.personen - 1)
        while self._gast_bloecke() < gewuenscht:
            p.click("button:visible:has-text('Gast hinzufügen')")
            p.wait_for_timeout(1500)
        while self._gast_bloecke() > gewuenscht:
            self._gast_entfernen()

        for i in range(gewuenscht):
            p.fill(f"#guest{i}Surname", b.nachname or TEXT_UNBEKANNT)
            p.fill(f"#guest{i}FirstName", BEGLEITUNG_VORNAME)
            self._dropdown(f"guest{i}CountryPicker", land_bez)
            self._dropdown(f"guest{i}NationalityPicker", land_bez)
            self._adresse(f"guest{i}", b.stadt)

        self._gk_zustimmungen_setzen()
        self._telefonvorwahlen_entfernen()
        p.wait_for_timeout(1200)

        self.letzte_werte = self.gelesene_werte(gewuenscht)
        leer = [k for k, v in self.letzte_werte.items() if not v.strip()]
        if leer:
            raise DesklineFehler(f"Felder blieben leer: {leer}")

        bild = self.shots / f"meldeschein_{b.code}.png"
        p.screenshot(path=str(bild), full_page=True)

        if dry_run:
            self._verwerfen_ohne_speichern()
        return bild

    def _verwerfen_ohne_speichern(self) -> None:
        """Schliesst das Formular, ohne zu speichern.

        Zweimal hat dieser Schritt eine echte Meldung erzeugt. Erst wurde ein
        Rueckfrage-Dialog blind mit 'Ja' weggeklickt. Dann, im September 2026,
        traf has-text('Schließen') als ersten Treffer den Knopf 'Änderungen
        speichern und schließen' - Teilstring-Suche, erster Treffer gewinnt.
        Deshalb jetzt exakter Text. Eine Rueckfrage wird nur mit einer
        ausdruecklichen Ablehnung beantwortet; ist keine zu finden, brechen
        wir ab, statt zu raten.
        """
        p = self.page
        p.click("button:visible:text-is('Schließen')")
        p.wait_for_timeout(2000)

        # Deskline laesst den geschlossenen Dialog im DOM stehen, nur
        # unsichtbar. Wer auf count() prueft, haelt das Formular fuer offen
        # und sucht nach einer Rueckfrage, die es nie gab.
        formular_weg = not p.locator("#mainGuestSurname").first.is_visible()
        if formular_weg:
            return

        ablehnen = ["Nicht speichern", "Verwerfen", "Änderungen verwerfen", "Nein"]
        for beschriftung in ablehnen:
            knopf = p.locator(f"button:visible:has-text('{beschriftung}')")
            if knopf.count():
                knopf.first.click()
                p.wait_for_timeout(1500)
                return

        offen = " ".join(p.inner_text("body").split())[:400]
        p.screenshot(path=str(self.shots / "unklarer_dialog.png"), full_page=True)
        raise DesklineFehler(
            "Formular liess sich nicht ohne Speichern schliessen und es war "
            "keine eindeutige Ablehnen-Schaltflaeche zu finden. Es wurde "
            f"nichts angeklickt. Screenshot: unklarer_dialog.png -- {offen}")

    def finde_blatt_nr(self, nachname: str, anreise: str, abreise: str) -> str | None:
        """Sucht die Meldeschein-Nummer zu Name und Zeitraum.

        Nach dem Speichern zeigt Deskline die Nummer nicht an; sie steht aber
        in der Liste. Ueber Nachname plus beide Daten ist sie eindeutig.
        """
        import re
        from datetime import date as _d
        p = self.page
        p.goto(self.u.gaestemeldungen_url, wait_until="domcontentloaded", timeout=60_000)
        p.wait_for_timeout(5000)
        with contextlib.suppress(Exception):
            p.locator("a:visible:has-text('Alle')").first.click()
            p.wait_for_timeout(4000)
        an = _d.fromisoformat(anreise).strftime("%d.%m.%Y")
        ab = _d.fromisoformat(abreise).strftime("%d.%m.%Y")
        muster = re.compile(r"^(\d{6,})(?:/\d+)?\s")
        for i in range(p.locator("tr").count()):
            text = " ".join(p.locator("tr").nth(i).inner_text().split())
            if an in text and ab in text and nachname.lower() in text.lower():
                m = muster.match(text)
                if m:
                    return m.group(1)
        return None

    # ------------------------------------------------------------ Gaestekarten
    @property
    def gaestekarten_url(self) -> str:
        return ("https://webclient4.deskline.net/GRI/de/visitorregistrationforms"
                f"/guestcards/{self.u.property_guid}")

    def karten_liste(self) -> list[dict]:
        """Liest die Registerkarte 'Alle Karten' aus.

        Liefert je Karte Nummer, Gastbezeichnung, Gueltigkeit und Blatt-Nr.
        Ueber die Blatt-Nr. haengen Karten und Meldeschein zusammen.
        """
        import re
        p = self.page
        p.goto(self.gaestekarten_url, wait_until="domcontentloaded", timeout=60_000)
        p.wait_for_timeout(5000)
        p.locator("a:visible:has-text('Alle Karten')").first.click()
        p.wait_for_timeout(4000)

        muster = re.compile(
            r"^(\d{6,})\s+(.*?)\s+\w{2},\s*(\d{2}\.\d{2}\.\d{4})\s+"
            r"\w{2},\s*(\d{2}\.\d{2}\.\d{4})\s+(\d{6,})\b")
        treffer = []
        zeilen = p.locator("tr")
        for i in range(zeilen.count()):
            text = " ".join(zeilen.nth(i).inner_text().split())
            m = muster.match(text)
            if m:
                treffer.append({
                    "kartennummer": m.group(1), "gast": m.group(2).strip(),
                    "von": m.group(3), "bis": m.group(4), "blatt_nr": m.group(5)})
        return treffer

    def karten_versenden(self, blatt_nr: str, email: str, *,
                         dry_run: bool = True) -> dict:
        """Waehlt alle Karten eines Meldescheins und schickt sie per Mail.

        Immer *alle* Karten eines Blatts - genau hier ist frueher von Hand
        eine Karte vergessen worden. Vor dem Absenden wird geprueft, dass im
        Versanddialog nichts Fremdes steht.
        """
        p = self.page
        p.goto(self.gaestekarten_url, wait_until="domcontentloaded", timeout=60_000)
        p.wait_for_timeout(5000)
        p.locator("a:visible:has-text('Alle Karten')").first.click()
        p.wait_for_timeout(4000)

        zeilen = p.locator(f"tr:has-text('{blatt_nr}')")
        anzahl = zeilen.count()
        if anzahl == 0:
            raise DesklineFehler(f"Keine Karten zu Blatt {blatt_nr} gefunden")
        erwartete_nummern = []
        for i in range(anzahl):
            zeile = zeilen.nth(i)
            text = " ".join(zeile.inner_text().split())
            erwartete_nummern.append(text.split()[0])
            kaestchen = zeile.locator("input[type='checkbox']")
            if kaestchen.count() == 0:
                raise DesklineFehler(f"Zeile ohne Auswahlkaestchen: {text[:60]}")
            kaestchen.first.check()
        p.wait_for_timeout(800)

        p.locator("button.dropdown-toggle:visible").last.click()
        p.wait_for_timeout(1000)
        p.locator("ul.dropdown-menu:visible li:has-text('Mobile Karte(n) senden')").first.click()
        p.wait_for_timeout(3000)

        dialog = p.locator(".modal:visible:has-text('Mobile Karte(n) senden')").first
        inhalt = " ".join(dialog.inner_text().split())
        for nummer in erwartete_nummern:
            if nummer not in inhalt:
                raise DesklineFehler(
                    f"Karte {nummer} fehlt im Versanddialog: {inhalt[:200]}")
        if inhalt.count(blatt_nr) != anzahl:
            raise DesklineFehler(
                f"Dialog enthaelt nicht genau {anzahl} Karten von Blatt "
                f"{blatt_nr}: {inhalt[:200]}")

        feld = dialog.locator("input[type='text'], input[type='email']").first
        feld.fill(email)
        p.wait_for_timeout(400)
        if feld.input_value().strip() != email:
            raise DesklineFehler(f"Mailadresse nicht uebernommen: {feld.input_value()!r}")

        ergebnis = {"blatt": blatt_nr, "karten": erwartete_nummern,
                    "email": email, "versendet": False}
        p.screenshot(path=str(self.shots / f"kartenversand_{blatt_nr}.png"),
                     full_page=True)
        if dry_run:
            dialog.locator("button:has-text('Schließen')").first.click()
            p.wait_for_timeout(1500)
            return ergebnis

        dialog.locator("button:has-text('Mobile Gästekarte(n) senden')").first.click()
        p.wait_for_timeout(6000)
        ergebnis["versendet"] = True
        return ergebnis

    def abgabenbetrag(self) -> str | None:
        el = self.page.locator("text=Abgabenbetrag").first
        with contextlib.suppress(Exception):
            return el.locator("xpath=ancestor::div[1]").inner_text().strip()
        return None
