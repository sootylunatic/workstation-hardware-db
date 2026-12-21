**English** · [Deutsch](architecture.de.md) · [Magyar](architecture.hu.md)

# Architecture

**Data-as-code**: one YAML file per product, validated by Pydantic; git provides history,
diff, review and backup. Evidence travels with the value (`claims:` inside each variant).
Automation proposes (drafts), a human approves (reviewed records).

Three levels, kept apart: the **model** (a product line member, one record), its **hardware
variants** (board revision, chassis or OEM part number that changes the hardware, one `variants[]`
entry each) and **factory configurations** (CPU, memory, GPU and PSU options sold with it, listed
as options inside a variant, never as separate hardware).

## Modules (`src/hwdb/`)

- `schema.py` – record model. Product → variants (revision / OEM part no.) →
  slots, topologies, memory, claims.
- `paths.py` – claim field paths (`slots.PCIE1.electrical_lanes_max`, `topologies.default`, …).
- `evidence.py` – archive layout and quote check (normalised substring on the stated page).
- `resolve.py` – effective claim status and per-field status.
- `validate.py` – structural invariants.
- `topology.py` – search engine; `search()` is the single entry point for list/facet/export.
- `catalog.py`, `cli.py`.
- `export.py` – public `catalog.json` (records, `derived` engine inputs, presets, parity grid).
- `stamps.py` – verification stamps written by the collector machine from its document archive.
- `coverage.py` – per-vendor record count and field coverage against the per-vendor target.
- `applicability.py` – which fields a product provably cannot have (not counted as missing).
- `gpurows.py` – keeps GPU option lists free of rows that are not GPUs.
- The collector (vendor adapters, fetcher, extractor, job queue) and the review editor run on a
  private server and are not part of this repository. Their output is `data/drafts/`,
  `data/products/approved/` and `data/evidence/`.

## PCIe model

- **Slot**: physical width, connector, max generation, max electrical lanes, upstream type.
- **Topology**: one configuration whose links work *simultaneously*. Lists enabled
  slots with their lanes/gen there (omitted = slot max; explicit `null` = unknown),
  optional uplink chain (CPU root port → switch …), `requirements` (2nd CPU, riser,
  BIOS, other: makes results *conditional*) and `tradeoffs` (informational, e.g.
  "M.2_2 disabled").
- A topology counts as documented only if the claim `topologies.<name>: true` is verified.
- Slots listed in no topology are never counted.

## Record format (abridged)

```yaml
id: vendor-model                 # = file name
manufacturer: vendor
canonical_model: MODEL
category: motherboard            # product line: workstation | server | motherboard | office_pc | consumer_pc | edge_pc | barebone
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

## Platform, memory, storage (per variant)

- `socket`, `cpu_socket_count`, `chipset` (SoC boards: "System on Chip" as printed),
  `cpu_support[]` (family, `pcie_gen`, `min_bios`). If the listed families differ in PCIe
  generation, results carry a CPU note (`pcie_gen_depends_on_cpu`).
- `memory`: DDR type, ECC, module types, DIMM slots, channels per CPU (kept separate),
  overall max; `memory.configs[]` = max capacity/speed per documented build
  (module type, CPU family, DPC).
- `storage[]`: M.2 / U.2 / SATA / SAS / OCuLink / SlimSAS / MCIO / Mini-SAS HD with
  printed label, count, protocols, PCIe gen/lanes, form factors, controller.
  Each topology may list `storage` states, so a result shows which connectors are lost
  in that configuration (e.g. `M2_1, SATA_4_7` lost). Storage states are part of the
  topology fingerprint.
- `extra_claims`: per-variant claims added to an anchored (shared) claim list.
- Machines also carry chassis and power data: `chassis_type`, `form_factor`, `dimensions_mm`,
  `weight_kg`, `bays`, `power` (PSU wattage and type, connectors, GPU power budget),
  `psu_options`, GPU limits (`gpu.max_gpu_count`, card length and width), `cpu_options`,
  `gpu_options` (iGPU and dedicated), `npu`, `ports`, `network`, `management`, `tpm`, `raid`.
- `field_states`: a field without a value says why: `none` (officially absent, e.g. no NPU),
  `not_stated` (the vendor does not say) or `unknown`.

## Derived values

Some values follow from the official specification of a part the document names, not from the
machine document itself. They are allowed only in these guarded cases, each as a claim that cites
the part's specification and explains the step in `note`:

- socket and memory channels per CPU from the stated CPU family;
- the maximum PCIe generation of CPU-attached x16 slots from the CPU family;
- ECC support from the stated chipset or from registered module types (RDIMM / LRDIMM);
- one CPU for families that exist only as single-socket parts;
- form factor from a vendor's model naming where the vendor defines it.

Nothing else is derived: electrical lanes never come from the physical slot size, and board
wiring never from a CPU's lane count.

## Archive

The collector keeps `archive/<sha256>/original.<ext>` + `pages.json` (text per physical page)
on its own machine. Vendor documents are not redistributed (copyright; records hold only short
quotes and link the vendor URL). The public repo carries **verification stamps** instead:
`data/evidence/<sha256>.json` = `{sha256, url, verified_at, quotes: ["<page>:<hash>"]}` (hash =
sha256 of the normalized quote). `StampArchive` checks claims against them: a stamped quote is
verified; an unstamped or changed quote is shown as unverified ("pending verification") until the
collector stamps it — never as source-supported.

## Review

The collector writes drafts. The maintainer reviews them field by field in a private editor:
each required field is accepted, corrected, or marked *none* / *not stated* / *unknown*. When
every required field is decided, the record is approved and lands in `data/products/approved/`.
On approval:

- a draft claim that agrees and whose quote is found on the archived page becomes
  `human_verified`; a claim whose quote is not found is `rejected`;
- an LLM claim stays as it is; the human check is added as a separate `manual`,
  `human_verified` claim on the same evidence;
- a corrected value gets its own `manual` claim.

The collector skips approved models from then on; reopening one in the editor returns it to the
draft flow. A vendor can also be frozen: the collector then leaves all of its drafts untouched.

## Publishing

```
private collector                          this repo (GitHub)
─────────────────                          ──────────────────
vendor documents (archive)                 data/products  (reviewed records)
review editor ───────── approved ────────► data/products/approved
rule-based extraction ── drafts ─────────► data/drafts    (labelled auto-drafts)
quote check ─────────── stamps ──────────► data/evidence  (hashes, no document text)
                                           pull requests / issues from anyone
                                              │  CI: scripts/build-site.sh
                                              ▼  (tests, validation, export, parity, smoke)
                                           main ──► GitHub Pages: catalog.json + static UI
```

- `catalog.json` = lossless records + `derived` (effective slot links per topology,
  evidence levels, requirements, lost storage, CPU-family generation caps, engine inputs) +
  `presets` (Python engine results for standard queries). Claims are published through a
  field allowlist: no internal notes, reviewer names redacted.
- The browser does not re-implement evidence resolution: `site/engine.js` counts slots on
  `derived` data. The parity gate (`site/test/parity-test.js`) requires the browser engine to
  reproduce the Python engine row for row (6 presets + a 288-query grid) before a site ships.
- A failed check deploys nothing; the previous site stays online.
- There is no coverage threshold for publishing: the site is marked Beta, and coverage per vendor
  is shown openly (`hwdb coverage`).
