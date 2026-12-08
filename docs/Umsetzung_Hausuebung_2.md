# Hausübung 2 – Umsetzung und Miro-Arbeitsgrundlage

## Bedienung

1. Im Projektordner `run.ps1` starten und `http://127.0.0.1:8765` öffnen.
2. Links ein Szenario wählen: Schnee/Eis, Stau, einzelne LSA-Störung oder regionaler Kommunikationsausfall. Der Ereigniseditor erlaubt Zeit, Dauer, Ursache, Aktivierung und Kartenort zu ändern.
3. Mit Zeitleiste und Abspielen den Beispieltag durchlaufen. Alle fünf Minuten berechnet das Modell Basis, Ereignis ohne Maßnahme und Strategievariante.
4. Die Karte nach Geschwindigkeit, Auslastung oder Rückstau einfärben. In „Ansicht“ zwischen Basis, Ereignis und Strategie wechseln. Sensorpunkte, Ereignismarker und Planungsshuttles lassen sich ein-/ausblenden.
5. Für automatische Strategieaktivierung „Auto“ verwenden; für manuelle Übersteuerung „Strategie aktivieren/deaktivieren“. Ereignis- und Strategietexte sowie Maßnahmen lassen sich lokal bearbeiten. Änderungen liegen in `trafficdesk/data/workspace.json`.
6. Detektionsmeldungen zeigen Verfahren, synthetische Sensorwerte, Ergebnisgüte und Verfahrensgüte. Eine Meldung kann als Ereignis in den Kalender übernommen werden.

## Architektur und Datenfluss

```mermaid
flowchart LR
  OSM[Lokaler OSM-Ausschnitt] --> G[Gerichteter Link-Graph]
  WS[Ereignisse / Strategien / Maßnahmen] --> S[Python-Simulator]
  T[Beispieltag, 5-Minuten-Schritt] --> S
  G --> S
  S --> D[Synthetische Detektion]
  S --> K[Basis / Ereignis / Strategie-KPIs]
  G --> M[Leaflet-Karte]
  K --> UI[Lokaler Web-Arbeitsplatz]
  D --> UI
  M --> UI
```

Der Python-Server lädt die OSM-Straßen als gerichtete Links und Knoten, berechnet Tagesnachfrage, Kapazitäts-/Geschwindigkeitswirkung und vereinfachte Rückstausausbreitung. Der Browser stellt nur Ergebnisse dar. NetworkX 3.7 übernimmt Graphaufbau und kürzeste Wege für drei ausdrücklich synthetische Planungsshuttles. Die Oberfläche nutzt lokal gespeichertes Leaflet 1.9.4; die Standard-OSM-Grundkartenkacheln benötigen Internet und sind mit Attribution versehen.

## Fachliche Anforderungs- und Ereignismatrix

| Fachliche Anforderung / MARZ | Hausübungsziel | Umsetzung | Daten und Sensorik | Nachweis in der Oberfläche |
|---|---|---|---|---|
| Ereignismanagement (FB 6), zeitliche und räumliche Gültigkeit | Frei konfigurierbare Ereignisse | Editor mit Planbarkeit, Start, Dauer, Wirkungsgebiet und numerischen Wirkungen; mehrere Ereignisse wirken gleichzeitig | OSM-Straßen und Brücken; einstellbare Nachfrage-, Kapazitäts-, Geschwindigkeits- und Sensorwerte | Ereigniseditor, Kartenmarkierung und gemeinsamer Schalter |
| Situationserkennung und -bewertung (FB 7) | Ereignisse über Messwerte erkennen | Sensorgrenzwerte mit UND/ODER-Verknüpfung aktivieren Strategien | Synthetische Radar/FCD-, Wetter-, LSA- und Netzwerkwerte | Detektionsmeldungen nur bei erfüllten Grenzwerten |
| Abgleich (FB 8), gleiche Situation/Ort und Qualität | Meldungen als Lage führen | Ereignisse wirken im festgelegten Raum; Messwerte werden Sensoren im Wirkungsgebiet zugeordnet | Ereignisort, Sensorort und simulierte Quellenqualität | Kartenmarker, Sensorwerte und aktive Strategien |
| Maßnahmen (FB 9), Ziele und Einsatzschwellen | Wirkungen vergleichen | Bearbeitbare Maßnahmen mit Kategorie, System und modellierter Wirkung; Strategiebündel | Simulationsparameter und Sensorgrenzwerte | Strategie-/Maßnahmeneditor und KPI-Vergleich |
| Maßnahmenabgleich (FB 10), räumliche Ausschlüsse | Konflikte berücksichtigen | Konflikthinweis anhand gemeinsamer Konfliktgruppe; mehrere Ereigniswirkungen addieren sich auf betroffenen Links | Straßenlinks und Ereignisorte | Konflikthinweis im Strategieeditor, betroffene Links auf Karte |
| Ergebnis- und Verfahrensqualität | Ergebnis nachvollziehbar darstellen | Grenzwert, Messwert, Sensor und Strategie werden gemeinsam angezeigt | Synthetische Qualitätsparameter | Detektionsmeldungen in der Seitenleiste |
| Planbar, teilweise planbar, unplanbar; periodische Belastung | Beispieltag mit Tagesgang | Planbarkeit als Dropdown; Tagesgang separat als Nachfrageprofil | Fünf-Minuten-Modellschritte | Zeitleiste und Ereigniskategorien |

**Fachliche Unschärfen:** „periodische Belastung“ wird als zeitabhängige Grundnachfrage behandelt, nicht als Ereignistyp. Schwellen- und Gütewerte sind hier Simulationsparameter. Die in den Folien mehrdeutigen FB-8-Regeln und Zustandsskalen werden nicht als verbindliche Lehrdefinition ausgegeben; die Bestandsaufnahme hält diese offenen Punkte fest.

## Detektions- und Sensorprinzip

| Beispielereignis | Frei eingestellte Wirkungen | Sensorregel der Beispieldatei | Strategie |
|---|---|---|---|
| Frost und Eisglätte | Nordraum, Geschwindigkeit −33 %, Kapazität −39 %, Temperatur −1,7 °C, Niederschlag 1,8 mm/h, glatte Fahrbahn | Temperatur ≤ 0 °C und Niederschlag > 0 mm/h | Winterlage Nord |
| Spontaner Stau | Straßenabschnitt, Nachfrage +90 %, Kapazität −30 %, Geschwindigkeit −35 % | Radar/FCD: Geschwindigkeit < 25 km/h und Auslastung ≥ 85 % | Stau am strategischen Korridor |
| Einzelner LSA-Ausfall | Radius 400 m, Kapazität −58 %, LSA-Status 0 | LSA-Heartbeat = 0 | Einzelner LSA-Ausfall |
| Regionaler Kommunikationsausfall | Radius 1800 m, Kapazität −56 %, LSA- und Kommunikationsstatus 0 | Heartbeat = 0 und Kommunikationsstatus = 0 | Regionaler Netzausfall |
| Brückensperre | OSM-Brücke, alle Fahrstreifen gesperrt, Geschwindigkeit −90 % | Radar/FCD-Werte im betroffenen Netz | Stau am strategischen Korridor, sofern die Schwellen erfüllt sind |

Die Stationen besitzen Sensor-ID, Typ, Ort, Erfassungsbereich, Messgrößen, 5-Minuten-Intervall, Qualitätsindikator und simulierten Status. Zu Beginn ist nur die Simulationsuhr vorhanden. Die vier weiteren Beispielstationen werden aus der separat gelieferten Projektdatei geladen. Sie stellen reproduzierbare Szenariobeobachtungen dar; es sind keine externen Live-Messwerte und keine Zeitreihen aus realen Sensoren.

## Maßnahmen- und Strategiematrix

| Zielkategorie | Maßnahme im Katalog | Technisches System | Zugeordnete Strategie(n) |
|---|---|---|---|
| Leistungsfähigkeit erhöhen | Winterdienst priorisieren; manuelle Verkehrsregelung | Winterdienst/Betrieb; Betriebspersonal/LSA | Winterlage Nord; Einzelner LSA-Ausfall; Resilienz |
| Verkehrsmittelwahl / Information beeinflussen | Warnung und ÖPNV-Information | Verkehrsinformation | Winterlage Nord |
| Routenwahl beeinflussen | Alternativroute empfehlen | Navigation/Wegweisung | Korridor, Resilienz |
| Zufluss reduzieren | Zufluss vor Knoten begrenzen | LSA/Zufahrtsmanagement | Korridor, LSA, Resilienz |
| ÖPNV-Bevorrechtigung | ÖPNV-Korridor priorisieren | ÖPNV-Betrieb/Fahrgastinformation | Winterlage, LSA, Resilienz |

Wirkungen werden nur in den Mechanismen abgebildet, die der Prototyp berechnet: Wetter, Kapazität/Geschwindigkeit, Nachfrageverlagerung und modellierte Angebotsbeeinträchtigung. Es gibt keine reale Fahrgastreaktion, Einsatzplanung oder LSA-Steuerung.

## Validierung und Testfälle

Ausgeführt mit `python -m unittest discover -s tests -v`:

- Stau bleibt vor drei Intervallen unerkannt und löst erst bei erfüllter Geschwindigkeits- und Auslastungsschwelle aus.
- Glätte- und LSA-Regel erzeugen eigene Meldungen und aktivieren automatische Strategien.
- Hybride Lage erscheint als Verdacht; ihre Strategie bleibt ohne manuelle Aktivierung aus.
- Im Staufall erhöht das Ereignis den Rückstau gegenüber der Basis; die Korridorstrategie senkt ihn im Modell gegenüber dem Ereignisfall.
- Lokale API geprüft: Health-Endpunkt, Bootstrap mit Straßennetz und vier Szenarien sowie JavaScript-Auslieferung liefern HTTP 200. Der Straßengraph enthält 42.056 gerichtete Links; die Karte rendert 11.135 ausgewählte Hauptstraßenlinks.
- Browser-JavaScript mit `node --check` auf Syntax geprüft.

Das sind Funktions- und Konsistenzprüfungen, keine empirische Kalibrierung, Verkehrsprognosegüte oder browserübergreifende Usability-Studie.

## Dateninventar und Annahmen

- Im Arbeitsordner wurden frühere Projektbeschreibungen, fünf Vorlesungs-PDFs und 30 Archive mit 68 Verkehrszählberichten gefunden. Die Zählberichte sind noch nicht extrahiert oder zur Kalibrierung verwendet.
- Ein aktueller OSM-Ausschnitt Nord-Potsdam wurde am 5. Dezember 2026 über Overpass abgerufen und unter `trafficdesk/data/osm_nord_potsdam.json` gespeichert. Geometrie, erfasste Straßenklasse und gepflegte OSM-Tags sind Quelldaten; fehlende Geschwindigkeiten/Spuren werden typisiert ergänzt.
- ALKIS, Zensus, VBB-GTFS und Hausübung-1-Anwendung lagen in diesem Projektordner nicht vor. Darum sind Shuttlelinien keine VBB-Linien, und Wohn-/Arbeits- oder Fahrgastnachfrage ist nicht modelliert.
- Tagesgang, Linknachfrage, Kapazitäten, Stau-/Wetter-/LSA-/Netzwertereignisse, Sensorwerte, Qualität, ÖPNV-Wirkung und Modellwirkung sind synthetisch.
- Attribution/ODbL-Hinweis für OSM steht in `trafficdesk/data/README.md`. Das Modell ist eine anschauliche, vereinfachte Netzsimulation, keine validierte Prognose und keine Mikrosimulation.

## Miro-Übernahme: empfohlene Frames

1. **Auftrag und Anforderungen:** Ziel, vier Szenarien und fachliche Anforderungen aus der Matrix.
2. **Dateninventar und Qualität:** OSM-Bestand vs. synthetische Größen, fehlende GTFS/ALKIS/Zensus und offene Zählberichte.
3. **Architektur:** Mermaid-Flussbild, lokale Komponenten, Speicherung und Browser/Server-Verantwortung.
4. **Ereignis- und Sensorikmatrix:** vier Reihen aus Detektionsmatrix mit Sensor, Trigger, Güte und Status.
5. **Simulation:** Zeitschritt, Basis/Ereignis/Strategie, Tagesgang, Rückstauausbreitung und KPI-Ausgabe.
6. **Strategien und Maßnahmen:** Zielkategorie, Maßnahme, technisches System, Auto/Manuell und Konfliktgruppe.
7. **Validierung:** Testfälle plus API-/Syntaxprüfung; offene Empirievalidierung sichtbar als Folgearbeit.
8. **KI-Arbeit und Entscheidungen:** KI führte Inventur, Folienauswertung, Architekturvorschlag, Implementierung, Dokumentation und Tests aus. Fachbegriffe wurden gegen die lokalen Folien und offenen Stellen gegen die Bestandsaufnahme geprüft. Eine fachkundige Person muss die Modellparameter und Lehr-Auslegung abschließend bewerten.

## Grenzen und Folgearbeiten

1. Die 68 Zählberichte exemplarisch extrahieren, prüfen und für eine transparente Tagesgangkalibrierung nutzen.
2. Frühere Hausübung-1-Daten und VBB-GTFS erneut lokalisieren oder rechtmäßig beziehen und integrieren.
3. Nachfrage-, LSA- und ÖPNV-Wechselwirkungen fachlich präzisieren; Rückstaumodell an realen Fällen validieren.
4. Lehrseitige FB-8-Priorität/Güte-Regel und mehrdeutige Zustandsskalen abstimmen.
5. Bedienbarkeit in Browsern und Kartenverhalten bei fehlender Internetverbindung praktisch prüfen.
