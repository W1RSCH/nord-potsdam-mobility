# Verkehrsdaten und Herkunft

## Straßennetz

`osm_nord_potsdam.json` ist ein OpenStreetMap-Auszug für den Bereich 52.38–52.50° N / 12.96–13.19° E. Abfrage: Straßen der Klassen motorway, trunk, primary, secondary, tertiary, unclassified, residential und living_street. Abgerufen über die Overpass API am 5. Dezember 2026; der genaue OSM-Datenstand steht im Feld `osm3s.timestamp_osm_base` der Datei.

© OpenStreetMap contributors. Die Daten stehen unter der Open Database License (ODbL) 1.0. Die lokale Straßendatenbank ist ein abgeleiteter Ausschnitt; bei Weitergabe müssen die OpenStreetMap-Attribution und ODbL-Hinweise erhalten bleiben. Lizenzhinweise: https://www.openstreetmap.org/copyright und https://opendatacommons.org/licenses/odbl/1-0/.

## Modellannahmen und synthetische Quellen

- Straßengeometrie, Straßenklasse, `maxspeed` und `lanes` kommen – falls im OSM-Objekt gepflegt – aus dem Auszug. Fehlende Geschwindigkeit und Spurzahl werden durch typisierte Annahmen ergänzt.
- Kapazitäten je Straßenklasse, Tagesgang, Linknachfrage, Warteschlangen, Wetterwerte, LSA-Status, Detektoren und ÖPNV-Angebotswirkung sind synthetische Modellgrößen, keine Potsdamer Messwerte.
- Die ÖPNV-Layer verwenden die lokale Kopie `vbb_gtfs_routes.geojson` aus dem Projektarchiv. Je Linienkennung wird für die schnelle Kartendarstellung ein repräsentativer Linienabschnitt angezeigt; das ist keine vollständige Fahrplan- oder Nachfrageabbildung.
- `bicycle_counts.json` enthält 37 historische Potsdamer Zählstellen im Nordraum mit auswertbaren RAD-Werten (Früh-/Nachmittagsspitze). Die Werte stammen aus den OCR-/PDF-Auszügen im Projektarchiv, können unterschiedliche Jahre und Erhebungsbedingungen haben und kalibrieren nur den illustrativen Radverkehrstagesgang.
- Leaflet 1.9.4 ist lokal unter `trafficdesk/web/vendor` beigelegt, damit die Oberfläche ohne Paket-CDN auskommt. Die Grundkarte verwendet Standard-OSM-Kacheln über HTTPS und sichtbare Attribution; dafür ist Internet nötig. Das lokale Straßennetz bleibt auch ohne Kacheln sichtbar.
