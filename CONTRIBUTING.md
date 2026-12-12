**English** · [Deutsch](CONTRIBUTING.de.md) · [Magyar](CONTRIBUTING.hu.md)

# Contributing

This database describes workstations, servers, motherboards and business, home and edge PCs
from official vendor documents. Its hardest question is **how many GPUs get a real, simultaneous
PCIe link on this machine, and under which conditions?** Accuracy beats coverage.

## Rules

1. **Only official vendor sources**: manuals, datasheets, QuickSpecs, PSREF, service and
   maintenance guides, vendor spec pages. No forums, no retailer listings, no reviews. A price
   comparison site may help you *find* the official document, but is never the source.
2. **Every value needs a claim** with a *verbatim* quote and the *physical* PDF page:
   ```yaml
   - field: slots.SLOT3.electrical_lanes_max
     value: 16
     status: source_supported
     method: manual
     source: manual          # id of an entry in the record's `sources`
     page: 37                # physical PDF page (not the printed page number)
     quote: "SLOT3 PCIe 4.0 x16"
   ```
3. **Unknown stays `null`.** Never infer electrical lanes from the physical slot size, or a
   board's wiring from the CPU's lane count. The only derived values allowed are the guarded
   cases in [docs/architecture.md](docs/architecture.md#derived-values), each citing the
   specification it comes from.
4. **Did an AI tool help?** Mark those claims `method: llm`, with the verbatim quote and page
   like any other claim, and status `source_supported`. Never `human_verified`: that is the
   maintainer's step.
5. Records live in `data/products/<vendor>/<id>.yaml` (reviewed), `data/products/approved/`
   (approved by the maintainer in the review editor) and `data/drafts/` (automatic drafts). To
   fix a draft, edit it in place. To fix an approved record, open an issue or a pull request;
   the maintainer carries the change into the review editor, since that folder is written from
   there. A reviewed or approved copy always wins over a draft with the same id.
6. The data is licensed CC BY 4.0 ([data/LICENSE.md](data/LICENSE.md)), the code MIT
   ([LICENSE](LICENSE)); you contribute under the same terms.

## What happens with your pull request

CI validates the schema and the topology rules and runs the tests. Quotes are verified against
the archived vendor document by the maintainer's collector (the documents themselves are not
redistributed here); until then a new quote is shown as *pending verification*, not as
source-supported.

Found a wrong value but don't want to edit YAML? Open a **"Wrong data"** issue.
