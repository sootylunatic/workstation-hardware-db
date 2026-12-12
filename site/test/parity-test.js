#!/usr/bin/env node
/* Parity gate: the browser engine must reproduce every Python `presets` result exactly
 * (same rows, same order, bucket, evidence, topology, counted slots, requirements, CPU note).
 * Usage: node site/test/parity-test.js build/public/catalog.json   (exit 1 on any difference)
 */
"use strict";
const fs = require("fs");
const path = require("path");
const engine = require(path.join(__dirname, "..", "engine.js"));

const file = process.argv[2] || "build/public/catalog.json";
const catalog = JSON.parse(fs.readFileSync(file, "utf8"));
const rows = engine.rowsOf(catalog);
let failures = 0, checked = 0;

for (const [name, preset] of Object.entries(catalog.presets)) {
  const q = Object.assign({ min_evidence: 0 }, preset.query);
  const res = engine.search(rows, q, { include_conditional: true, include_unknown: false });
  const got = ["match", "conditional"].flatMap((b) => res[b]).map((r) => ({
    product: r.product, variant: r.variant, bucket: r.bucket, evidence: engine.EVIDENCE[r.evidence],
    topology: r.topology, counted: r.best.counted, requirements: r.best.requirements, cpu_note: r.best.cpu_note,
  }));
  const want = preset.results;
  const n = Math.max(got.length, want.length);
  for (let i = 0; i < n; i++) {
    const a = JSON.stringify(got[i]), b = JSON.stringify(want[i]);
    if (a !== b) {
      failures++;
      if (failures <= 10) console.error(`[${name}] row ${i}\n  js:     ${a}\n  python: ${b}`);
    }
  }
  checked += want.length;
  console.log(`${name}: python ${want.length}, js ${got.length}`);
}
const gridFile = process.argv[3];
if (gridFile) {  // broader grid: every bucket incl. unknown, min_evidence, x8, Gen3, both modes
  const grid = JSON.parse(fs.readFileSync(gridFile, "utf8"));
  let rowsChecked = 0;
  for (const g of grid) {
    const res = engine.search(rows, g.query, { include_conditional: true, include_unknown: true });
    const got = ["match", "conditional", "unknown"].flatMap((b) => res[b]).map((r) => ({
      product: r.product, variant: r.variant, bucket: r.bucket, evidence: engine.EVIDENCE[r.evidence],
      topology: r.topology, counted: r.best.counted, requirements: r.best.requirements, cpu_note: r.best.cpu_note,
    }));
    const n = Math.max(got.length, g.results.length);
    for (let i = 0; i < n; i++) {
      if (JSON.stringify(got[i]) !== JSON.stringify(g.results[i])) {
        failures++;
        if (failures <= 10) {
          console.error(`[grid ${JSON.stringify(g.query)}] row ${i}\n  js:     ${JSON.stringify(got[i])}\n  python: ${JSON.stringify(g.results[i])}`);
        }
      }
    }
    rowsChecked += g.results.length;
  }
  checked += rowsChecked;
  console.log(`grid: ${grid.length} queries, ${rowsChecked} rows`);
}
if (failures) {
  console.error(`PARITY FAILED: ${failures} difference(s)`);
  process.exit(1);
}
console.log(`parity OK (${checked} preset rows)`);
