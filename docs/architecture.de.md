[English](architecture.md) · **Deutsch** · [Magyar](architecture.hu.md)

# Architektur

**Data-as-code**: eine YAML-Datei pro Produkt, validiert mit Pydantic; git liefert Historie,
Diff, Review und Backup. Der Nachweis reist mit dem Wert (`claims:` innerhalb jeder Variante).
Die Automatik schlägt vor (Entwürfe), ein Mensch gibt frei (geprüfte Datensätze).

Drei Ebenen, getrennt gehalten: das **Modell** (ein Mitglied einer Produktlinie, ein Datensatz),
seine **Hardwarevarianten** (Board-Revision, Gehäuse oder OEM-Teilenummer, die die Hardware
ändert, je ein Eintrag in `variants[]`) und **Werkskonfigurationen** (mit dem Rechner verkaufte
CPU-, Speicher-, GPU- und Netzteiloptionen, als Optionen innerhalb einer Variante gelistet, nie als
eigene Hardware).

## Module (`src/hwdb/`)

- `schema.py` – Datensatzmodell. Produkt → Varianten (Revision / OEM-Teilenummer) →
  Slots, Topologien, Speicher, Claims.
- `paths.py` – Feldpfade der Claims (`slots.PCIE1.electrical_lanes_max`, `topologies.default`, …).
- `evidence.py` – Archivaufbau und Zitatprüfung (normalisierter Teilstring auf der angegebenen
  Seite).
- `resolve.py` – effektiver Claim-Status und Status pro Feld.
- `validate.py` – strukturelle Invarianten.
- `topology.py` – Suchmaschine; `search()` ist der einzige Einstiegspunkt für
  Liste/Facetten/Export.
- `catalog.py`, `cli.py`.
- `export.py` – öffentliche `catalog.json` (Datensätze, `derived`-Eingaben der Engine, Presets,
  Paritätsraster).
- `stamps.py` – Prüfstempel, die der Sammler-Rechner aus seinem Dokumentarchiv schreibt.
- `coverage.py` – Anzahl der Datensätze und Feldabdeckung pro Hersteller, gemessen am
  Ziel je Hersteller.
- `applicability.py` – welche Felder ein Produkt belegbar nicht haben kann (zählen nicht als fehlend).
- `gpurows.py` – hält GPU-Optionslisten frei von Zeilen, die keine GPUs sind.
- Der Sammler (Hersteller-Adapter, Fetcher, Extraktor, Job-Queue) und der Review-Editor laufen auf
  einem privaten Server und sind nicht Teil dieses Repositorys. Ihre Ausgabe sind `data/drafts/`,
  `data/products/approved/` und `data/evidence/`.

## PCIe-Modell

- **Slot**: physische Breite, Steckverbinder, maximale Generation, maximale elektrische Lanes,
  Upstream-Typ.
- **Topologie**: eine Konfiguration, deren Links *gleichzeitig* funktionieren. Sie listet die
  aktiven Slots mit ihren dortigen Lanes/Generationen (weggelassen = Slot-Maximum; explizites
  `null` = unbekannt), optional die Uplink-Kette (CPU-Root-Port → Switch …), `requirements`
  (2. CPU, Riser, BIOS, Sonstiges: machen Ergebnisse *bedingt*) und `tradeoffs` (informativ,
  z. B. „M.2_2 deaktiviert“).
- Eine Topologie gilt nur als dokumentiert, wenn der Claim `topologies.<name>: true` geprüft ist.
- Slots, die in keiner Topologie stehen, werden nie gezählt.

## Datensatzformat (gekürzt)

```yaml
id: vendor-model                 # = Dateiname
manufacturer: vendor
canonical_model: MODEL
category: motherboard            # Produktlinie: workstation | server | motherboard | office_pc | consumer_pc | edge_pc | barebone
sources:
  - {id: manual, url: https://…, source_type: manual, sha256: <64 hex>}
variants:
  - id: rev-1-01
    revision: "1.01"
    cpu_socket_count: 1
    memory: {type: DDR4, channels_per_cpu: 8, dimm_slots: 8}
    slots:
      - {label: SLOT7, physical_width: 16, generation: 4, electrical_lanes_max: 16, upstream_type: direct_cpu}
    topologies:
      - name: default
        slots: [{slot: SLOT7}]
    claims:
      - {field: slots.SLOT7.electrical_lanes_max, value: 16, status: source_supported,
         source: manual, page: 14, quote: "SLOT7 PCIe 4.0 x16"}
      - {field: topologies.default, value: true, status: human_verified, reviewed_by: maintainer,
         note: "block diagram p.12: all slots direct CPU, no sharing"}
```

## Plattform, Speicher, Laufwerke (pro Variante)

- `socket`, `cpu_socket_count`, `chipset` (SoC-Boards: „System on Chip“ wie gedruckt),
  `cpu_support[]` (Familie, `pcie_gen`, `min_bios`). Unterscheiden sich die gelisteten
  Familien in der PCIe-Generation, tragen Ergebnisse einen CPU-Hinweis
  (`pcie_gen_depends_on_cpu`).
- `memory`: DDR-Typ, ECC, Modultypen, DIMM-Slots, Kanäle pro CPU (getrennt gehalten),
  Gesamtmaximum; `memory.configs[]` = maximale Kapazität/Geschwindigkeit pro dokumentiertem
  Aufbau (Modultyp, CPU-Familie, DPC).
- `storage[]`: M.2 / U.2 / SATA / SAS / OCuLink / SlimSAS / MCIO / Mini-SAS HD mit gedrucktem
  Label, Anzahl, Protokollen, PCIe-Generation/Lanes, Formfaktoren, Controller.
  Jede Topologie kann `storage`-Zustände auflisten, sodass ein Ergebnis zeigt, welche
  Anschlüsse in dieser Konfiguration wegfallen (z. B. `M2_1, SATA_4_7` entfallen).
  Speicherzustände sind Teil des Topologie-Fingerabdrucks.
- `extra_claims`: Claims pro Variante, die zu einer verankerten (gemeinsamen) Claim-Liste
  hinzukommen.
- Rechner tragen außerdem Gehäuse- und Stromversorgungsdaten: `chassis_type`, `form_factor`,
  `dimensions_mm`, `weight_kg`, `bays`, `power` (Netzteilleistung und -typ, Anschlüsse,
  GPU-Leistungsbudget), `psu_options`, GPU-Grenzen (`gpu.max_gpu_count`, Kartenlänge und
  -breite), `cpu_options`, `gpu_options` (iGPU und dediziert), `npu`, `ports`, `network`,
  `management`, `tpm`, `raid`.
- `field_states`: Ein Feld ohne Wert sagt, warum: `none` (offiziell nicht vorhanden, z. B. keine
  NPU), `not_stated` (der Hersteller sagt nichts dazu) oder `unknown`.

## Abgeleitete Werte

Manche Werte folgen aus der offiziellen Spezifikation eines Bauteils, das das Dokument nennt,
nicht aus dem Dokument des Rechners selbst. Sie sind nur in diesen abgesicherten Fällen erlaubt,
jeweils als Claim, der die Spezifikation des Bauteils zitiert und den Schritt in `note` erklärt:

- Sockel und Speicherkanäle pro CPU aus der angegebenen CPU-Familie;
- die maximale PCIe-Generation der direkt an der CPU angebundenen x16-Slots aus der CPU-Familie;
- ECC-Unterstützung aus dem angegebenen Chipsatz oder aus registrierten Modultypen
  (RDIMM / LRDIMM);
- eine CPU bei Familien, die es nur als Single-Socket-Prozessoren gibt;
- der Formfaktor aus der Modellbenennung eines Herstellers, sofern der Hersteller sie definiert.

Sonst wird nichts abgeleitet: Elektrische Lanes kommen nie aus der physischen Slotgröße, die
Verdrahtung eines Boards nie aus der Lane-Anzahl einer CPU.

## Archiv

Der Sammler hält `archive/<sha256>/original.<ext>` + `pages.json` (Text pro physischer Seite)
auf seinem eigenen Rechner. Herstellerdokumente werden nicht weiterverbreitet (Urheberrecht;
Datensätze enthalten nur kurze Zitate und verlinken die Hersteller-URL). Das öffentliche Repo
enthält stattdessen **Prüfstempel**: `data/evidence/<sha256>.json` =
`{sha256, url, verified_at, quotes: ["<page>:<hash>"]}` (Hash = sha256 des normalisierten
Zitats). `StampArchive` prüft Claims dagegen: Ein gestempeltes Zitat gilt als geprüft; ein
ungestempeltes oder geändertes Zitat wird als ungeprüft („Prüfung ausstehend“) angezeigt, bis
der Sammler es stempelt — nie als quellenbelegt.

## Review

Der Sammler schreibt Entwürfe. Der Maintainer prüft sie Feld für Feld in einem privaten Editor:
Jedes Pflichtfeld wird übernommen, korrigiert oder als *keine* / *nicht angegeben* / *unbekannt*
markiert. Ist über jedes Pflichtfeld entschieden, wird der Datensatz freigegeben und landet in
`data/products/approved/`. Bei der Freigabe gilt:

- Ein Claim aus dem Entwurf, der übereinstimmt und dessen Zitat auf der archivierten Seite
  gefunden wird, wird `human_verified`; ein Claim, dessen Zitat nicht gefunden wird, wird
  `rejected`;
- ein LLM-Claim bleibt, wie er ist; die menschliche Prüfung kommt als eigener `manual`-Claim mit
  `human_verified` auf demselben Nachweis hinzu;
- ein korrigierter Wert bekommt einen eigenen `manual`-Claim.

Der Sammler überspringt freigegebene Modelle von da an; öffnet man eines im Editor wieder, kehrt
es in den Entwurfsablauf zurück. Ein Hersteller kann auch eingefroren werden: Der Sammler lässt
dann alle seine Entwürfe unangetastet.

## Veröffentlichung

```
privater Sammler                           dieses Repo (GitHub)
────────────────                           ────────────────────
Herstellerdokumente (Archiv)               data/products  (geprüfte Datensätze)
Review-Editor ────────── freigegeben ────► data/products/approved
regelbasierte Extraktion ── Entwürfe ────► data/drafts    (gekennzeichnete Auto-Entwürfe)
Zitatprüfung ────────────── Stempel ─────► data/evidence  (Hashes, kein Dokumenttext)
                                           Pull Requests / Issues von allen
                                              │  CI: scripts/build-site.sh
                                              ▼  (Tests, Validierung, Export, Parität, Smoke)
                                           main ──► GitHub Pages: catalog.json + statische UI
```

- `catalog.json` = verlustfreie Datensätze + `derived` (effektive Slot-Links pro Topologie,
  Nachweisstufen, Voraussetzungen, wegfallende Laufwerksanschlüsse, Generationsgrenzen der
  CPU-Familien, Engine-Eingaben) + `presets` (Ergebnisse der Python-Engine für Standardabfragen).
  Claims werden über eine Feld-Allowlist veröffentlicht: keine internen Notizen, Namen von
  Prüfern geschwärzt.
- Der Browser implementiert die Nachweisauflösung nicht neu: `site/engine.js` zählt Slots auf
  den `derived`-Daten. Das Paritäts-Gate (`site/test/parity-test.js`) verlangt, dass die
  Browser-Engine die Python-Engine Zeile für Zeile reproduziert (6 Presets + ein Raster aus
  288 Abfragen), bevor eine Seite veröffentlicht wird.
- Eine fehlgeschlagene Prüfung veröffentlicht nichts; die vorherige Seite bleibt online.
- Für die Veröffentlichung gibt es keine Abdeckungsschwelle: Die Seite ist als Beta markiert, die
  Abdeckung je Hersteller ist offen sichtbar (`hwdb coverage`).
