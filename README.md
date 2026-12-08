# Nord-Potsdam Verkehrsmanagement

Lokaler Strategiearbeitsplatz für Hausübung 2. Die Karte zeigt den OpenStreetMap-Ausschnitt Nord-Potsdam und lokale VBB-Linien. Kfz-Nachfrage, Sensorwerte und Ereigniswirkungen sind Modellgrößen. Der Radverkehr verwendet historische Potsdamer Zählungen der Fahrzeugklasse RAD als Anker für die Tagesganglinie. Die Anwendung läuft auf Python 3.12+ und verwendet NetworkX für das gerichtete Straßennetz. Änderungen an Ereignissen, Sensorstandorten, Maßnahmen und Strategien speichert sie lokal in `trafficdesk/data/workspace.json`.

## Start

### Windows

PowerShell im Projektordner öffnen und ausführen:

```powershell
.\run.ps1
```

### Linux

Im Projektordner ausführen:

```sh
sh ./run.sh
```

Die Startdatei erstellt bei Bedarf eine lokale Python-Umgebung und installiert NetworkX und NumPy aus `requirements.txt`. Danach im Browser `http://127.0.0.1:8765` öffnen. Beenden mit `Strg+C` im Terminal. Der Server lauscht standardmäßig nur auf diesem Computer.

## Funktionen

Ein neuer Arbeitsbereich startet leer; nur die integrierte Simulationsuhr ist als Sensor vorhanden. Ein bereits geladener Arbeitsstand bleibt lokal gespeichert. Über **Projekt speichern** wird eine JSON-Datei mit Ereignissen, Sensoren samt Standorten, Maßnahmen, Strategien, globalem Ereignisschalter und aufgezeichneten Vergleichsläufen heruntergeladen. **Datei laden** ersetzt den aktuellen Arbeitsbereich durch eine solche Datei. Die separat bereitgestellte Datei `trafficdesk/data/beispielprojekt_nord_potsdam.json` enthält fünf wiederverwendbare Ereignistypen mit vier lokalen Ereignisorten, 19 frei editierbare Maßnahmen mit neun lokalen Einsatzorten, fünf Strategien und vier passende Sensoren. Der vorherige Arbeitsstand wurde unter `trafficdesk/data/project_backup_2026-12-08.json` gesichert.

- 24-Stunden-Zeitleiste mit Abspiel-, Pause-, Tempo- und Sprungsteuerung; 5 Simulationsminuten pro Schritt.
- Gemeinsames Lagebild für alle zeitlich aktiven Ereignisse und sensorgesteuerten Strategien; Kartenfokus auf Geschwindigkeit, Auslastung oder Rückstau.
- Wiederverwendbare Ereignistypen mit Kategorie, Zeit, Wirkungsgebiet und einstellbaren Auswirkungen auf Fahrstreifen, Kfz, ÖPNV, Radverkehr und Sensorwerte. Lokale Typen lassen sich mehrfach auf der Karte platzieren; Typ und einzelne Platzierungen besitzen eigene Schalter, Zeit und Dauer. Der Schalter neben „Ereignisse“ aktiviert oder deaktiviert alle Ereignisse gemeinsam.
- Zu Beginn steht nur die Simulationsuhr als Sensor bereit. Weitere Sensoren werden auf der Karte platziert; Strategien reagieren ausschließlich auf deren Auslöseregeln. Unter Detektionsmeldungen erscheinen nur Messwerte, die einen Auslösegrenzwert erfüllen.
- Ein Standardlauf mit gleichzeitig aktiven Ereignissen und einzeln zuschaltbaren Strategien. Strategien reagieren auf Sensorwerte und ihre Grenzwerte.
- Frei editierbarer Maßnahmenkatalog mit Kategorien, Wirkungswerten und gebietsweiten oder mehrfachen lokalen Einsatzorten. Die Beispieldatei enthält die Maßnahmen aus den Szenarien der Präsentation VM-Ü2. Strategien kombinieren diese mit sensorgesteuerten Auslöse- und Deaktivierungsbedingungen.
- Ein- und ausklappbare Seitenleiste, Vollbildkarte und ÖPNV-Layer nach Verkehrsträger.
- KPI-Vergleich für Verkehrsstärke, Auslastung, Geschwindigkeit, Reisezeit, Rückstau und synthetische ÖPNV-Verspätung.

## Modell

Ein diskretes, vereinfachtes Link-/Knotenmodell bildet Nachfrage, Kapazitätsminderung und gerichtete Rückstauausbreitung ab. Die Berechnung nutzt Vektoroperationen; Gegenrichtungen teilen sich in der Karte eine Geometrie, bleiben im Verkehrsmodell aber getrennt. Das ist keine validierte Verkehrsprognose und keine Mikrosimulation. Kfz-Kapazitäten und -Tagesnachfrage sind typisiert bzw. synthetisch angesetzt. Die Radverkehrsreihe nutzt 37 historische Zählstellen im Nordraum mit auswertbaren RAD-Zeilen; sie ist eine illustrative Kalibrierung, keine aktuelle Gesamtverkehrszählung.

Der fachliche Ablauf ist an die MARZ-Funktionsbereiche angelehnt: Ereignismanagement (FB 6), Situationserkennung/-bewertung (FB 7), Situationsabgleich (FB 8), Verkehrsbeeinflussungsmaßnahmen (FB 9) und Maßnahmenabgleich (FB 10). Schwellen und Gütewerte im Prototyp sind Simulationsparameter; offene Vorlesungsgrenzen sind im Dokument zur Bestandsaufnahme genannt.

Bedienungsablauf, Fachkonzept, Ereignis-/Sensor-/Maßnahmenmatrizen, Architektur und Validierung für die Übernahme nach Miro stehen in [docs/Umsetzung_Hausuebung_2.md](docs/Umsetzung_Hausuebung_2.md).

## Veröffentlichung

Der vollständige Arbeitsplatz benötigt den Python-Server. Die [Online-Testversion](https://nord-potsdam-verkehrsmanagement.onrender.com/) läuft als kostenloser Render-Webdienst in Frankfurt aus dem GitHub-Zweig `trafficdesk`. `render.yaml` beschreibt diesen Dienst mit Python 3.12 und dem von Render vorgegebenen Port. Der kostenlose Dienst kann bei Inaktivität einschlafen; der erste Aufruf danach dauert entsprechend länger. Beim Online-Betrieb hat jeder Browser eine eigene Sitzung. Änderungen werden dort zusätzlich automatisch im Browser gesichert; **Projekt speichern** erzeugt weiterhin die übertragbare Sicherungsdatei. Nach einem Serverneustart wird der Browserstand beim erneuten Laden der Seite wiederhergestellt. Eine Synchronisierung zwischen Geräten ist nicht vorgesehen; dafür dient die Projektdatei.

Die bisherige statische Seite im GitHub-Hauptzweig bleibt vorerst bestehen. Die aktuelle Anwendung ist über die Online-Testversion erreichbar.

## Daten und Lizenzen

Der lokale Straßenauszug stammt aus OpenStreetMap (© OpenStreetMap contributors, ODbL 1.0). Die Grundkarte verwendet Standard-OSM-Kacheln mit Attribution; bei fehlender Internetverbindung ist der lokale OSM-Straßenlayer weiterhin nutzbar. Leaflet ist als lokales Frontend-Paket beigelegt. Quellen, Abrufzeit und Abgrenzung stehen in [trafficdesk/data/README.md](trafficdesk/data/README.md).

## Validierung

Testausführung:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Auf Linux:

```sh
.venv/bin/python -m unittest discover -s tests -v
```
