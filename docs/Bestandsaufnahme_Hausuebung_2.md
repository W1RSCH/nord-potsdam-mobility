# Hausübung 2 – Bestandsaufnahme und Architekturvorschlag

**Stand:** 5. Dezember 2026
**Arbeitsstand:** Phase 1 – Bestandsaufnahme; noch keine Implementierung
**Untersuchungsordner:** Projektordner `Verkehrsmanagement`

## 1. Ergebnis in Kürze

Der Ordner enthält fünf Vorlesungs-PDFs mit zusammen 312 Seiten, 30 ZIP-Archive mit insgesamt 68 historischen Verkehrszählungs-PDFs sowie zwei Dokumentationen aus Hausübung 1. Der Text der fünf Vorlesungs-PDFs wurde lokal extrahiert und die für den Auftrag maßgeblichen Folien wurden ausgewertet. Die frühere Webanwendung und ihre Quell-, Geo-, GTFS- und Analyse-Dateien liegen hier nicht vor. Die historischen Zählberichte sind vorhanden, aber ihre Messwerte wurden noch nicht extrahiert.

Die fachlichen Definitionen und Abläufe sind nun in die Matrix eingearbeitet. Die lokale Extraktion meldete fehlerhafte PDF-Querverweise und unvollständig auslesbare gedrehte Textobjekte; die Ergebnistabellen der Qualitätsindikatoren auf den Folien 78–79 der Situationsgrundlagen enthalten in den ausgelesenen Grafiken keine lesbaren Zellenwerte. Diese Grenzen sind markiert. Nicht durch die Folien definierte Projektanforderungen (z. B. konkrete Trigger-/Beobachtungsrouten oder der hybride Cyberangriff) werden als Entwurfsentscheidungen behandelt, nicht als Lehrdefinition.

**Vorläufige Architektur:** lokaler Python-Dienst mit festem Zeitschritt und vereinfachter, linkbasierter Warteschlangen-/Cell-Transmission-Logik; Netzberechnungen und Ereignis-/Strategieregeln serverseitig; schlanke Kartenoberfläche mit vorbereiteten Netzdaten und inkrementellen Zustandsupdates. NetworkX eignet sich für Netzstruktur und Routen, GeoPandas/Shapely für einmalige Datenaufbereitung und räumliche Zuordnung. Die Empfehlung ist angesichts der früheren Browser-Performanceprobleme plausibel, bleibt aber von der Wiederbeschaffung des alten Codes sowie der Festlegung noch uneindeutiger Güte- und Schwellenregeln abhängig.

## 2. Vorgehen und Grenzen

- Projektbaum und Dateitypen rekursiv inventarisiert; der Projektstamm ist kein Git-Arbeitsverzeichnis.
- Die beiden vorhandenen Markdown-Dokumente zur Netzmethodik und zum Präsentationsleitfaden gelesen.
- Alle 30 Zählungsarchive auf Dateieinträge geprüft: 68 enthaltene PDFs, überwiegend Berichte aus 2010 bis 2023.
- Den Text aller 312 Folienseiten mit der gebündelten lokalen Python-/pypdf-Laufzeit extrahiert; Fachfolien zu Ereignissen, Situationserkennung, Güte, Schwellen, Maßnahmen und Hausübung 2 gezielt geprüft.
- Die Grafikobjekte der Traffic-IQ-Qualitätsindikatoren auf den Folien 78–79 der Situationsgrundlagen visuell geprüft; die Bewertungszellen sind daraus nicht lesbar. Die PDF-Extraktion meldet außerdem fehlerhafte Querverweise und gedrehte Textobjekte, weshalb grafische Elemente nicht pauschal als vollständig ausgewertet gelten.
- Keine vorhandenen Projektdateien überschrieben. Keine Daten entpackt oder verändert.

Die vorhandene Dokumentation beschreibt frühere Hausübung-1-Daten und -Funktionen. Sie ist ein Hinweis auf den früheren Projektumfang, aber kein Nachweis dafür, dass diese Daten oder die Implementierung im aktuellen Ordner vorhanden sind.

## 3. Dateninventar

| Datenbestand | Tatsächlicher Fund | Status und Eignung für Hausübung 2 |
|---|---|---|
| Vorlesungsfolien | 5 PDFs in `Fachliche Grundlage`, zusammen 312 Seiten (ca. 1,6–22,7 MB je Datei) | Text extrahiert und relevante Folien geprüft. Qualitätsindikator-Grafiken teilweise ohne lesbare Tabellenwerte; technische Extraktionswarnungen beachten. |
| Historische Verkehrszählungen | 30 ZIP-Dateien unter `archiv/nord_potsdam_verkehrsmanagement_v12/nord_potsdam_verkehrsmanagement/data/traffic_archives`; 68 enthaltene PDF-Berichte für verschiedene Knoten und Jahre | Empirische Quelle vorhanden, aber nicht tabellarisch ausgewertet. Zählwerte und Zeitbezüge erst nach Extraktion/OCR und Originalkontrolle übernehmen. Keine Tagesganglinie daraus behaupten, bevor Zeitauflösung und Abdeckung geprüft wurden. |
| Methodik Hausübung 1 | `docs/methodik_strategisches_netz.md` | Beschreibt OSM, ALKIS, Zensus, GTFS, Zählberichte und eine modellierte Wohn-Arbeits-Potenzialanalyse aus dem früheren Projekt. Werte sind laut Dokumentation keine gemessenen Verkehrsstärken oder Pendlerzahlen. |
| Präsentationsleitfaden Hausübung 1 | `docs/praesentationsleitfaden.md` | Enthält frühere Ergebnisdarstellungen und methodische Vorbehalte, darunter die begrenzte Abdeckung der drei ausgewerteten Zählstellen und die fehlenden GTFS-Auslastungsdaten. |
| Frühere Aufgabenbeschreibung | `archiv/prompt.txt` | Kontext zur früheren Bearbeitung, keine Implementierung. |
| Weboberfläche und Quellcode | Keine HTML-, CSS-, JavaScript-, Python-, Notebook- oder Worker-Dateien gefunden | Im aktiven Projektordner nicht vorhanden. Vor Neuentwicklung nach separatem Quellstand/Backup suchen. |
| Vektordaten und Netze | Keine JSON-, GeoJSON-, SHP-, GPKG-, PBF- oder ähnlichen Dateien gefunden | OSM-Straßennetz, strategische Abschnitte und Knoten müssen wiederbeschafft oder neu erzeugt werden. |
| ALKIS und Zensus | Keine Rohdaten gefunden | Nicht lokal verfügbar; falls für Szenarien nötig, kontrolliert wiederbeschaffen. Für die Simulation sind sie eher räumlicher Kontext als dynamische Eingabe. |
| GTFS und ÖPNV | Keine GTFS-Dateien oder entpackten Fahrplandaten gefunden | Fahrplanangebot und Liniengeometrien fehlen lokal. Keine Fahrgastnachfrage/Auslastung aus GTFS ableiten. |
| Detektions- und Simulationsdaten | Keine Sensor-CSV, Datenbank oder JSON-Szenarien gefunden | Für Hausübung 2 synthetisch zu erzeugen und klar als Simulation zu kennzeichnen. |
| Routing- und Analyseartefakte | Keine Worker, Graphdateien oder vorberechneten Routingdaten gefunden | Die frühere Laufzeitarchitektur kann nicht direkt geprüft werden. |

### Inhalt der Zählarchive

Die Archive tragen überwiegend Knoten- oder Straßenkennungen (zum Beispiel `1800.zip`, `1851.zip`, `2800.zip`) und enthalten PDF-Berichte mit Straßen-/Knotennamen und Erhebungsjahren. Die Dateinamen belegen die Existenz der Berichte, aber weder konkrete Werte noch Vollständigkeit, Erhebungsdauer oder Vergleichbarkeit. Diese Eigenschaften sind vor dem Einlesen je Bericht zu prüfen.

## 4. Vorläufige Anforderungs- und Nachweismatrix

Die Matrix bildet die Auftragsanforderungen mit den in den Folien gefundenen Begriffen und Abläufen ab. Seitenanker nennen jeweils die PDF-Seite, bei den Zusatzfolien oft zugleich die gedruckte Seitenzahl.

| Fachliche Anforderung und Folienanker | Zugehörige Auftragsanforderung | Umsetzungsvorschlag im Arbeitsplatz | Zugehörige Daten und Sensorik | Nachweis/Visualisierung |
|---|---|---|---|---|
| **Ereignistypen** (Strategiegrundlagen S. 42; Ergänzung S. 2; Services S. 18) | Vier unplanbare Ereignisse; ganzer Beispieltag mit Spitzenstunden | Die Folien unterscheiden planbare, teilweise planbare und unvorhersehbare/nicht prognostizierbare Ereignisse mit Horizont >1 Tag oder <1 Tag. Die Hausübungsfolie führt daneben „periodische Belastung“ als eigene Belastungssituation auf. Daher periodische Tagesnachfrage nicht als vierte Ereignisklasse modellieren. Die vier Störfälle als unplanbar/<1 Tag kennzeichnen, soweit ihre Szenariodefinition das trägt. | Ereigniskalender, synthetische Tagesganglinie; historische Zählungen nach Auswertung | Zeitband mit getrennten Schichten für Grundlast/periodische Belastung und Ereignisse; Ereignisklasse im Editor |
| **Lageerkennung und Situationsbeschreibung** (Ergänzung S. 6–14) | Raumbezug, Zustand, Verfahren, Güte, Auswirkungen | MARZ FB 7 bildet Verfahrensergebnisse auf Situationen ab, beschrieben durch Typ, Zustand, Ort, Verfahren und Güte. Situation meint ein bestimmtes Belastungsbild im Verkehrsnetz; bei überschrittenen Schwellen kann eine Strategie aktiviert werden. | Mess-/Modelldaten, Netzort, Ereignis aus FB 6 | Situationskarte mit diesen Feldern; Zustandsskala und Quellen |
| **Ereignismanagement** (Ergänzung S. 3–5; MARZ FB 6) | Manuelles/automatisches Anlegen, Bearbeiten, Aktivieren, Historie | FB 6 verwaltet aktuelle und künftige Ereignisse. Genannte Attribute: Beschreibung, zeitliche und räumliche Gültigkeit, Ereignistyp mit Priorität und Eingabequelle; manuelle Eingabe oder automatische Erzeugung; Statusänderungen benachrichtigen. Zusatzattribute sind anwendungsabhängig. | Ereigniskalender, Sensor-/Quellmeldung, Straßenzug oder Knoten | Änderbarer Ereigniskalender samt Zeitverlauf, Ort und Eingabequelle |
| **Detektion, Grenzwerte und Trigger** (Strategiegrundlagen S. 77; Ergänzung S. 10–12) | Mindestens zwei automatische Detektionen; Triggerpunkte/Beobachtungsbereiche/-routen | Die Folien begründen Schwellen durch gesetzliche Grenzwerte, Richtlinien/Bemessungsgrundlagen oder politische Aushandlung; dieselben Schwellen dienen Analyse und operativer Strategieaktivierung. Auf dem strategischen Netz sind Detektionseinrichtungen vorzusehen, ggf. ergänzt durch Modelle. Ein formales Lehrmodell für „Triggerpunkt“, Beobachtungsbereich oder Beobachtungsroute wurde in den ausgelesenen Folien nicht gefunden; diese sind konkrete Entwurfsbegriffe der Anwendung. | Synthetische Wetter-, Geschwindigkeits-, Belegungs-, LSA- und Kommunikationsdaten; Mess-/Modellverfahren | Kartenmarker plus Schwellen-/Zeitfensterbegründung, Datengüte und Ereignisprotokoll |
| **Sensorik und Verfahren** (Ergänzung S. 10–12; Services S. 28–33) | Synthetische Sensorobjekte, Datenfusion, defensive Erkennung | Folienbeispiele verwenden Streckenstationen (Niederschlag/Wasserfilmdicke), Radar, stationäre Verkehrsmessung mit Modell und Floating Car Data. Verfahren ordnen Messwerte einem Situationszustand zu; ihre Güte hängt u. a. von Sensorqualität/Stationsabstand, Radarauflösung/-aktualität, Messquerschnittsabständen/Modellgüte oder FCD-Ausstattungsquote/Latenz ab. Die konkrete Angriffserkennung ist Auftragsanforderung, keine Folien-Definition. | Sensortyp, Ort/Erfassungsraum, Intervall, Wert, Zeit, Qualität, Status; synthetische Daten klar markieren | Sensorlayer, Quellenkette, Qualitätsfelder und Detektionsregel |
| **Ergebnisgüte, Verfahrensgüte und Situationsabgleich** (Ergänzung S. 9, 13–14) | Gütefelder pro Detektion; widersprüchliche Meldungen behandeln | FB 8 fasst Situationen desselben Typs und desselben Orts zu genau einer resultierenden Situation zusammen. Die Folien zeigen geordnete Zustandspriorität, Ergebnisgüte und Verfahrensgüte; ein Beispiel verwirft Ergebnisgüte <0,5. Als Auswahlvarianten werden „Güte zuerst“ und „Priorität zuerst“ gezeigt. Es ist keine einzige verbindliche Variante festgelegt; beide dürfen im System nicht stillschweigend vermischt werden. | Verfahrensergebnis, Zustand, räumliche Zuordnung, Ergebnisgüte, Verfahrensgüte | Vergleichstabelle der konkurrierenden Meldungen, sichtbare Auswahlvariante und Begründung |
| **Zustandsskalen / Situationsbewertung** (Ergänzung S. 7–9) | Verkehrsfluss, Geschwindigkeit, Auslastung und ÖPNV-Wirkung vergleichen | Beispielskalen ordnen Zustände von „sehr gut“ bis „schlecht“; weiter rechts liegt höhere Priorität. Beispiele: Reisegeschwindigkeit >40 / 40–31 / 30–21 / 20–10 / <10 km/h; Auslastung freie Strecke <85 / 85–94,9 / 95–99,9 / 99–120 / >120 %. Die Folie hat bei der freien Strecke eine Überlappung (99–99,9 zu 99–120); Buspünktlichkeit überlappt bei +90 s. Diese Grenzen vor einer Implementierung klären und nicht ungeprüft als widerspruchsfreie Standards verwenden. | Simulationszustände plus vom Auftrag gewünschte KPIs; ÖPNV-Angebot/Verspätung synthetisch, falls keine Echtzeitdaten vorliegen | Zustandslegende, Rohwert, Schwellenversion und sichtbarer Hinweis auf gesetzte Modellannahmen |
| **Ziele und Handlungsbedarf** (Strategiegrundlagen S. 20–21, 77; Services S. 39) | Situationsbezogene Ziele und Vergleich | Folienfolge: räumlichen/zeitlichen Wirkungshorizont und Ziele/Referenzen festlegen, messen und entscheiden. Es wird zwischen Einhalten gesetzlicher Grenzwerte und Optimierungs-/Abwägungsentscheidungen unterschieden. Im Auftrag gewählte Kennzahlen sind mögliche Messgrößen, aber Zielwerte brauchen eine dokumentierte Herleitung. | Basiszustand, Belastungsindikatoren, rechtliche/planerische Referenzen nur falls belegt | KPI-Vergleich mit Ziel/Referenz, Wirkungshorizont und Zielkonflikt |
| **Maßnahmenkategorien und Maßnahmen** (Maßnahmenentwicklung S. 48–62; Ergänzung S. 15) | Editierbarer Katalog und Kombinierbarkeit | Maßnahmenkategorien beschreiben einen gewünschten Zielzustand und sind unabhängig von der verfügbaren Technik: Leistungsfähigkeit erhöhen, Routenwahl beeinflussen, Zufluss reduzieren, Verkehrsmittelwahl beeinflussen. Eine konkrete Maßnahme ergibt sich als „Maßnahmenkategorie + System“. FB 9 nennt zugrunde liegenden Typ/Zustand, Eingangsgrößen, Aktivierung/Deaktivierung und Ein-/Ausschaltschwellen. System und Netzbestand sind Grundlage für konkrete Maßnahmen. | Straßennetz, LSA, ÖV-/Informationssysteme, Kapazitäts- und Ereignismanagement | Editierbarer Katalog mit Kategorie, betroffenem System/Ort, Auslöser und Schaltschwellen |
| **Strategiebildung, Aktivierung und Maßnahmenabgleich** (Strategiegrundlagen S. 36; Ergänzung S. 15–17) | Mehrere Maßnahmen zu Strategien kombinieren; manuell/automatisch aktivieren | Eine Strategie ist ein Maßnahmenbündel für eine bestimmte Problemsituation, das Teilsysteme aufeinander abstimmt und den Verkehrsfluss im Netz optimieren soll. Schwellenübertritt kann Aktivierung auslösen. „Szenario“ ist in den Folien nicht einheitlich definiert (teilweise Situation, teilweise Kombination aus Situation und Strategie). FB 10 verlangt Ausschlussabgleich: räumlich überlappende, unverträgliche Maßnahmen dürfen nicht gleichzeitig wirken; restriktivere Maßnahme hat Vorrang, Konfliktmaßnahme wird gekürzt oder entfällt. | Situation, Wirkbereich, Bedingungen, Maßnahmen-/Systemkonflikte | Strategieprotokoll plus räumliche Konflikt-/Ausschlussdarstellung; Auslöser und Rücknahmegrund |
| **Digitalisierung und Systemarchitektur** (Einführung S. 16–19, 57, 67; Ergänzung S. 3; Services S. 28–33) | Sensorik, Datenfusion, digitaler Arbeitsplatz | Dynamisches Verkehrsmanagement beeinflusst aktuelle Nachfrage/Angebot und ist in der Regel ein Maßnahmenbündel. Verkehrsbeeinflussung wirkt situationsabhängig auf Fahrverhalten, Routen- oder Verkehrsmittelwahl. MARZ FB 1–10 gliedert Datenübernahme, -aufbereitung/-haltung/-archivierung, Ereignismanagement, Situationsbewertung/-abgleich, Maßnahmen und Maßnahmenabgleich. Services zeigen stationäre und mobile Daten sowie deren Fusion als Anwendungsbeispiele. | Lokale GIS-/Fahrplan-/Netzdaten fehlen; synthetische Quellen ergänzen, Herkunft kennzeichnen | System-/Datenflussbild entlang FB 1–10 und Layer-/Quellenlegende |
| **Handlungsräume und kritische Netzelemente** (Strategiegrundlagen S. 33, 63, 80; Ergänzung S. 15–17) | Einzel-LSA-Ausfall und regionalen Ausfall vergleichen | Strategisches Netz bündelt möglichst viele Routen/Beziehungen, erschließt Zentren und POI und soll leistungsfähig sein; auch ÖV und intermodale Netze sind möglich. Belastungsgrenzen/Qualitätsmerkmale identifizieren kritische Netzelemente; Strategien zielen auf deren Entlastung. Problemkategorien nennen Überlastung, ÖV-Störung, Engstelle, Unfall, Witterung, Umweltbelastung und Veranstaltungsverkehr. Folie 33 unterscheidet kritische Servicesituationen: Service fehlt/eingeschränkt; Service verfügbar, aber Funktionen vernetzter Systeme fehlen; Wiederherstellungsmittel fehlen; oder Nutzung wird durch Fehlinformation sabotiert. Diese Reaktionsebenen können eine defensive Darstellung des Auftragsangriffs rahmen, ersetzen keine Angriffserkennung. Räumliche Beobachtungsroute und Cyberangriffsklassifikation sind Auftragsergänzungen. | Netzgraph, Knoten-/LSA-Status, Verkehrsbelastung und Shuttle-/ÖV-Korridor | Karte mit betroffenen kritischen Kanten, Wirkbereich, Alternativrouten, Funktions-/Servicezustand und Gegenüberstellung der Ausfallintensität |

**Fachliche Prüfpunkte vor Implementierung:** Klären, welche der beiden FB-8-Auswahlvarianten gelten soll; überlappende Schwellen aus Zustandsskalen nicht automatisch übernehmen; für die projektseitig verlangten Trigger-/Beobachtungsrouten eine eigene, als Entwurf gekennzeichnete Spezifikation erstellen. Die vier projektseitigen Ereignisse sind nicht vollständig durch die Folien klassifiziert; Wetter-/Verkehrs-/Technikausfälle als unplanbar/<1 Tag sind eine Szenarioannahme.

## 5. Architekturvorschlag

### 5.1 Simulationskern

- Python-Prozess als lokale Anwendung; das Frontend kommuniziert über eine lokale HTTP-/WebSocket-Schnittstelle.
- Gerichteter Straßengraph mit NetworkX für Konnektivität, Wege und betroffene Korridore. Netzaufbau und räumliche Aufbereitung erfolgen einmalig, nicht bei jedem Simulationsschritt.
- Fester, nachvollziehbarer Zeitschritt (Startvorschlag: 1–5 Simulationsminuten) mit zeitabhängiger Grundnachfrage, Ereigniswirkungen und Strategiemaßnahmen.
- Vereinfachte linkbasierte Verkehrsfluss- und Warteschlangenlogik. Eine CTM-nahe Logik ist für Rückstau und dessen Ausbreitung über benachbarte Knoten geeigneter als reine freie Reisezeitfaktoren. Modellumfang klein halten: Linkkapazität, freie Geschwindigkeit, Belegung/Warteschlange, Abfluss, Knotenrestriktion und Übergabe an Nachbarlinks.
- Ergebnisse je Zeitschritt: Verkehrsstärke, Auslastung, Geschwindigkeit, Reisezeit, Rückstau sowie betroffene ÖPNV-Verbindungen/-Verspätung. Alle Werte sichtbar als Simulationsergebnisse markieren.
- Keine Agenten-/Mikrosimulation und zunächst kein SUMO. SimPy ist nicht erforderlich, solange ein einfacher deterministischer Zeitschritt die Szenarien abbildet.

### 5.2 Daten und Persistenz

- Trennung von statischem Netz, Szenariokonfiguration, synthetischen Sensorereignissen und erzeugten Simulationsergebnissen.
- GeoPandas/Shapely für Import, Projektion, Geometrieprüfung und räumliche Zuordnung; danach auf schlanke, vorberechnete Netzsegmente begrenzen.
- JSON für erste editierbare Ereignis-, Sensor-, Maßnahmen- und Strategieprofile; SQLite ergänzen, falls Versionierung oder größere Zeitreihen persistiert werden müssen.
- Jede Größe erhält Herkunft und Status: gemessen, aus Quelle übernommen, abgeleitet oder synthetisch. Fehlende Daten nicht stillschweigend auffüllen.

### 5.3 Oberfläche und Leistung

- Karte bleibt zentral. Die Oberfläche zeigt Zeitleiste, Szenarioauswahl, Ereignis-/Sensorlayer und Strategieeditor.
- Berechnung ausschließlich im Backend, nicht im Browser-Hauptthread. Das Frontend erhält nur geänderte Zustände und kartografisch generalisierte Geometrien.
- Für den ersten Prototyp Leaflet nur dann weiterverwenden, wenn der frühere Quellcode wieder auftaucht und sich das Performanceproblem eingrenzen lässt. Sonst eine schlanke Kartenbibliothek wählen und die Backend-/Frontend-Schnittstelle unabhängig halten.
- Große Bestandslayer nicht bei jedem Tick neu zeichnen; Ereignisse und Betroffenheitszustände als kleine, inkrementell aktualisierte Overlays behandeln.

### 5.4 Bewertung und offene Architekturentscheidungen

| Entscheidung | Vorschlag | Begründung | Noch zu klären |
|---|---|---|---|
| Simulationsniveau | Aggregierter Link-/Knotenansatz mit Warteschlangen und Spillback | Erklärt Kapazitätsüberschreitung und Kaskaden ohne Mikrosimulation | Anforderungen und Begriffe aus Vorlesungsfolien; verfügbare Netzauflösung |
| Rechenort | Python-Backend | Hält Graph- und Simulationsberechnung aus dem Browser-Hauptthread heraus | Windows-/Linux-Startpaket und installierbare Abhängigkeiten |
| Routing | NetworkX, vorberechnet bzw. bei Änderungen gezielt neu | Für den begrenzten strategischen Ausschnitt voraussichtlich ausreichend | Größe und Qualität des tatsächlich verfügbaren Straßennetzes |
| Geodaten | GeoPandas/Shapely nur bei Import/Aufbereitung | Vermeidet unnötige GIS-Arbeit pro Zeitschritt | Vorhandene Projektionen und Datenlizenzen nach Wiederbeschaffung |
| Taktung | Diskreter Zeitschritt; Startwert 1–5 Minuten | Gut nachvollziehbar für Tagesgang und Strategieauslösung | Genauigkeit, Laufzeit und Lehrvorgaben |
| Oberfläche | Lokal gehostete Weboberfläche; Kartenbibliothek nach Quellcodeprüfung wählen | Plattformübergreifend und passend zur vorhandenen Karte | Alten App-Quellstand finden oder begründete Neuentwicklung |
| Speicherung | JSON zuerst, SQLite bei Bedarf | Wenige Installationsschritte; einfach editierbare Szenarien | Umfang der Zeitreihen und gewünschte Wiederaufnahme |

### 5.5 Fachliche Prozessbausteine nach MARZ-Funktionsbereichen

Die fachliche Prozesssicht orientiert sich an der in der Ergänzungsfolie beschriebenen MARZ-Ontologie FB 1–10. Das ist eine logische Gliederung für den studentischen Arbeitsplatz, keine Behauptung, eine vollständige Verkehrsrechnerzentrale nach MARZ zu implementieren.

| Folienbaustein | Umsetzungsidee im Arbeitsplatz |
|---|---|
| FB 1–5: Datenübernahme, -aufbereitung, -haltung, -archivierung und Betriebsdatenaufbereitung | Import-/Normalisierungsschicht, Zeitreihen- und Zustandsablage; Herkunft und Datenqualität erhalten |
| FB 6: Ereignismanagement | Ereigniskalender für manuelle und automatisch erzeugte Ereignisse mit zeitlichem/räumlichem Gültigkeitsbereich, Typ/Priorität und Eingabequelle |
| FB 7: Situationserkennung und -bewertung | Verfahren bildet Mess-/Modellergebnisse auf Situationstyp, Zustand, Ort, Verfahren und Güte ab |
| FB 8: Abgleich der Situationserkennung | Gleichen Situationstyp und Ort zusammenführen; ausgewählte Prioritäts-/Güteregel transparent anwenden |
| FB 9: Verkehrsbeeinflussungsmaßnahmen | Maßnahmen anhand Zustand, Ereigniskalender und weiterer Eingangswerte ein- oder ausschalten; Einsatzbereich und Schwellen verwalten |
| FB 10: Maßnahmenabgleich | Räumliche Konflikte anhand einer Ausschlussmatrix prüfen; betroffene Maßnahme kürzen oder entfallen lassen |

Für die Oberfläche sind die Schritte FB 6/7/8/9/10 als prüfbare Statusfolge geeigneter als eine einzelne undurchsichtige automatische Detektion.

## 6. Fachliche Modellgrenzen und Qualitätsregeln

- Historische Zählungen sind punktuell und zeitlich uneinheitlich; sie ersetzen keine flächendeckende Nachfrage- oder OD-Matrix.
- Zensus- und ALKIS-Bestände aus der früheren Methodik sind in diesem Ordner nicht enthalten. ALKIS-Nutzungsflächen sind keine Beschäftigtenzahlen; modellierte Wohn-Arbeits-Potenziale sind keine gemessenen Pendlerverkehre.
- GTFS beschreibt Fahrplanangebot und Geometrien, sofern ein Datensatz wiederbeschafft wird; es belegt weder Fahrgastaufkommen noch Auslastung.
- Sensorwerte, Tagesgänge und Ereignisverläufe müssen synthetisch gekennzeichnet, reproduzierbar erzeugt und mit ihren Annahmen dokumentiert werden.
- Eine gleichzeitige Kommunikationsanomalie oder mehrere LSA-Ausfälle können einen hybriden Angriff im Simulationsszenario plausibilisieren, aber keinen realen Angriff beweisen. Oberfläche und Protokoll verwenden daher Status wie „Verdacht“ und „bestätigter Simulationszustand“.
- Eine Strategie darf nur dort als wirksam erscheinen, wo ihr Wirkmechanismus im Modell abgebildet ist. Wirkungen und Grenzen werden gemeinsam mit dem KPI-Vergleich gezeigt.

## 7. Nächste Schritte vor der Implementierung

1. Für die mehrdeutigen Werte der Zustandsskalen und die alternative FB-8-Auswahlregel eine eindeutige Projektregel festlegen; offene Schwellen als Modellannahmen kenntlich machen.
2. Frühere Hausübung-1-Quellstände und fehlende Rohdaten gezielt wiederfinden oder Verfügbarkeit klären. Vorhandene Zählberichte zunächst exemplarisch extrahieren und gegen PDF-Originale kontrollieren.
3. Aus Datenverfügbarkeit und Lehrinhalten einen minimalen Netzausschnitt, Simulationszeitschritt und messbare Zielgrößen festlegen.
4. Erst danach Simulationskern und Strategiearbeitsplatz stufenweise implementieren; vor Änderungen an wiedergefundenen Altdateien Bestand sichern.

## 8. Dokumentation der KI-Arbeit in Phase 1

- KI hat den Projektbaum inventarisiert, vorhandene Projekttexte und den aus allen fünf Vorlesungs-PDFs extrahierten Text ausgewertet sowie die Anforderungs-/Datenzuordnung und den Architekturvorschlag formuliert.
- Die KI-Empfehlung ist ein kleiner diskreter Backend-Simulator mit Spillback-Abbildung. Diese konkrete Simulationslogik ist eine Architekturentscheidung aus dem Projektauftrag und keine in den Folien vorgeschriebene Methode.
- Die Folien wurden zur fachlichen Zuordnung verwendet. Die Extraktion meldet fehlerhafte Querverweise und unvollständig auslesbare gedrehte Textobjekte; einzelne Qualitätsindikator-Grafiken liefern keine verwertbaren Zellwerte. Visuelle Prüfung erfolgte für diese kritischen Grafiken, aber nicht für jede dekorative oder bildbasierte Folie.
- Vorhanden sind fünf Folien-PDFs, zwei Projekt-MD-Dateien, eine archivierte Aufgabenbeschreibung und 30 Zählungs-ZIP-Archive mit 68 Bericht-PDFs. Die früher in den Projekttexten genannten OSM-, ALKIS-, Zensus- und GTFS-Bestände wurden im aktuellen Ordner nicht gefunden.
- Noch nicht ausgeführt: OCR/Prüfung der 68 Zählberichts-PDFs, Zählwertauswertung, Datenbereinigung, Simulation, automatische Detektion, Testfälle, Performance-Messung und Validierung.
- Verbleibende Grenzen sind fehlende Anwendungs-/Geodaten und noch nicht ausgewertete historische Zählwerte; eine Simulation wäre damit zunächst synthetisch und nicht empirisch kalibriert.

## 9. Implementierungsnachtrag – 5. Dezember 2026

Die damalige Empfehlung „erst danach implementieren“ bezog sich auf den Abschluss der Bestandsaufnahme. Nach der Konzeptphase wurde der Arbeitsplatz in `trafficdesk/` aufgebaut. Der Datenbestand wurde um einen dokumentierten OpenStreetMap-Ausschnitt erweitert; Nachfrage, Messwerte, Sensorzustände und Planungsshuttles bleiben synthetisch. Details zu Architektur, Funktionen, Miro-Frames, Sensor-/Strategiematrizen und ausgeführten Prüfungen stehen in [Umsetzung_Hausuebung_2.md](Umsetzung_Hausuebung_2.md). Die vier Kernprüfungen laufen; die historischen Zählberichte sind weiterhin nicht ausgewertet und das Modell ist nicht empirisch kalibriert.
