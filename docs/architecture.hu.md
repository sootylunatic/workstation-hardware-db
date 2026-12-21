[English](architecture.md) · [Deutsch](architecture.de.md) · **Magyar**

# Architektúra

**Data-as-code**: termékenként egy YAML-fájl, Pydantic-validálással; a git adja a történetet,
a diffet, a review-t és a mentést. A bizonyíték az értékkel együtt utazik (`claims:` minden
változaton belül). Az automatika javasol (vázlatok), ember hagy jóvá (ellenőrzött rekordok).

Három szint, egymástól elválasztva: a **modell** (egy termékvonal egy tagja, egy rekord), a
**hardverváltozatai** (alaplap-revízió, ház vagy OEM cikkszám, amely megváltoztatja a hardvert,
mindegyik egy `variants[]` bejegyzés) és a **gyári konfigurációk** (a vele árult CPU-, memória-,
GPU- és tápegység-opciók, egy változaton belül opcióként felsorolva, soha nem külön hardverként).

## Modulok (`src/hwdb/`)

- `schema.py` – rekordmodell. Termék → változatok (revízió / OEM cikkszám) →
  slotok, topológiák, memória, claimek.
- `paths.py` – claimek mezőútvonalai (`slots.PCIE1.electrical_lanes_max`, `topologies.default`, …).
- `evidence.py` – archívumszerkezet és idézetellenőrzés (normalizált részszöveg a megadott oldalon).
- `resolve.py` – a claim tényleges státusza és mezőnkénti státusz.
- `validate.py` – szerkezeti invariánsok.
- `topology.py` – keresőmotor; a `search()` az egyetlen belépési pont a listához, szűrőkhöz és
  exporthoz.
- `catalog.py`, `cli.py`.
- `export.py` – nyilvános `catalog.json` (rekordok, a motor `derived` bemenetei, presetek,
  egyezésvizsgálati rács).
- `stamps.py` – ellenőrzési bélyegek, amelyeket a gyűjtőgép ír a saját dokumentumarchívumából.
- `coverage.py` – gyártónkénti rekordszám és mezőlefedettség a gyártónkénti célhoz mérve.
- `applicability.py` – mely mezők nem létezhetnek igazoltan egy terméknél (nem számítanak hiányzónak).
- `gpurows.py` – a GPU-opciók listáiból kiszűri azokat a sorokat, amelyek nem GPU-k.
- A gyűjtő (gyártói adapterek, letöltő, kiolvasó, feladatsor) és az ellenőrző szerkesztő privát
  szerveren fut, és nem része ennek a repónak. A kimenetük a `data/drafts/`, a
  `data/products/approved/` és a `data/evidence/`.

## PCIe-modell

- **Slot**: fizikai szélesség, csatlakozó, maximális generáció, maximális elektromos sávszám,
  upstream típus.
- **Topológia**: egy konfiguráció, amelynek kapcsolatai *egyszerre* működnek. Felsorolja az
  aktív slotokat az ott érvényes sávszámmal/generációval (elhagyva = a slot maximuma; explicit
  `null` = ismeretlen), opcionálisan az uplink-láncot (CPU root port → switch …), a
  `requirements` feltételeket (2. CPU, riser, BIOS, egyéb: ezek *feltételessé* teszik a
  találatot) és a `tradeoffs` listát (tájékoztató, pl. „M.2_2 letiltva”).
- Egy topológia csak akkor számít dokumentáltnak, ha a `topologies.<name>: true` claim
  ellenőrzött.
- Azokat a slotokat, amelyek egyik topológiában sem szerepelnek, soha nem számoljuk.

## Rekordformátum (rövidítve)

```yaml
id: vendor-model                 # = fájlnév
manufacturer: vendor
canonical_model: MODEL
category: motherboard            # termékvonal: workstation | server | motherboard | office_pc | consumer_pc | edge_pc | barebone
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

## Platform, memória, háttértár (változatonként)

- `socket`, `cpu_socket_count`, `chipset` (SoC-alaplapoknál a nyomtatott „System on Chip”),
  `cpu_support[]` (család, `pcie_gen`, `min_bios`). Ha a felsorolt családok PCIe-generációja
  eltér, a találat CPU-megjegyzést kap (`pcie_gen_depends_on_cpu`).
- `memory`: DDR-típus, ECC, modultípusok, DIMM-foglalatok, CPU-nkénti csatornák (külön
  tartva), teljes maximum; `memory.configs[]` = maximális kapacitás/sebesség dokumentált
  összeállításonként (modultípus, CPU-család, DPC).
- `storage[]`: M.2 / U.2 / SATA / SAS / OCuLink / SlimSAS / MCIO / Mini-SAS HD a nyomtatott
  címkével, darabszámmal, protokollokkal, PCIe-generációval/sávszámmal, formátumokkal,
  vezérlővel. Minden topológia felsorolhat `storage` állapotokat, így a találat megmutatja,
  mely csatlakozók nem használhatók az adott konfigurációban (pl. nem használható:
  `M2_1, SATA_4_7`). A háttértár-állapotok a topológia ujjlenyomatának részei.
- `extra_claims`: változatonkénti claimek egy horgonyzott (közös) claimlista kiegészítésére.
- A gépek ház- és tápadatokat is tartalmaznak: `chassis_type`, `form_factor`, `dimensions_mm`,
  `weight_kg`, `bays`, `power` (a tápegység teljesítménye és típusa, csatlakozók, a GPU-k
  energiakerete), `psu_options`, GPU-korlátok (`gpu.max_gpu_count`, kártyahossz és -szélesség),
  `cpu_options`, `gpu_options` (iGPU és dedikált), `npu`, `ports`, `network`, `management`,
  `tpm`, `raid`.
- `field_states`: az érték nélküli mező megmondja, miért nincs értéke: `none` (hivatalosan
  hiányzik, pl. nincs NPU), `not_stated` (a gyártó nem nyilatkozik róla) vagy `unknown`.

## Származtatott értékek

Néhány érték nem magából a gép dokumentumából, hanem egy, a dokumentumban megnevezett alkatrész
hivatalos specifikációjából következik. Ezek csak az alábbi védett esetekben megengedettek,
mindegyik claimként, amely az alkatrész specifikációjára hivatkozik, és a `note` mezőben
elmagyarázza a lépést:

- foglalat és CPU-nkénti memóriacsatornák a megadott CPU-családból;
- a CPU-ra kötött x16-os slotok maximális PCIe-generációja a CPU-családból;
- ECC-támogatás a megadott lapkakészletből vagy regisztrált modultípusokból (RDIMM / LRDIMM);
- egy CPU azoknál a családoknál, amelyek csak egyfoglalatos kivitelben léteznek;
- formátum a gyártó modellelnevezéséből, ahol a gyártó ezt meghatározza.

Semmi mást nem származtatunk: az elektromos sávszám soha nem a fizikai slotméretből, az alaplap
bekötése pedig soha nem a CPU sávszámából következik.

## Archívum

A gyűjtő a saját gépén tárolja az `archive/<sha256>/original.<ext>` + `pages.json` (fizikai
oldalankénti szöveg) fájlokat. A gyártói dokumentumokat nem tesszük közzé (szerzői jog; a
rekordok csak rövid idézeteket tartalmaznak, és a gyártói URL-re linkelnek). A nyilvános repó
helyettük **ellenőrzési bélyegeket** tartalmaz: `data/evidence/<sha256>.json` =
`{sha256, url, verified_at, quotes: ["<page>:<hash>"]}` (hash = a normalizált idézet sha256-ja).
A `StampArchive` ezekkel ellenőrzi a claimeket: a lebélyegzett idézet ellenőrzöttnek számít; a
bélyeg nélküli vagy megváltozott idézet nem ellenőrzöttként („ellenőrzésre vár”) jelenik meg,
amíg a gyűjtő le nem bélyegzi — forrással alátámasztottként soha.

## Ellenőrzés

A gyűjtő vázlatokat ír. A karbantartó egy privát szerkesztőben mezőről mezőre átnézi őket:
minden kötelező mezőt elfogad, kijavít, vagy *nincs* / *nincs megadva* / *ismeretlen*
jelöléssel lát el. Ha minden kötelező mezőről döntött, a rekord jóváhagyott lesz, és a
`data/products/approved/` alá kerül. Jóváhagyáskor:

- az a vázlat-claim, amely egyezik, és amelynek idézete megvan az archivált oldalon,
  `human_verified` lesz; az a claim, amelynek idézete nincs meg, `rejected`;
- az LLM-claim változatlan marad; az emberi ellenőrzés külön `manual`, `human_verified`
  claimként kerül be ugyanarra a bizonyítékra;
- a kijavított érték saját `manual` claimet kap.

A gyűjtő ettől kezdve kihagyja a jóváhagyott modelleket; ha egyet újra megnyitnak a
szerkesztőben, az visszakerül a vázlatok folyamatába. Egy gyártó be is fagyasztható: ilyenkor a
gyűjtő egyik vázlatához sem nyúl.

## Közzététel

```
privát gyűjtő                              ez a repó (GitHub)
─────────────                              ──────────────────
gyártói dokumentumok (archívum)            data/products  (ellenőrzött rekordok)
ellenőrző szerkesztő ──── jóváhagyott ───► data/products/approved
szabályalapú kiolvasás ── vázlatok ──────► data/drafts    (megjelölt automatikus vázlatok)
idézetellenőrzés ──────── bélyegek ──────► data/evidence  (hash-ek, dokumentumszöveg nélkül)
                                           pull requestek / issue-k bárkitől
                                              │  CI: scripts/build-site.sh
                                              ▼  (tesztek, validálás, export, egyezés, smoke)
                                           main ──► GitHub Pages: catalog.json + statikus UI
```

- `catalog.json` = veszteségmentes rekordok + `derived` (topológiánkénti tényleges
  slotkapcsolatok, bizonyítékszintek, feltételek, nem használható háttértár-csatlakozók,
  CPU-családok generációs korlátai, a motor bemenetei) + `presets` (a Python-motor eredményei a
  szabványos lekérdezésekre). A claimek mező-engedélylistán keresztül kerülnek ki: belső
  megjegyzések nélkül, az ellenőrzők nevei kitakarva.
- A böngésző nem implementálja újra a bizonyítékok feloldását: a `site/engine.js` a `derived`
  adatokon számolja a slotokat. Az egyezésvizsgálat (`site/test/parity-test.js`) megköveteli,
  hogy a böngészős motor sorról sorra ugyanazt adja, mint a Python-motor (6 preset + 288
  lekérdezésből álló rács), mielőtt az oldal kikerül.
- Sikertelen ellenőrzés esetén semmi nem kerül ki; az előző oldal online marad.
- A közzétételnek nincs lefedettségi küszöbe: az oldal béta jelölést visel, a gyártónkénti
  lefedettség pedig nyilvánosan látható (`hwdb coverage`).
