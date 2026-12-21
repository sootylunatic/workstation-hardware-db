[English](validation.md) · [Deutsch](validation.de.md) · **Magyar**

# Validálási szabályok és tesztmátrix

## Claim- / mezőstátusz

- A `source_supported` forrást + szó szerinti idézetet követel; az idézetnek szerepelnie kell
  az archivált dokumentum megadott fizikai oldalán. Ha nincs meg → a claim `rejected`. Ha a
  dokumentum nincs archiválva → `unverified`.
- A `human_verified` `reviewed_by` mezőt követel; `llm` módszerű claim soha nem lehet
  human_verified. Egy LLM-claim emberi megerősítése külön `manual` claim ugyanarra a
  bizonyítékra.
- A származtatott claim (CPU-család, lapkakészlet, modultípus, modellelnevezés; lásd az
  architektúrát) hivatkozik arra a specifikációra, amelyből származik, és a `note` mezőben
  elmagyarázza a lépést; soha nem erősebb ennél a forrásnál.
- Az érték nélküli mezőnek lehet `field_states` bejegyzése: `none`, `not_stated` vagy
  `unknown`. Ezeket a karbantartó állítja be az ellenőrző szerkesztőben, egy `null` értékű
  `human_verified` claimmel együtt, amely rögzíti a döntést. Vázlatban `none` csak idézett
  (`null` értékű) claimmel állhat: kártyahely nélküli, zárt bővítőhely-lista, vagy tápegység
  helyett egyenáramú bemenet.
- Ami egy terméknél nem létezhet, az „nem értelmezhető”, nem pedig hiányzó: a forrasztott CPU
  foglalata, a SoC chipsete, az LPDDR memória DIMM-helye és az igazolt `none` állapotok. Egy üres
  mező önmagában ezt sosem bizonyítja.
- Mezőstátusz a V kanonikus értékből: null → `unknown`; human_verified claim V-re →
  `human_verified` (az eltérő claimek megmaradnak, jelölve); bármely ellenőrzött claim ≠ V →
  `conflicting`; source_supported claim V-re → `source_supported`; egyébként `unverified`.
- A bizonyíték **nem** szűri a keresési találatokat (projektdöntés): minden találat kap egy
  bizonyítékszintet = a megszámolt értékei és a topológiája közül a leggyengébb
  (`human_verified` > `source_supported` > `unverified`). A `--min-evidence` szűr.
- Egy topológia-claim értéke a topológia ujjlenyomata (sha256 a slotokból, tényleges
  sávszámokból/generációkból, csatlakozóból, riserből, CPU-bekötésből, uplinkekből,
  feltételekből, tradeoffokból, foglalatszámból). Jóváhagyás utáni bármely változás →
  `conflicting` → a bizonyíték `unverified`-re esik vissza.
- A `source_supported` fizikai oldalszámot követel.

## Találati csoportok

`match` (nincs feltétel) / `conditional` (felsorolt feltételek: 2. CPU — a `cpu_index`-ből is
levezetve —, riser, kábel, jumper/BIOS, adapter) / `unknown` (hiányzó értékek) / `no`. A
CPU-családok (`cpu_support[].pcie_gen`) megjegyzést adnak, ha egy régebbi család korlátozza a
generációt; ha minden felsorolt család a kért generáció alatt van, a találat `no`. Módok:
szigorú sávszám, sávszélesség-egyenértékű, csak közvetlenül CPU-ra kötött (kapcsoló).
Sávszélesség: GT/s × kódolás / 8 sávonként (Gen4 x16 = Gen5 x8 ≈ 31,51 GB/s).

## Tesztmátrix

| Eset | Állapot | Teszt |
|---|---|---|
| Fizikai x16, elektromos x8 | ✅ | `test_physical_x16_electrical_x8_excluded` |
| 2 × Gen5 x8 | ✅ | `test_two_gen5_x8_strict_no_bandwidth_yes` |
| 2 × Gen4 x16 külön topológiákban | ✅ | `test_x16_in_separate_topologies_not_simultaneous` |
| Gen3 x16 + Gen4 x16 | ✅ | `test_gen3_plus_gen4_fails` |
| A slothoz 2. CPU kell | ✅ | `test_slot_needs_second_cpu_is_conditional`, `test_slot_on_second_cpu_needs_cpu_even_if_topology_omits_it` |
| Opcionális riser, ismeretlen bekötés | ✅ | `test_optional_riser_unknown_wiring_is_unverified` |
| Switch-portok, közös uplink | ✅ | `test_switch_ports_share_uplink_and_direct_only_excludes` |
| Az M.2 letilt egy slotot | ✅ | `test_m2_population_disables_slot` |
| Két revízió | ✅ | `test_revisions_are_not_merged` |
| 16 DIMM / 8 csatorna | ✅ | `test_dimm_slots_and_channels_stay_separate` |
| A CPU-család korlátozza a PCIe-generációt | ✅ | `test_older_cpu_family_noted`, `test_all_cpu_families_too_old_means_no`, `test_live_gen3_control_never_matches_gen4` |
| A jóváhagyás a tartalomhoz kötött | ✅ | `test_enabling_slot_after_approval_invalidates_it`, `test_any_relevant_change_invalidates_approval` |
| CPU-gyártói sávszélesség külön | ⏳ | CPU-családtáblázat elhalasztva (az egyszerűség kedvéért) |
| Hiányzó elektromos sávszám | ✅ | `test_missing_electrical_lanes_excluded_by_strict` |
| Ellentmondó dokumentumok | ✅ | `test_conflicting_sources_go_to_review`, `test_human_verification_resolves_conflict_but_keeps_record` |
| LLM által kitalált idézet | ✅ | `test_fabricated_quote_is_rejected` |
| Ember által megerősített LLM-claim | ✅ | az ellenőrző szerkesztő tesztjei (privát repó): az LLM-claim megmarad, mellé egy kézi, ember által ellenőrzött claim kerül |
| Prompt injection a dokumentumban | ⏳ P4 | a fixture-oldal tartalmaz egyet; LLM-adapter nem készült |
| 429 / Retry-After, újraindítás, ugyanaz a PDF két URL-en, SSRF átirányítással + DNS rebindinggel | ✅ | a gyűjtő tesztjei (privát repó) |
| Lista / szűrők / export azonos | ⏳ P2 | az egyetlen `search()` belépési pont megvan |
| Mentés / visszaállítás | ✅ | rekordok gitben; a gyűjtő mentései minden futás után visszaállítási teszttel (privát repó) |

Mutációs ellenőrzés (2026-11-30): ha a topológia-felülírásokat figyelmen kívül hagyjuk, vagy
elfogadjuk a nem ellenőrzött értékeket, a megfelelő tesztek elbuknak.
