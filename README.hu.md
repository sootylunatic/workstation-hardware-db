[English](README.md) · [Deutsch](README.de.md) · **Magyar**

# workstation-hardware-db

Nyílt, folyamatosan bővülő **kereső munkaállomásokhoz, szerverekhez, alaplapokhoz, valamint
irodai, otthoni és edge PC-khez**: a jelenlegi modellekhez és a régebbiekhez is, amelyekről már
alig találni valamit.

> **Béta.** Az adatbázis még bővül, a legtöbb rekord automatikus vázlat: vásárlás előtt nézd meg a
> hivatkozott forrást.

<p align="center">
  <b>Keresés:</b> <a href="https://sootylunatic.github.io/workstation-hardware-db/">https://sootylunatic.github.io/workstation-hardware-db/</a> (English, Deutsch, Magyar)
  <br><br>
  <a href="https://sootylunatic.github.io/workstation-hardware-db/"><img src="docs/img/site.png" alt="A keresőoldal: PCIe-keresés gyorskeresésekkel és szűrőkkel" width="900"></a>
</p>

## Lefedettség

Folyamatosan bővül. Jelenleg gyűjtött gyártók: Dell, HP, HPE, Lenovo, Fujitsu, Supermicro, ASUS,
GIGABYTE, ASRock Rack, MSI és TYAN. A kategória a gyártó termékvonalát követi: munkaállomás,
szerver, alaplap, irodai PC (`office_pc`), otthoni / gamer PC (`consumer_pc`) és edge PC. A
rackes munkaállomás munkaállomás marad; a fizikai alakot a ház és a formátum adja meg. Az
aktuális számokat az oldal mutatja. Hiányzik egy gép? Nyiss egy **„Új termék”** issue-t.

<!-- coverage:start -->
Állapot: 2026-12-21.

| Gyártó | Rekord | Lefedettség | Kitöltöttség | Ellenőrizve |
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

*Lefedettség*: részletes rekordok a gyártónkénti 50 darabos célhoz mérve. *Kitöltöttség*: a mezőcsoportok (PCIe, memória, CPU, chipset, tárolók; rendszereknél a ház és a tápellátás is) hányadát igazolja a dokumentumban megtalált idézet vagy emberi ellenőrzés; ami egy terméknél eleve nem létezhet (pl. foglalat forrasztott CPU-nál), az nem számít bele. *Ellenőrizve*: a karbantartó által mezőnként ellenőrzött rekordok; a többi automatikus vázlat.
<!-- coverage:end -->

## Miért

Nincs olyan oldal, amely ezt mind aktívan gyűjtené. A gyártói konfigurátorok csak azt mutatják,
ami ma kapható. A régebbi gépek adatai szét vannak szórva kézikönyvekben, adatlapokban,
QuickSpecs- és PSREF-lapokon és szervizútmutatókban. A használtpiacokon csak modellnévre lehet
keresni, vagyis már tudnod kell, *melyik* modellt akarod, mielőtt rákereshetnél.

Ez a projekt ezt a hiányt pótolja. Egy gyűjtő olvassa a hivatalos gyártói dokumentumokat és
folyamatosan új gépeket ad hozzá, egy karbantartó átnézi őket, és minden érték arra az oldalra
linkel, ahonnan származik.

## Mire használhatod

| Ezt szeretnéd … | Így |
|---|---|
| 4 GPU teljes PCIe 4.0 x16-tal, egyszerre | PCIe-szűrő: slotok, sávszám, generáció, csak CPU-ra kötött |
| Egy gyártó összes munkaállomását, a már nem gyártottakat is | gyártó- és kategóriaszűrő |
| 1 TB+ ECC memória, CPU-nként 8 csatorna, DDR5, RDIMM | memóriaszűrők: típus, modultípus, ECC, csatornák, DIMM-foglalatok, kapacitás, sebesség |
| Egy adott CPU-család, foglalat vagy CPU-szám | CPU-szűrők: család, generáció, modell, foglalat, CPU-szám |
| Hely a meghajtóknak és elég erős tápegység | háttértár-szűrők (M.2, SATA, U.2 … darabszám szerint) és minimális tápteljesítmény |
| GPU-, iGPU- vagy NPU-opció | GPU- / iGPU- / NPU-szűrők |
| Torony, kis házas (SFF), mini vagy rackes gép | ház- és formátumszűrők |
| Használt gépet az eBay-en, de az eBay-en nem lehet „4 db x16 slotos toronyra” keresni | itt megtalálod a megfelelő modelleket, aztán modellenként megnyitod a használtpiaci linkeket (eBay, Kleinanzeigen, willhaben, Hardverapró) |
| Beazonosítani egy hirdetést, amelyben csak cikkszám vagy OEM-szám szerepel | szöveges keresés modellre vagy cikkszámra |
| Két jelöltet egymás mellett összehasonlítani | összehasonlító nézet |
| Az újonnan megjelent gépeket | a gyűjtő hetente átnézi a gyártók dokumentumlistáit; az új modellek megjelölt vázlatként jelennek meg |

## Mire számíthatsz

- **Minden értéknek van forrása:** szó szerinti idézet és egy hivatalos gyártói dokumentum
  oldala, közvetlen linkkel a gyártói PDF adott oldalára.
- **Ami ismeretlen, az ismeretlen marad:** a hiányzó adat `null`, soha nem becsült. Egy mező azt
  is mondhatja, hogy *nincs* (hivatalosan hiányzik) vagy *nincs megadva* (a gyártó nem
  nyilatkozik róla). A hiányos adatú találatok külön, *lehetséges* jelöléssel jelennek meg.
- **A bizonyíték látható címke:** `nem ellenőrzött` (pl. automatikus vázlatok) <
  `forrással alátámasztott` (az idézetet kód ellenőrizte a dokumentumon) <
  `ember által ellenőrzött` (a karbantartó ellenőrizte).
- **A származtatott értékek megmondják, honnan valók:** néhány érték egy megnevezett alkatrész
  hivatalos specifikációjából következik, soha nem becslésből. Példák: egy megadott CPU-család
  foglalata és memóriacsatornái, egy megadott lapkakészlet ECC-támogatása. Az ilyen érték erre a
  specifikációra hivatkozik, és megjegyzést kap.
- **A mesterséges intelligencia segítségével készült bejegyzések jelölve vannak:** azok az
  értékek, amelyek megtalálásában nyelvi modell segített, megtartják az `llm` módszert és a szó
  szerinti idézetet. Ezek maguk soha nem lesznek `ember által ellenőrzött` állapotúak. Ha a
  karbantartó megerősít egyet, ugyanarra a bizonyítékra egy külön, ember által ellenőrzött
  bejegyzés kerül be.
- **A PCIe-t elektromosan, konfigurációnként számoljuk:** az x8-ként bekötött x16-os csatlakozó
  x8-nak számít. A megosztott sávok, a második CPU-hoz kötött slotok, a riserek és a letiltott
  M.2 csatlakozók feltételként jelennek meg.

## Adat

| Útvonal | Tartalom |
|---|---|
| `data/products/<gyártó>/<id>.yaml` | kézzel írt, ellenőrzött rekordok |
| `data/products/approved/<gyártó>/<id>.yaml` | rekordok, amelyeket a karbantartó mezőről mezőre hagyott jóvá az ellenőrző szerkesztőben |
| `data/drafts/<gyártó>/<id>.yaml` | a gyűjtő automatikus vázlatai (megjelölve) |
| `data/evidence/<sha256>.json` | ellenőrzési bélyegek: melyik idézet melyik oldalon szerepelt a dokumentum melyik verziójában (csak hash) |

Az ellenőrzött vagy jóváhagyott rekord mindig elsőbbséget élvez az azonos azonosítójú
vázlattal szemben.

A gyűjtő privát szerveren fut, és csak hivatalos gyártói dokumentumokat tölt le. Magukat a
dokumentumokat itt **nem** tesszük közzé; a rekordok a gyártó saját URL-jére linkelnek. A `main`
ág minden változása újraépíti az oldalt, és új változat csak akkor kerül ki, ha a tesztek, a
validálás és az egyezésvizsgálat (böngészős kereső = Python-motor, sorról sorra) is átment.

## Hozzájárulás

Hibás érték? Nyiss egy **„Hibás adat”** issue-t, vagy javítsd a YAML-fájlt és küldj pull
requestet. Lásd [CONTRIBUTING.hu.md](CONTRIBUTING.hu.md). Csak hivatalos gyártói forrás, szó
szerinti idézettel és PDF-oldalszámmal, vagy más megfelelő hivatalos forrással.

## Helyi futtatás

Python 3.12 és Node 20 kell hozzá.

```sh
pip install -r requirements-core.lock
scripts/build-site.sh                       # tesztek, validálás, export, egyezésvizsgálat, smoke teszt -> build/site
cd build/site && python3 -m http.server     # nyisd meg: http://localhost:8000
```

Dokumentáció: [docs/architecture.hu.md](docs/architecture.hu.md) (modell, rekordformátum,
bizonyítékok, ellenőrzés, közzététel), [docs/validation.hu.md](docs/validation.hu.md)
(státuszszabályok és tesztmátrix).

## Licenc

Kód: [MIT](LICENSE). Adat: [CC BY 4.0](data/LICENSE.hu.md). Forrásmegjelölés:
„Adat: workstation-hardware-db (CC BY 4.0)”. A rövid gyártói idézetek forrásidézetek; a
terméknevek a tulajdonosaik védjegyei.
