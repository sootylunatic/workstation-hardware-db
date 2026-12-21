[English](README.md) · **Deutsch** · [Magyar](README.hu.md)

# workstation-hardware-db

Eine offene, ständig wachsende **Suchmaschine für Workstations, Server, Mainboards sowie Business-,
Heim- und Edge-PCs**: aktuelle Modelle und ältere, zu denen man kaum noch etwas findet.

> **Beta.** Die Daten wachsen noch, die meisten Einträge sind automatische Entwürfe: vor dem Kauf
> bitte die verlinkte Quelle prüfen.

<p align="center">
  <b>Suche:</b> <a href="https://sootylunatic.github.io/workstation-hardware-db/">https://sootylunatic.github.io/workstation-hardware-db/</a> (English, Deutsch, Magyar)
  <br><br>
  <a href="https://sootylunatic.github.io/workstation-hardware-db/"><img src="docs/img/site.png" alt="Suchseite: PCIe-Suche mit Schnellsuchen und Filtern" width="900"></a>
</p>

## Abdeckung

Wächst ständig. Derzeit gesammelte Hersteller: Dell, HP, HPE, Lenovo, Fujitsu, Supermicro, ASUS,
GIGABYTE, ASRock Rack, MSI und TYAN. Die Kategorien folgen der Produktlinie des Herstellers:
Workstation, Server, Mainboard, Business-PC (`office_pc`), Heim- / Gaming-PC (`consumer_pc`) und
Edge-PC. Eine Rack-Workstation bleibt eine Workstation; die physische Bauform ist Gehäuse und
Formfaktor. Die Seite zeigt die aktuellen Zahlen. Fehlt ein Rechner? Öffne ein
**„Neues Produkt“**-Issue.

<!-- coverage:start -->
Stand: 2026-12-21.

| Hersteller | Datensätze | Abdeckung | Ausgefüllt | Geprüft |
|---|--:|---|---|---|
| Dell | 502 | `██░░░░░░░░` 20% | `██░░░░░░░░` 25% | `░░░░░░░░░░` 0% |
| HP | 207 | `█░░░░░░░░░` 12% | `██░░░░░░░░` 21% | `░░░░░░░░░░` 0% |
| Lenovo | 269 | `██████████` 100% | `████████░░` 82% | `░░░░░░░░░░` 4% |
| Supermicro | 635 | `██████░░░░` 56% | `█████░░░░░` 50% | `░░░░░░░░░░` 0% |
| ASRock Rack | 16 | `░░░░░░░░░░` 2% | `█████░░░░░` 49% | `█░░░░░░░░░` 12% |
| GIGABYTE | 819 | `██████████` 100% | `██████░░░░` 59% | `░░░░░░░░░░` 0% |
| ASUS | 691 | `███████░░░` 66% | `█████░░░░░` 54% | `░░░░░░░░░░` 0% |
| MSI | 16 | `░░░░░░░░░░` 0% | `█████░░░░░` 53% | `░░░░░░░░░░` 0% |
| Fujitsu | 53 | `░░░░░░░░░░` 4% | `██████░░░░` 60% | `░░░░░░░░░░` 0% |
| HPE | 95 | `█░░░░░░░░░` 8% | `█████░░░░░` 53% | `░░░░░░░░░░` 0% |
| TYAN | 1 | `░░░░░░░░░░` 0% | `████████░░` 75% | `░░░░░░░░░░` 0% |

*Abdeckung*: detaillierte Datensätze gemessen am Ziel von 50 je Hersteller. *Ausgefüllt*: Anteil der Feldgruppen (PCIe, Speicher, CPU, Chipsatz, Laufwerke; bei Systemen auch Gehäuse und Stromversorgung), die durch ein im Dokument gefundenes Zitat oder eine manuelle Prüfung belegt sind; was ein Produkt nicht haben kann (z. B. ein Sockel bei verlöteter CPU), zählt nicht mit. *Geprüft*: vom Maintainer Feld für Feld geprüfte Datensätze; der Rest sind automatische Entwürfe.
<!-- coverage:end -->

## Warum

Es gibt keine Seite, die all das aktiv sammelt. Hersteller-Konfiguratoren zeigen nur, was heute
verkauft wird. Die Spezifikationen älterer Rechner sind über Handbücher, Datenblätter, QuickSpecs,
PSREF-Blätter und Service-Handbücher verstreut. Gebrauchtmarktplätze lassen sich nur nach
Modellnamen durchsuchen, man muss also schon wissen, *welches* Modell man will, bevor man danach
suchen kann.

Dieses Projekt schließt die Lücke. Ein Sammler liest offizielle Herstellerdokumente und fügt
laufend Rechner hinzu, ein Maintainer prüft sie, und jeder Wert verlinkt auf die Seite, von der
er stammt.

## Was du damit machen kannst

| Du willst … | Wie |
|---|---|
| 4 GPUs mit vollem PCIe 4.0 x16, alle gleichzeitig | PCIe-Filter: Slots, Lanes, Generation, nur direkt an der CPU |
| Alle Workstations eines Herstellers, auch nicht mehr verkaufte | Hersteller- + Kategoriefilter |
| 1 TB+ ECC-Speicher, 8 Kanäle pro CPU, DDR5, RDIMM | Speicherfilter: Typ, Modultyp, ECC, Kanäle, DIMM-Slots, Kapazität, Geschwindigkeit |
| Eine bestimmte CPU-Familie, einen Sockel oder eine CPU-Anzahl | CPU-Filter: Familie, Generation, Modell, Sockel, CPU-Anzahl |
| Platz für Laufwerke und ein ausreichend starkes Netzteil | Laufwerksfilter (M.2, SATA, U.2 … nach Anzahl) und minimale Netzteilleistung |
| Eine GPU-, iGPU- oder NPU-Option | GPU- / iGPU- / NPU-Filter |
| Einen Tower-, Small-Form-Factor-, Mini- oder Rack-Rechner | Gehäuse- und Formfaktorfilter |
| Einen gebrauchten Rechner auf eBay, aber eBay kann nicht nach „Tower mit 4 x16-Slots“ suchen | passende Modelle hier finden, dann die Gebrauchtmarkt-Links pro Modell öffnen (eBay, Kleinanzeigen, willhaben, Hardverapró) |
| Ein Angebot zuordnen, das nur eine Teile- oder OEM-Nummer zeigt | Textsuche nach Modell oder Teilenummer |
| Zwei Kandidaten nebeneinander vergleichen | Vergleichsansicht |
| Neu erschienene Rechner | der Sammler prüft wöchentlich die Dokumentlisten der Hersteller; neue Modelle erscheinen als gekennzeichnete Entwürfe |

## Worauf du dich verlassen kannst

- **Jeder Wert hat eine Quelle:** ein wörtliches Zitat und die Seite eines offiziellen
  Herstellerdokuments, direkt verlinkt auf die PDF-Seite des Herstellers.
- **Unbekannt bleibt unbekannt:** Fehlende Daten sind `null`, nie geschätzt. Ein Feld kann auch
  *keine* (offiziell nicht vorhanden) oder *nicht angegeben* (der Hersteller sagt nichts dazu)
  lauten. Treffer mit fehlenden Daten werden getrennt als *möglich* angezeigt.
- **Der Nachweis ist ein sichtbares Label:** `ungeprüft` (z. B. automatische Entwürfe) <
  `quellenbelegt` (Zitat per Code gegen das Dokument geprüft) < `manuell geprüft` (vom
  Maintainer geprüft).
- **Abgeleitete Werte sagen, woher sie kommen:** Einige Werte folgen aus der offiziellen
  Spezifikation eines genannten Bauteils, nie aus einer Vermutung. Beispiele: Sockel und
  Speicherkanäle einer angegebenen CPU-Familie, ECC-Unterstützung eines angegebenen Chipsatzes.
  Ein solcher Wert zitiert diese Spezifikation und trägt einen Hinweis.
- **KI-gestützte Einträge sind gekennzeichnet:** Werte, bei deren Suche ein Sprachmodell
  geholfen hat, behalten die Methode `llm` und ein wörtliches Zitat. Sie sind selbst nie
  `manuell geprüft`. Bestätigt der Maintainer einen solchen Wert, kommt ein eigener, manuell
  geprüfter Eintrag auf demselben Nachweis hinzu.
- **PCIe wird elektrisch und pro Konfiguration gezählt:** Ein x16-Steckplatz, der als x8
  verdrahtet ist, zählt als x8. Geteilte Lanes, Slots an der zweiten CPU, Riser und
  abgeschaltete M.2-Anschlüsse erscheinen als Bedingungen.

## Daten

| Pfad | Inhalt |
|---|---|
| `data/products/<hersteller>/<id>.yaml` | von Hand geschriebene, geprüfte Datensätze |
| `data/products/approved/<hersteller>/<id>.yaml` | Datensätze, die der Maintainer im Review-Editor Feld für Feld freigegeben hat |
| `data/drafts/<hersteller>/<id>.yaml` | automatische Entwürfe des Sammlers (gekennzeichnet) |
| `data/evidence/<sha256>.json` | Prüfstempel: welche Zitate auf welcher Seite welcher Dokumentversion gefunden wurden (nur Hashes) |

Ein geprüfter oder freigegebener Datensatz hat immer Vorrang vor einem Entwurf mit derselben id.

Der Sammler läuft auf einem privaten Server und lädt nur offizielle Herstellerdokumente. Die
Dokumente selbst werden hier **nicht** weiterverbreitet; Datensätze verlinken die URL des
Herstellers. Jede Änderung auf `main` baut die Seite neu, und ein Build wird nur veröffentlicht,
wenn Tests, Validierung und der Paritätstest (Browsersuche = Python-Engine, Zeile für Zeile)
bestehen.

## Mitmachen

Falscher Wert? Öffne ein **„Fehlerhafte Daten“**-Issue oder bearbeite die YAML-Datei und sende
einen Pull Request. Siehe [CONTRIBUTING.de.md](CONTRIBUTING.de.md). Nur offizielle
Herstellerquellen, wörtliches Zitat + PDF-Seite oder eine andere geeignete offizielle Quelle.

## Lokal ausführen

Benötigt Python 3.12 und Node 20.

```sh
pip install -r requirements-core.lock
scripts/build-site.sh                       # Tests, Validierung, Export, Parität, Smoke-Test -> build/site
cd build/site && python3 -m http.server     # http://localhost:8000 öffnen
```

Dokumentation: [docs/architecture.de.md](docs/architecture.de.md) (Modell, Datensatzformat,
Nachweise, Review, Veröffentlichung), [docs/validation.de.md](docs/validation.de.md) (Statusregeln
und Testmatrix).

## Lizenz

Code: [MIT](LICENSE). Daten: [CC BY 4.0](data/LICENSE.de.md). Namensnennung:
„Daten: workstation-hardware-db (CC BY 4.0)“. Kurze Herstellerzitate sind Belegzitate;
Produktnamen sind Marken ihrer Inhaber.
