**English** · [Deutsch](validation.de.md) · [Magyar](validation.hu.md)

# Validation rules and test matrix

## Claim / field status

- `source_supported` requires source + verbatim quote; the quote must be found on
  the stated physical page of the archived document. Not found → claim `rejected`.
  Document not archived → `unverified`.
- `human_verified` requires `reviewed_by`; method `llm` can never be human_verified. A human
  confirmation of an LLM claim is a separate `manual` claim on the same evidence.
- A derived claim (CPU family, chipset, module type, model naming; see architecture) cites the
  specification it comes from and explains the step in `note`; it is never stronger than that
  source.
- A field without a value may carry a `field_states` entry: `none`, `not_stated` or `unknown`.
  The maintainer sets these in the review editor, together with a `human_verified` claim with
  value `null` that records the decision. A draft may carry `none` only with a quoted claim
  (value `null`): a closed slot list without a card slot, or a DC input instead of a power supply.
- A field a product cannot have is "not applicable", not missing: the socket of a soldered CPU,
  the chipset of an SoC, the DIMM slots of LPDDR memory, and proven `none` states. An empty field
  alone never proves this.
- Field status from canonical value V: null → `unknown`; human_verified claim for V →
  `human_verified` (disagreeing claims kept, flagged); any verified claim ≠ V →
  `conflicting`; source_supported claim for V → `source_supported`; else `unverified`.
- Evidence does **not** gate search results (project decision): every result
  carries an evidence level = the weakest of its counted values and its topology
  (`human_verified` > `source_supported` > `unverified`). `--min-evidence` filters.
- A topology claim's value is the topology fingerprint (sha256 of slots, effective
  lanes/gen, connector, riser, CPU attachment, uplinks, requirements, tradeoffs, socket
  count). Any change after approval -> `conflicting` -> evidence drops to `unverified`.
- `source_supported` requires a physical page number.

## Search buckets

`match` (no requirements) / `conditional` (listed requirements: 2nd CPU — also derived
from `cpu_index` —, riser, cable, jumper/BIOS, adapter) / `unknown` (values missing) / `no`.
CPU families (`cpu_support[].pcie_gen`) add a note when an older family caps the
generation; if every listed family is below the required generation the result is `no`.
Modes: strict lanes, bandwidth-equivalent, direct-CPU-only (flag). Bandwidth:
GT/s × encoding / 8 per lane (Gen4 x16 = Gen5 x8 ≈ 31.51 GB/s).

## Test matrix

| Case | Status | Test |
|---|---|---|
| Physical x16, electrical x8 | ✅ | `test_physical_x16_electrical_x8_excluded` |
| 2 × Gen5 x8 | ✅ | `test_two_gen5_x8_strict_no_bandwidth_yes` |
| 2 × Gen4 x16 in separate topologies | ✅ | `test_x16_in_separate_topologies_not_simultaneous` |
| Gen3 x16 + Gen4 x16 | ✅ | `test_gen3_plus_gen4_fails` |
| Slot needs 2nd CPU | ✅ | `test_slot_needs_second_cpu_is_conditional`, `test_slot_on_second_cpu_needs_cpu_even_if_topology_omits_it` |
| Optional riser, unknown wiring | ✅ | `test_optional_riser_unknown_wiring_is_unverified` |
| Switch ports, shared uplink | ✅ | `test_switch_ports_share_uplink_and_direct_only_excludes` |
| M.2 disables slot | ✅ | `test_m2_population_disables_slot` |
| Two revisions | ✅ | `test_revisions_are_not_merged` |
| 16 DIMM / 8 channels | ✅ | `test_dimm_slots_and_channels_stay_separate` |
| CPU family caps PCIe gen | ✅ | `test_older_cpu_family_noted`, `test_all_cpu_families_too_old_means_no`, `test_live_gen3_control_never_matches_gen4` |
| Approval bound to content | ✅ | `test_enabling_slot_after_approval_invalidates_it`, `test_any_relevant_change_invalidates_approval` |
| CPU vendor bandwidth separate | ⏳ | CPU family table deferred (kept simple) |
| Missing electrical lanes | ✅ | `test_missing_electrical_lanes_excluded_by_strict` |
| Conflicting documents | ✅ | `test_conflicting_sources_go_to_review`, `test_human_verification_resolves_conflict_but_keeps_record` |
| LLM fabricated quote | ✅ | `test_fabricated_quote_is_rejected` |
| LLM claim confirmed by a human | ✅ | review editor tests (private repository): the LLM claim stays, a manual human-verified claim is added |
| Prompt injection in document | ⏳ P4 | fixture page contains one; LLM adapter not built |
| 429 / Retry-After, restart, same PDF two URLs, SSRF incl. redirect + DNS rebinding | ✅ | collector tests (private repository) |
| List / facet / export identical | ⏳ P2 | single `search()` entry point exists |
| Backup / restore | ✅ | records in git; collector backups with a restore test after every run (private repository) |

Mutation check (2026-11-30): ignoring topology overrides and accepting unverified
values each make the corresponding tests fail.
