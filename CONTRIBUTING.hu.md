[English](CONTRIBUTING.md) · [Deutsch](CONTRIBUTING.de.md) · **Magyar**

# Hozzájárulás

Ez az adatbázis hivatalos gyártói dokumentumok alapján írja le a munkaállomásokat, szervereket,
alaplapokat, valamint az irodai, otthoni és edge PC-ket. A legnehezebb kérdése: **hány GPU kap
valódi, egyidejű PCIe-kapcsolatot ezen a gépen, és milyen feltételekkel?** A pontosság
fontosabb a mennyiségnél.

## Szabályok

1. **Csak hivatalos gyártói forrás**: kézikönyv, adatlap, QuickSpecs, PSREF, szerviz- és
   karbantartási útmutató, gyártói specifikációs oldal. Fórum, webshop és teszt nem forrás. Egy
   árösszehasonlító oldal segíthet *megtalálni* a hivatalos dokumentumot, de soha nem forrás.
2. **Minden értékhez kell egy claim** *szó szerinti* idézettel és a PDF *fizikai* oldalszámával:
   ```yaml
   - field: slots.SLOT3.electrical_lanes_max
     value: 16
     status: source_supported
     method: manual
     source: manual          # a rekord `sources` listájának egyik azonosítója
     page: 37                # fizikai PDF-oldal (nem a nyomtatott oldalszám)
     quote: "SLOT3 PCIe 4.0 x16"
   ```
3. **Ami ismeretlen, az `null` marad.** Fizikai slotméretből soha ne következtess elektromos
   sávszámra, a CPU sávszámából pedig az alaplap bekötésére. Származtatott érték csak a
   [docs/architecture.hu.md](docs/architecture.hu.md#származtatott-értékek) védett eseteiben
   megengedett, mindegyik hivatkozik arra a specifikációra, amelyből származik.
4. **Segített egy AI-eszköz?** Az ilyen claimeket jelöld `method: llm` értékkel, ugyanúgy szó
   szerinti idézettel és oldalszámmal, mint bármely más claimet, `source_supported` státusszal.
   Soha ne `human_verified`: az a karbantartó lépése.
5. A rekordok helye: `data/products/<gyártó>/<id>.yaml` (ellenőrzött), `data/products/approved/`
   (a karbantartó hagyta jóvá az ellenőrző szerkesztőben) és `data/drafts/` (automatikus
   vázlatok). Vázlatot helyben javíts. Jóváhagyott rekord javításához nyiss issue-t vagy pull
   requestet; a karbantartó átvezeti a változást az ellenőrző szerkesztőbe, mert ezt a mappát
   onnan írjuk. Az ellenőrzött vagy jóváhagyott példány mindig elsőbbséget élvez az azonos
   azonosítójú vázlattal szemben.
6. Az adat licence CC BY 4.0 ([data/LICENSE.hu.md](data/LICENSE.hu.md)), a kódé MIT
   ([LICENSE](LICENSE)); a hozzájárulásod ugyanezekkel a feltételekkel kerül be.

## Mi történik a pull requesteddel

A CI ellenőrzi a sémát és a topológiaszabályokat, és lefuttatja a teszteket. Az idézeteket a
karbantartó gyűjtője ellenőrzi az archivált gyártói dokumentumon (a dokumentumokat itt nem
tesszük közzé); addig az új idézet *ellenőrzésre vár* címkét kap, nem forrással alátámasztottat.

Magyar pull request sablon: létrehozáskor fűzd a compare URL végére: `?template=hu.md`.

Hibás értéket találtál, de nem akarsz YAML-t szerkeszteni? Nyiss egy **„Hibás adat”** issue-t.
