# PanoramaCard-Automatisierung

Meldet Airbnb-Buchungen für das *Panorama-Loft am See* automatisch beim
Gästemeldewesen von **feratel Deskline** (Thun-Thunersee Tourismus), lässt die
**PanoramaCard Thunersee** ausstellen und legt die fertige Gastnachricht ins
Postfach des Gastgebers.

Aus rund sechs Minuten Handarbeit pro Buchung werden etwa zwanzig Sekunden:
Nachricht kopieren, in Airbnb einfügen, senden.

## Warum es so gebaut ist

Airbnb vergibt keine API an Einzelgastgeber, und Thun-Thunersee Tourismus hat
die Deskline-Schnittstelle nicht freigeschaltet. Beide Enden der Kette sind
deshalb nur über die Oberfläche erreichbar. Die Airbnb-Seite wird bewusst
**nicht** automatisiert — es genügt, die Bestätigungsmails zu lesen, was weder
gegen Nutzungsbedingungen verstösst noch den Account gefährdet. Nur Deskline
wird per Browser bedient.

## Ablauf

```
Airbnb-Bestätigungsmail
   │  weitergeleitet an airbnb@baselcitykubb.ch
   ▼
tools/lauf.py            täglich 08:00 über den Aufgabenplaner
   │  3 Tage vor Anreise
   ├─ Sperren prüfen     Überschneidung · Storno · Änderung · Land
   ├─ Meldeschein anlegen in Deskline
   ├─ Abgabenbetrag prüfen  Personen × Nächte × 3.50
   ├─ Gästekarten versenden an das eigene Postfach
   └─ Mail an dich         fertige Nachricht zum Kopieren
```

Ohne Störung genau **eine** Mail pro Buchung. Kein „alles in Ordnung"-Rauschen.

## Einrichtung

```powershell
python -m venv .venv
.venv\Scripts\pip install playwright flask
.venv\Scripts\playwright install chromium
```

`.env` anlegen (nicht im Repo):

```
DESKLINE_LOGIN_ROUTE=https://webclient4.deskline.net/GRI/de/login
DESKLINE_USER=…
DESKLINE_PASS=…
DESKLINE_PROPERTY_GUID=…

MAIL_IMAP_HOST=mail.cyon.ch
MAIL_IMAP_PORT=993
MAIL_SMTP_HOST=mail.cyon.ch
MAIL_SMTP_PORT=465
MAIL_ADDRESS=airbnb@baselcitykubb.ch
MAIL_PASSWORD=…
BENACHRICHTIGUNG_AN=…@gmail.com

TUERCODE=…
```

`TUERCODE` ist der Code des Smartlocks. Er steht nur hier und wandert von da
in die Gastnachricht. Fehlt er, geht die Nachricht ohne den Hinweis zum Zutritt
raus und der Lauf meldet das als Problem.

In Gmail eine Weiterleitung von `automated@airbnb.com` an die Bot-Adresse
einrichten — die **automatische** Regel aus den Einstellungen, nicht den
Weiterleiten-Knopf: Der baut die Nachricht neu auf und zerstört die Struktur.

Zeitplan einrichten:

```powershell
$root = "C:\Users\shufs\dev\panoramacard"
Register-ScheduledTask -TaskName "PanoramaCard" `
  -Action (New-ScheduledTaskAction -Execute "$root\lauf.cmd" -WorkingDirectory $root) `
  -Trigger (New-ScheduledTaskTrigger -Daily -At 08:00) `
  -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew)
```

## Werkzeuge

| Befehl | Zweck |
|---|---|
| `python tools/lauf.py [--trocken] [--tage N]` | Der tägliche Ablauf |
| `python tools/sync.py [--alles]` | Nur Postfach einlesen |
| `python tools/melde.py CODE` | Einzelne Buchung melden |
| `python tools/karten_senden.py BLATT [--echt]` | Karten eines Meldescheins verschicken |
| `python tools/benachrichtige.py [--vorschau] [CODE]` | Gastnachricht mailen |
| `python tools/storniere.py CODE [--rueckgaengig]` | Storno von Hand nachtragen |
| `python tools/ausblenden.py CODE…` | Im Dashboard ausblenden (Deskline bleibt unberührt) |
| `python tools/abgleich.py` | Deskline-Karten den Buchungen zuordnen |
| `python web/app.py` | Dashboard auf http://127.0.0.1:5000 |

`--trocken` füllt Formulare vollständig aus, **speichert aber nicht**. Beim
Kartenversand öffnet es den Dialog und schliesst ihn wieder.

## Dashboard

Zeigt, was ansteht: kommende Anreisen zuerst, Status je Buchung, Meldeschein-Nr.,
Anzahl vorhandener Kartenlinks. Ein Knopf legt die fertige Nachricht in die
Zwischenablage, ein zweiter öffnet den Airbnb-Verlauf.

Abgereiste, stornierte und ausgeblendete Buchungen wandern in eine eingeklappte
Liste am Fuss. Eine Ausnahme bleibt sichtbar: eine stornierte Buchung, an der
noch ein Meldeschein hängt — der muss in Deskline gelöscht werden.

Das Dashboard ist **nur lesend**. Es löst nichts aus.

## Sicherungen

- **Vor jedem Schreiben** wird geprüft; im Zweifel wird nicht gemeldet, sondern gemailt
- **Überschneidungssperre** — es gibt eine Wohnung, zwei aktive Buchungen im selben Zeitraum bedeuten eine fehlende Stornomail
- **Betragskontrolle** gegen `Personen × Nächte × 3.50` nach dem Speichern
- **Rücklesekontrolle** aller Formularfelder vor dem Speichern
- **Keine rückwirkenden Meldungen** — bereits angereiste Gäste lösen eine Mail aus, keine stille Nachmeldung
- **Kein blindes Wegklicken** von Dialogen; Unbekanntes führt zum Abbruch mit Screenshot

## Aufbau

```
panoramacard/
  parser.py      Airbnb-Mail  → Buchung
  kartenmail.py  feratel-Mail → Kartenlinks
  laender.py     Airbnb-Länder → Deskline-Auswahlfeld (249 Einträge)
  deskline.py    Browsersteuerung des WebClients
  db.py          SQLite: Buchung ↔ Meldeschein ↔ Karten
  pruefungen.py  Überschneidungen
  nachricht.py   Text für den Gast
  versand.py     SMTP
  ablauf.py      der tägliche Ablauf
  postfach.py    IMAP, inkrementell
web/app.py       Dashboard
tools/           Kommandozeilen-Werkzeuge
```

Die Eigenheiten von Deskline und Airbnb, die beim Bauen Zeit gekostet haben,
stehen in [ENTDECKUNGEN.md](ENTDECKUNGEN.md).
