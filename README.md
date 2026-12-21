**English** · [Deutsch](README.de.md) · [Magyar](README.hu.md)

# workstation-hardware-db

An open, continuously growing **search engine for workstations, servers, motherboards and business,
home and edge PCs**: current models and the older ones that are hard to find anything about.

> **Beta.** The data is still growing and most records are automatic drafts: check the linked
> source before you buy.

<p align="center">
  <b>Search it:</b> <a href="https://sootylunatic.github.io/workstation-hardware-db/">https://sootylunatic.github.io/workstation-hardware-db/</a> (English, Deutsch, Magyar)
  <br><br>
  <a href="https://sootylunatic.github.io/workstation-hardware-db/"><img src="docs/img/site.png" alt="Search page: PCIe search with quick searches and facets" width="900"></a>
</p>

## Coverage

Growing all the time. Vendors collected today: Dell, HP, HPE, Lenovo, Fujitsu, Supermicro, ASUS,
GIGABYTE, ASRock Rack, MSI and TYAN. Categories follow the vendor's product line: workstation,
server, motherboard, business PC (`office_pc`), home / gaming PC (`consumer_pc`) and edge PC. A
rack workstation stays a workstation; the physical shape is the chassis and form factor. The
site shows the current counts. Missing a machine? Open a **"New product"** issue.

<!-- coverage:start -->
As of 2026-12-21.

| Vendor | Records | Coverage | Filled | Reviewed |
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

*Coverage*: detailed records against the target of 50 per vendor. *Filled*: share of the field groups (PCIe, memory, CPU, chipset, storage; for systems also chassis and power) proven by a quote found in the document or by human review; what a product cannot have (e.g. a socket when the CPU is soldered on) is not counted. *Reviewed*: records checked field by field by the maintainer; the rest are automatic drafts.
<!-- coverage:end -->

## Why

No site actively collects all of this. Vendor configurators show only what is on sale today. The
specifications of older machines are scattered across manuals, datasheets, QuickSpecs, PSREF
sheets and service guides. Used marketplaces can only be searched by model name, so you have to
know *which* model you want before you can look for it.

This project closes that gap. A collector reads official vendor documents and keeps adding
machines, a maintainer reviews them, and every value links back to the page it came from.

## What you can do with it

| You want… | How |
|---|---|
| 4 GPUs at full PCIe 4.0 x16, all at the same time | PCIe filter: slots, lanes, generation, CPU-attached only |
| Every workstation a vendor made, including discontinued ones | vendor + category filter |
| 1 TB+ ECC memory, 8 channels per CPU, DDR5, RDIMM | memory filters: type, module type, ECC, channels, DIMM slots, capacity, speed |
| A given CPU family, socket or number of CPUs | CPU filters: family, generation, model, socket, CPU count |
| Room for drives and a big enough PSU | storage filters (M.2, SATA, U.2 … by count) and minimum PSU wattage |
| A GPU, iGPU or NPU option | GPU / iGPU / NPU filters |
| A tower, small form factor, mini or rack machine | chassis and form-factor filters |
| A used machine on eBay, but eBay can't search for "tower with 4 x16 slots" | find the matching models here, then open the used-market links per model (eBay, Kleinanzeigen, willhaben, Hardverapró) |
| To identify a listing that shows only a part or OEM number | text search by model or part number |
| To compare two candidates side by side | compare view |
| Newly released machines | the collector checks vendor document lists weekly; new models appear as labelled drafts |

## What you can rely on

- **Every value has a source:** a verbatim quote and the page of an official vendor document,
  linked straight to the vendor's PDF page.
- **Unknown stays unknown:** missing data is `null`, never guessed. A field can also say *none*
  (officially absent) or *not stated* (the vendor does not say). Results with missing data are
  shown separately, as *possible*.
- **Evidence is a visible label:** `unverified` (e.g. automatic drafts) < `source-supported`
  (quote checked by code against the document) < `human-verified` (checked by the maintainer).
- **Derived values say where they come from:** a few values follow from the official
  specification of a named part, never from a guess. Examples: the socket and memory channels
  of a stated CPU family, ECC support of a stated chipset. Such a value cites that specification
  and carries a note.
- **AI-assisted entries are labelled:** values a language model helped to find keep the method
  `llm` and a verbatim quote. They are never `human-verified` themselves. When the maintainer
  confirms one, a separate human-verified entry on the same evidence is added.
- **PCIe is counted electrically, per configuration:** a x16 connector wired as x8 counts as
  x8. Shared lanes, second-CPU slots, risers and disabled M.2 ports show up as conditions.

## Data

| Path | What |
|---|---|
| `data/products/<vendor>/<id>.yaml` | hand-written reviewed records |
| `data/products/approved/<vendor>/<id>.yaml` | records the maintainer approved field by field in the review editor |
| `data/drafts/<vendor>/<id>.yaml` | automatic drafts from the collector (labelled) |
| `data/evidence/<sha256>.json` | verification stamps: which quotes were found on which page of which document version (hashes only) |

A reviewed or approved record always wins over a draft with the same id.

The collector runs on a private server and only fetches official vendor documents. The documents
themselves are **not** redistributed here; records link to the vendor's own URL. Every change on
`main` rebuilds the site, and a build only ships when tests, validation and the parity check
(browser search = Python engine, row for row) pass.

## Contributing

Wrong value? Open a **"Wrong data"** issue, or edit the YAML and send a pull request. See
[CONTRIBUTING.md](CONTRIBUTING.md). Official vendor sources only, verbatim quote + PDF page, or another suitable
official source.

## Run locally

Needs Python 3.12 and Node 20.

```sh
pip install -r requirements-core.lock
scripts/build-site.sh                       # tests, validation, export, parity, smoke test -> build/site
cd build/site && python3 -m http.server     # open http://localhost:8000
```

Docs: [docs/architecture.md](docs/architecture.md) (model, record format, evidence, review,
publishing), [docs/validation.md](docs/validation.md) (status rules and test matrix).

## Licence

Code: [MIT](LICENSE). Data: [CC BY 4.0](data/LICENSE.md). Attribution:
"Data: workstation-hardware-db (CC BY 4.0)". Short vendor quotes are citations; product names
are trademarks of their owners.
