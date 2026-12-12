[English](AGENTS.md) · [Deutsch](AGENTS.de.md) · **Magyar**

# Szabályok a repóhoz hozzájáruló AI-ágenseknek

- Soha ne találj ki termékadatot vagy forrást. Ismeretlen = `null`.
- Fizikai slotméretből ne következtess elektromos sávszámra, a CPU sávszámából pedig az
  alaplap bekötésére. Származtatott érték csak a docs/architecture.hu.md („Származtatott
  értékek”) védett eseteiben, hivatkozva arra a specifikációra, amelyből származik.
- Minden értékhez claim kell: szó szerinti idézet + egy hivatalos gyártói dokumentum
  (kézikönyv, adatlap, QuickSpecs, PSREF, szervizútmutató, gyártói specifikációs oldal) fizikai
  PDF-oldala. Fórum, webshop és teszt nem forrás.
- Az LLM kimenete vázlat: jelöld `method: llm` értékkel, szó szerinti idézettel és
  oldalszámmal, legfeljebb `source_supported` státusszal; soha ne `human_verified`.
- A `data/products/approved/` mappát ne szerkeszd: azt a karbantartó ellenőrző szerkesztője
  írja. Az ottani változtatásokat inkább issue-ban vagy a pull request leírásában javasold.
- Valós rekord a `data/products/<gyártó>/<id>.yaml` alá kerül, vagy javíts helyben egy vázlatot
  a `data/drafts/` alatt. Szintetikus fixture csak a `tests/` alá, `synthetic: true` jelöléssel
  (a betöltő élő adatként elutasítja).
- PR előtt futtasd a `scripts/build-site.sh`-t (vagy a `make test` és `make validate-public`
  parancsot).
- Nincs árkövetés és piactér-scraping; csak keresőlinkek.

Lásd [CONTRIBUTING.hu.md](CONTRIBUTING.hu.md).
