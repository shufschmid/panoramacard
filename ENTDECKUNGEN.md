# Entdeckungen

Verhalten von feratel Deskline und Airbnb, das sich nirgends dokumentiert
findet und beim Bauen jeweils Zeit gekostet hat. Wer hier weiterarbeitet,
spart sich damit die Sucherei.

---

## feratel Deskline

### `/GRI/de` ist keine gültige Route

Der Einstieg muss über **`/GRI/de/login`** erfolgen.

`/GRI/de` funktioniert nur *unangemeldet* — dann leitet es zum Login weiter.
Als OIDC-Rücksprungziel setzt es sich aber auf sich selbst, und diese Route
existiert in der Anwendung nicht. Ergebnis: erfolgreiche Anmeldung, danach
ein IIS-404. Sieht wie eine Störung aus, ist aber nur der falsche Einstieg.

Über `/GRI/de/login` landet man auf
`/GRI/de/visitorregistrationforms/overview`.

### Nach dem Login kommt die 2FA-Aufforderung

Seit Ende Dezember 2026 hält die Anmeldung auf
`identity.deskline.net/Account/MfaSecurityEnhancement` an: «Die
Zwei‑Faktor‑Authentifizierung ist für Ihr Konto erforderlich.» Zwei Knöpfe,
«Zwei‑Faktor‑Authentifizierung einrichten» und «Vorerst überspringen».

`login()` klickt das Überspringen, der Lauf mailt jedes Mal eine Erinnerung.
Verschwindet der Knopf, bricht die Anmeldung mit einer klaren Meldung ab —
einrichten kann die 2FA nur der Gastgeber.

Die Seite trägt den Rückweg als `returnUrl` in der Adresse, ebenso die
OIDC-Weiterleitungen davor und danach. `login()` misst das Ziel deshalb nur am
Pfad, nicht an der ganzen URL.

### Der PLZ-Dialog löscht Felder

Beim Verlassen des PLZ-Felds öffnet Deskline den Dialog
`#zipCodeCityCountryModal` mit passenden Land/PLZ/Ort-Kombinationen aus einer
weltweiten Datenbank. Zwei Dinge daran:

1. Solange er offen ist, **blockiert er jeden weiteren Klick** — Playwright
   meldet dann „element intercepts pointer events".
2. Ihn zu schliessen **leert PLZ und Ort wieder**.

Der Dialog erscheint **verzögert**; eine sofortige Prüfung sieht ihn nicht.
Nach dem Schliessen werden die Felder erneut gesetzt und zurückgelesen.

### Deskline schlägt zur PLZ einen Ort nach — und überschreibt damit den echten

Unabhängig vom Dialog fragt Deskline zu jeder eingegebenen PLZ eine
weltweite Datenbank ab und schreibt das Ergebnis **verzögert**, rund zwei
Sekunden nach dem Verlassen des Felds, in PLZ *und* Ort:

| Fall | Wirkung |
|---|---|
| kein Treffer | der Ort wird **geleert**, die PLZ bleibt |
| Treffer | **beide** Felder werden durch den Treffer ersetzt |

Unser Platzhalter `1111` bleibt in den meisten Ländern ohne Treffer. Für
Russland aber wird daraus die Moskauer PLZ `111141` und als Ort `Moscow` —
aus einem Gast aus Murmansk wird stillschweigend einer aus Moskau.

Zwei Dinge folgen daraus:

1. **Reihenfolge.** PLZ und Ort zusammen zu setzen und bei Misserfolg zu
   wiederholen, ist ein Rennen gegen diese Abfrage, und das verliert man.
   Stattdessen: erst die PLZ setzen, das Nachschlagen auslaufen lassen,
   **danach** den Ort. Dann gibt es nichts mehr, was ihn überschreibt.
2. **Zurücklesen erst, wenn Ruhe ist.** Wer sofort nach dem Eintragen
   prüft, sieht die eigenen Werte und hält sie für übernommen. Die
   Ersetzung kommt erst danach. `_felder_beruhigt` wartet deshalb, bis sich
   beide Felder eine Weile nicht mehr ändern.

Löst sich ein Platzhalter auf, kommt der nächste an die Reihe
(`PLZ_PLATZHALTER`). Ganz weglassen geht nicht: **ohne PLZ verweigert
Deskline das Speichern** — und zwar stumm, ohne ein Feld als ungültig zu
markieren und ohne Fehlermeldung. Erkennbar nur daran, dass der
Abgabenbetrag auf `-.--` stehen bleibt.

### Das Land muss vor der Adresse gesetzt werden

Sonst durchsucht Deskline die PLZ weltweit und liefert entsprechend viele
Vorschläge.

### Die Landwahl trägt eine Telefonvorwahl ein

Beim Setzen des Landes schreibt Deskline die internationale Vorwahl ins
Telefonfeld unter „Mehr Details":

```
Frankreich      → '+33 '
Großbritannien  → '+44 '
XX Unbekannt    → ' '        (nur ein Leerzeichen)
```

Ohne nachfolgende Nummer weist die Validierung das Speichern mit **„Ungültige
Telefonnummer"** zurück — bei einem Feld, das leer aussieht und nicht einmal
sichtbar ist. Die Speicherung scheitert dann *stumm*: kein Fehler im Code, nur
kein neuer Meldeschein.

Lösung: vor dem Speichern alles entfernen, was nur nach Vorwahl aussieht
(`^\+?\d{0,4}\s*$`). Echte Nummern bleiben stehen.

### `XX Unbekannt` gibt es

Wert `248` im Länder-Auswahlfeld. Ohne diesen Eintrag müsste die
Automatisierung bei rund 38 % der Buchungen anhalten, weil Airbnb keine
Herkunft liefert.

### Die Auswahlfelder sind echte `<select>`, aber verborgen

bootstrap-select rendert ein eigenes Widget. Das `<select>` mit der sauberen
ID (`mainGuestCountryPicker`, `guest0CountryPicker`, …) liegt **daneben**,
nicht darin — der nächste gemeinsame Vorfahre verbindet beide. Bedient wird
die sichtbare Liste, damit Angular die Änderung mitbekommt.

### Der Abgabenbetrag entsteht erst beim Speichern

Vorher steht dort `-.--`. Die Kontrolle `Personen × Nächte × 3.50` kann also
erst danach laufen.

### Feldnamen sind stabil und sprechend

```
mainGuestArrival · mainGuestPlannedDeparture · mainGuestDeparture
mainGuestSurname · mainGuestFirstName
mainGuestZipCode · mainGuestCity · mainGuestStreet · mainGuestBirthday
guest0Surname · guest0FirstName · …          (durchnummeriert)
```

### Namensdarstellung ist uneinheitlich

| Ort | Format |
|---|---|
| Formular | Nachname \| Vorname |
| Gästemeldungen-Liste | `Nachname, Vorname` |
| Gästekarten-Liste | `Vorname, Nachname` |
| feratel-Kartenmail | `Nachname Vorname` |

Kostet beim Lesen von Screenshots viel Zeit, wenn man es nicht weiss.

### Voranmeldung ≠ Meldung

Auf der Gästemeldungen-Seite steht ausdrücklich: Pre-CheckIns und
Voranmeldungen sind **keine** Meldung an die Gemeinde. Nur Meldescheine mit
Nummer werden übermittelt. Deshalb wird immer „Neuer Meldeschein →
Individualgast" verwendet.

### „Schließen" ist ein Teilstring von „Änderungen speichern und schließen"

Das Meldeschein-Formular hat vier Knöpfe: *Änderungen speichern und
schließen*, *… und bleiben*, *… und neu* — und *Schließen*. Playwrights
`has-text()` sucht Teilstrings, `click()` nimmt den ersten Treffer. Der
Selektor `button:visible:has-text('Schließen')` traf deshalb **immer den
Speichern-Knopf**.

Nach einem Speichern fiel das nicht auf: derselbe Datensatz wurde nochmals
gespeichert und geschlossen. Im Trockenlauf war es eine echte Meldung —
Meldeschein 9138515 ist so entstanden, bevor es aufflog.

Für Knöpfe, deren Beschriftung in einer anderen enthalten ist, gehört
`text-is()` hin — exakter Text nach Normalisierung der Leerzeichen.

### Störungen sind normal

Deskline war während der Entwicklung mehrfach kurz nicht erreichbar. Der
Ablauf meldet das erst nach drei Fehlversuchen in Folge; drei Tage Vorlauf
fangen solche Ausfälle ab.

---

## Airbnb

### Gast-Alias-Adressen gibt es nicht mehr

Seit Oktober 2023 liefert Airbnb keine `…@guest.airbnb.com`-Adressen mehr.
Karten können also nicht direkt an den Gast geschickt werden; der Umweg über
eine Airbnb-Nachricht bleibt.

### `X-Template` ist der zuverlässigste Filter

```
BOOKING_CONFIRMATION_TO_HOST
ALTERATION_ACCEPTED
CANCELLATIONS_RESERVATION_CANCELED_BY_GUEST_TO_HOST   (Präfix genügt)
```

Sprachunabhängig und stabiler als jeder Betreff. Als Rückfallebene dient das
Muster `hosting/reservations/details/<CODE>` im Nachrichtentext — das
überlebt jede Weiterleitung.

### Änderungsmails enthalten keine Details

`ALTERATION_ACCEPTED` sagt nur „hat zugestimmt, die Buchung zu ändern". Keine
neuen Daten, keine neue Personenzahl. Betroffene Buchungen werden deshalb
markiert und **nicht** automatisch gemeldet.

### Die Bestätigungsmail ist eine Momentaufnahme

Was sich nach der Buchung ändert, steht nirgends. Beobachtet bei einer
Buchung, deren Mail „1 Erwachsene:r" sagte, während die Oberfläche später
zwei Gäste zeigte.

### Reisedaten ohne Jahresangabe

`Mi., 12. Aug.` — das Jahr fehlt. Es wird aus dem Maildatum hergeleitet und
über den **Wochentag** gegengeprüft; zusätzlich muss die Nächtezahl aus der
Preiszeile (`x 2 Nächte`) zum errechneten Zeitraum passen. Bei 45 echten
Mails gab es keinen einzigen Widerspruch.

### Die Herkunft fehlt oft

Bei 17 von 45 Buchungen (38 %) enthält die Mail keine Herkunftszeile — und
die Host-Oberfläche zeigt dann ebenfalls nichts. Das Profilfeld ist
freiwillig.

Wenn eine Herkunft da ist, steht sie in der Zeile direkt vor
`Sende <Vorname> eine Nachricht`, entweder als `Stadt, Land` oder nur als
Land. **US-Adressen nennen den Bundesstaat statt des Landes**
(`Chicago, Illinois`) — dafür gibt es eine Zuordnungstabelle.

Seit Oktober 2026 kann zwischen Herkunft und `Sende …` eine Zeile
`Seit 2024 auf Airbnb` stehen, erstmals bei einem Gast ohne Bewertungen.
Sie ist keine Herkunft und wird übersprungen. Ohne das galt sie als Land,
liess sich keinem Deskline-Eintrag zuordnen, und die Buchung blieb liegen —
die Sicherung hat also gegriffen, nur eben am Anreisetag.

### Vor- und Nachname trennen

`Sende <Vorname> eine Nachricht` verrät Airbnbs eigene Lesart. Damit lassen
sich auch `士多啤梨 孙`, `Анна Широчкина`, `Majda S M.S Zarour` und
`Dharsa Vikasini V` sauber trennen — was ein Aufteilen am Leerzeichen nicht
leisten würde.

### Geschützte Leerzeichen überall

Airbnb setzt ` ` in Beträgen und Zahlen (`x 2 Nächte`). Reguläre
Ausdrücke mit gewöhnlichem Leerzeichen greifen dort ins Leere.

---

## Betrieb

### Eine Wohnung, keine Überschneidungen

Airbnb vergibt denselben Zeitraum nie zweimal. Überschneiden sich zwei aktive
Buchungen, wurde eine davon storniert und die Mail dazu fehlt. Aus den
Buchungszeitpunkten folgt: die **früher gebuchte** ist die stornierte — die
spätere hätte sonst gar nicht zustande kommen können.

Diese Regel hat im Betrieb zwei stornierte Buchungen korrekt vorhergesagt,
bevor die passenden Mails vorlagen.

### Weitergeleitete Post landet gern im Spam

Beim Weiterleiten bricht die SPF-Prüfung, und Airbnb setzt `dmarc p=REJECT`.
Deshalb werden `INBOX` **und** `INBOX.spam` gelesen.

### `UID SEARCH 74:*` sucht nicht nach UIDs

Eine nackte Zahlenmenge ist in IMAP immer eine Menge von **Sequenznummern** —
auch innerhalb von `UID SEARCH`. Das vorangestellte `UID` bestimmt nur, was
zurückkommt, nicht wonach gesucht wird. Für eine Suche nach UIDs braucht es
das Schlüsselwort ein zweites Mal, als Kriterium:

```python
M.uid("SEARCH", None, "UID", f"{ab}:*")     # richtig
M.uid("SEARCH", None, f"{ab}:*")            # sucht Sequenznummern
```

Solange nie eine Mail gelöscht wird, sind UID und Sequenznummer identisch und
der Fehler bleibt unsichtbar. Danach laufen sie auseinander — im Betrieb um
genau die Zahl der gelöschten Nachrichten. Sobald die zuletzt gemerkte UID die
Zahl der Nachrichten im Ordner übersteigt, liefert die Suche **stumm** nichts
mehr: keine Ausnahme, kein Fehlercode, nur ein leeres Ergebnis. Der Abruf
steht dann für immer, weil der Suchbeginn nur noch wächst.

Beobachtet am 28.08.2026: 70 Nachrichten, UIDs 6 bis 75 (fünf gelöschte im
Papierkorb), gemerkte UID 73. Ab `71:*` kam nichts mehr zurück, eine Woche
lang. Die Gästekarte für Meldeschein 9138511 lag ungelesen im Postfach.

Ein Ordner, der tagelang „nichts Neues" meldet, ist deshalb kein Ruhezeichen,
sondern verdächtig.
