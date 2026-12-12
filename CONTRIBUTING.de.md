[English](CONTRIBUTING.md) · **Deutsch** · [Magyar](CONTRIBUTING.hu.md)

# Mitmachen

Diese Datenbank beschreibt Workstations, Server, Mainboards sowie Business-, Heim- und Edge-PCs
anhand offizieller Herstellerdokumente. Ihre schwierigste Frage lautet: **Wie viele GPUs bekommen
in diesem Rechner eine echte, gleichzeitige PCIe-Anbindung, und unter welchen Bedingungen?**
Genauigkeit geht vor Vollständigkeit.

## Regeln

1. **Nur offizielle Herstellerquellen**: Handbücher, Datenblätter, QuickSpecs, PSREF, Service-
   und Wartungshandbücher, Spezifikationsseiten des Herstellers. Keine Foren, keine
   Händlerangebote, keine Testberichte. Ein Preisvergleichsportal kann helfen, das offizielle
   Dokument zu *finden*, ist aber nie die Quelle.
2. **Jeder Wert braucht einen Claim** mit *wörtlichem* Zitat und der *physischen* PDF-Seite:
   ```yaml
   - field: slots.SLOT3.electrical_lanes_max
     value: 16
     status: source_supported
     method: manual
     source: manual          # id eines Eintrags in `sources` des Datensatzes
     page: 37                # physische PDF-Seite (nicht die gedruckte Seitenzahl)
     quote: "SLOT3 PCIe 4.0 x16"
   ```
3. **Unbekannt bleibt `null`.** Niemals elektrische Lanes aus der physischen Slotgröße oder die
   Verdrahtung eines Boards aus der Lane-Anzahl der CPU ableiten. Die einzigen erlaubten
   abgeleiteten Werte sind die abgesicherten Fälle in
   [docs/architecture.de.md](docs/architecture.de.md#abgeleitete-werte), jeweils mit Verweis auf
   die Spezifikation, aus der sie stammen.
4. **Hat ein KI-Werkzeug geholfen?** Markiere diese Claims mit `method: llm`, mit wörtlichem
   Zitat und Seite wie jeden anderen Claim, und mit dem Status `source_supported`. Niemals
   `human_verified`: Das ist der Schritt des Maintainers.
5. Datensätze liegen in `data/products/<hersteller>/<id>.yaml` (geprüft),
   `data/products/approved/` (vom Maintainer im Review-Editor freigegeben) und `data/drafts/`
   (automatische Entwürfe). Einen Entwurf korrigierst du direkt an Ort und Stelle. Für einen
   freigegebenen Datensatz öffnest du ein Issue oder einen Pull Request; der Maintainer übernimmt
   die Änderung in den Review-Editor, da dieser Ordner von dort aus geschrieben wird. Eine
   geprüfte oder freigegebene Kopie hat immer Vorrang vor einem Entwurf mit derselben id.
6. Die Daten stehen unter CC BY 4.0 ([data/LICENSE.de.md](data/LICENSE.de.md)), der Code unter
   MIT ([LICENSE](LICENSE)); Beiträge erfolgen unter denselben Bedingungen.

## Was mit deinem Pull Request passiert

Die CI prüft das Schema und die Topologieregeln und führt die Tests aus. Zitate werden vom Sammler
des Maintainers gegen das archivierte Herstellerdokument geprüft (die Dokumente selbst werden hier
nicht weiterverbreitet); bis dahin wird ein neues Zitat als *Prüfung ausstehend* angezeigt, nicht
als quellenbelegt.

Deutsche Pull-Request-Vorlage: beim Erstellen `?template=de.md` an die Compare-URL anhängen.

Falschen Wert gefunden, aber keine Lust, YAML zu bearbeiten? Öffne ein
**„Fehlerhafte Daten“**-Issue.
