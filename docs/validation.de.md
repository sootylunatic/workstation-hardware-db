[English](validation.md) · **Deutsch** · [Magyar](validation.hu.md)

# Validierungsregeln und Testmatrix

## Claim- / Feldstatus

- `source_supported` verlangt Quelle + wörtliches Zitat; das Zitat muss auf der angegebenen
  physischen Seite des archivierten Dokuments gefunden werden. Nicht gefunden → Claim
  `rejected`. Dokument nicht archiviert → `unverified`.
- `human_verified` verlangt `reviewed_by`; die Methode `llm` kann nie human_verified sein. Eine
  menschliche Bestätigung eines LLM-Claims ist ein eigener `manual`-Claim auf demselben Nachweis.
- Ein abgeleiteter Claim (CPU-Familie, Chipsatz, Modultyp, Modellbenennung; siehe Architektur)
  zitiert die Spezifikation, aus der er stammt, und erklärt den Schritt in `note`; er ist nie
  stärker als diese Quelle.
- Ein Feld ohne Wert kann einen `field_states`-Eintrag tragen: `none`, `not_stated` oder
  `unknown`. Der Maintainer setzt diese im Review-Editor, zusammen mit einem
  `human_verified`-Claim mit dem Wert `null`, der die Entscheidung festhält. Ein Entwurf darf
  `none` nur mit einem zitierten Claim (Wert `null`) tragen: eine abgeschlossene Slot-Liste ohne
  Kartensteckplatz oder ein Gleichspannungseingang statt eines Netzteils.
- Was ein Produkt nicht haben kann, ist „nicht zutreffend“ und nicht fehlend: der Sockel einer
  verlöteten CPU, der Chipsatz eines SoC, die DIMM-Steckplätze von LPDDR-Speicher und belegte
  `none`-Einträge. Ein leeres Feld allein ist dafür nie ein Beleg.
- Feldstatus aus dem kanonischen Wert V: null → `unknown`; human_verified-Claim für V →
  `human_verified` (abweichende Claims bleiben erhalten und werden markiert); jeder geprüfte
  Claim ≠ V → `conflicting`; source_supported-Claim für V → `source_supported`; sonst
  `unverified`.
- Der Nachweis filtert Suchergebnisse **nicht** (Projektentscheidung): Jedes Ergebnis trägt
  eine Nachweisstufe = die schwächste seiner gezählten Werte und seiner Topologie
  (`human_verified` > `source_supported` > `unverified`). `--min-evidence` filtert.
- Der Wert eines Topologie-Claims ist der Topologie-Fingerabdruck (sha256 aus Slots,
  effektiven Lanes/Generationen, Steckverbinder, Riser, CPU-Anbindung, Uplinks,
  Voraussetzungen, Tradeoffs, Sockelanzahl). Jede Änderung nach der Freigabe -> `conflicting`
  -> Nachweis fällt auf `unverified`.
- `source_supported` verlangt eine physische Seitenzahl.

## Suchgruppen

`match` (keine Voraussetzungen) / `conditional` (gelistete Voraussetzungen: 2. CPU — auch
aus `cpu_index` abgeleitet —, Riser, Kabel, Jumper/BIOS, Adapter) / `unknown` (Werte fehlen)
/ `no`. CPU-Familien (`cpu_support[].pcie_gen`) fügen einen Hinweis hinzu, wenn eine ältere
Familie die Generation begrenzt; liegt jede gelistete Familie unter der geforderten
Generation, ist das Ergebnis `no`. Modi: strikte Lanes, bandbreitenäquivalent, nur direkt an
der CPU (Schalter). Bandbreite: GT/s × Kodierung / 8 pro Lane (Gen4 x16 = Gen5 x8 ≈ 31,51 GB/s).

## Testmatrix

| Fall | Status | Test |
|---|---|---|
| Physisch x16, elektrisch x8 | ✅ | `test_physical_x16_electrical_x8_excluded` |
| 2 × Gen5 x8 | ✅ | `test_two_gen5_x8_strict_no_bandwidth_yes` |
| 2 × Gen4 x16 in getrennten Topologien | ✅ | `test_x16_in_separate_topologies_not_simultaneous` |
| Gen3 x16 + Gen4 x16 | ✅ | `test_gen3_plus_gen4_fails` |
| Slot braucht 2. CPU | ✅ | `test_slot_needs_second_cpu_is_conditional`, `test_slot_on_second_cpu_needs_cpu_even_if_topology_omits_it` |
| Optionaler Riser, unbekannte Verdrahtung | ✅ | `test_optional_riser_unknown_wiring_is_unverified` |
| Switch-Ports, geteilter Uplink | ✅ | `test_switch_ports_share_uplink_and_direct_only_excludes` |
| M.2 deaktiviert Slot | ✅ | `test_m2_population_disables_slot` |
| Zwei Revisionen | ✅ | `test_revisions_are_not_merged` |
| 16 DIMM / 8 Kanäle | ✅ | `test_dimm_slots_and_channels_stay_separate` |
| CPU-Familie begrenzt PCIe-Generation | ✅ | `test_older_cpu_family_noted`, `test_all_cpu_families_too_old_means_no`, `test_live_gen3_control_never_matches_gen4` |
| Freigabe an Inhalt gebunden | ✅ | `test_enabling_slot_after_approval_invalidates_it`, `test_any_relevant_change_invalidates_approval` |
| CPU-Hersteller-Bandbreite getrennt | ⏳ | CPU-Familientabelle zurückgestellt (bewusst einfach gehalten) |
| Fehlende elektrische Lanes | ✅ | `test_missing_electrical_lanes_excluded_by_strict` |
| Widersprüchliche Dokumente | ✅ | `test_conflicting_sources_go_to_review`, `test_human_verification_resolves_conflict_but_keeps_record` |
| Vom LLM erfundenes Zitat | ✅ | `test_fabricated_quote_is_rejected` |
| Von einem Menschen bestätigter LLM-Claim | ✅ | Tests des Review-Editors (privates Repository): Der LLM-Claim bleibt, ein manueller Claim mit dem Status manuell geprüft kommt hinzu |
| Prompt-Injection im Dokument | ⏳ P4 | Fixture-Seite enthält eine; LLM-Adapter nicht gebaut |
| 429 / Retry-After, Neustart, gleiches PDF unter zwei URLs, SSRF inkl. Redirect + DNS-Rebinding | ✅ | Tests des Sammlers (privates Repository) |
| Liste / Facetten / Export identisch | ⏳ P2 | einziger Einstiegspunkt `search()` vorhanden |
| Backup / Wiederherstellung | ✅ | Datensätze in git; Backups des Sammlers mit einem Wiederherstellungstest nach jedem Lauf (privates Repository) |

Mutationsprüfung (2026-11-30): Ignoriert man Topologie-Overrides oder akzeptiert man
ungeprüfte Werte, schlagen jeweils die zugehörigen Tests fehl.
