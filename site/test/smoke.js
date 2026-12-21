// Functional smoke test of the built site in jsdom (render, details, compare, i18n, XSS probe).
// Usage: node site/test/smoke.js build/site   (needs `npm ci` in site/test)
"use strict";
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const dir = process.argv[2];
const read = (f) => fs.readFileSync(path.join(dir, f), "utf8");
let catalog = JSON.parse(read("catalog.json"));

// XSS probe: hostile text in a record must render as text, never as markup / link
// (a copy of a record the slot filter below finds: the first one may be a mini PC without slots)
const evil = JSON.parse(JSON.stringify(catalog.products.find((p) => p.record.sources.length && p.record.variants[0].topologies.length
  && p.record.variants[0].slots.some((x) => x.generation >= 3 && x.electrical_lanes_max >= 8))));
evil.record.canonical_model = '<img src=x onerror="window.PWNED=1">EVILMODEL';
evil.record.id = "evil-x";
evil.record.sources[0].url = "javascript:window.PWNED=2";
catalog.products.push(evil);

// one window at a time: every boot gets its own copy of the catalog, so the previous window is closed first
// (13 open windows of a ~74 MB catalog went past the 6 GB heap on the Pages runner)
let lastWindow = null, catalogText = null;
function boot(hash) {
  if (lastWindow) lastWindow.close();
  if (catalogText === null) catalogText = JSON.stringify(catalog);
  const dom = new JSDOM(read("index.html").replace(/<script src="[^"]+"><\/script>/g, ""), {
    url: "https://example.test/" + (hash || ""), runScripts: "outside-only", pretendToBeVisual: true,
  });
  const w = dom.window;
  lastWindow = w;
  w.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve(JSON.parse(catalogText)) });
  for (const f of ["config.js", "i18n.js", "engine.js", "facets.js", "app.js"]) w.eval(read(f));
  return new Promise((res) => setTimeout(() => res(w), 1500));
}
const fail = (m) => { console.error("FAIL:", m); process.exitCode = 1; };

// CPU maker facet: family / processor names first, socket name only as a fallback
{
  const F = require(path.resolve(dir, "facets.js")).BY_KEY.cpu_maker;
  const row = (v) => ({ entry: { record: { variants: [{ id: "v", ...v }] }, derived: {} }, variant: "v" });
  const cases = [[{ cpu_support: [{ family: "EPYC 9004" }] }, "AMD"], [{ cpu_options: [{ name: "Core i5-13500" }] }, "Intel"],
    [{ socket: "LGA1718" }, "AMD"], [{ socket: "LGA4677" }, "Intel"], [{ socket: "LGA4926" }, ""],
    [{ cpu_options: [{ name: "PRO A10-9700E" }] }, "AMD"], [{ cpu_support: [{ family: "NVIDIA Grace" }] }, "NVIDIA"], [{}, ""]];
  for (const [v, want] of cases) {
    const got = F.get(row(v)).join("+");
    if (got !== want) fail(`cpu_maker ${JSON.stringify(v)}: ${got} != ${want}`);
  }
}

(async () => {
  let w = await boot("#browse=0");
  let d = w.document;
  // each section is a block: DOM constants would otherwise keep their closed window (and its catalog copy) alive
  {
  const cards = d.querySelectorAll("article.card");
  const count = d.querySelector(".count").textContent;
  console.log("default (EN, 2x Gen4 x16):", count, "| cards", cards.length,
              "| buckets", [...d.querySelectorAll(".bucket h2")].map((h) => h.textContent).join(" / "));
  if (!cards.length) fail("no result cards");
  const pyCount = catalog.presets["ai-2x-gen4-x16"].results.length;
  if (cards.length !== pyCount) fail(`cards ${cards.length} != python preset ${pyCount}`);

  // details + evidence table
  d.querySelector("article.card .actions button").click();
  await new Promise((r) => setTimeout(r, 10));
  const det = d.querySelector(".details");
  if (!det) fail("details did not open");
  const report = det && [...det.querySelectorAll("a")].find((a) => a.href.includes("/issues/new"));
  if (report && !report.href.includes("template=1-data-error-en.yml")) fail("report link not the English form: " + report.href);
  else console.log("details: slot rows", det.querySelectorAll("table")[0].querySelectorAll("tbody tr").length,
                   "| evidence rows", det.querySelectorAll("table")[1] ? det.querySelectorAll("table")[1].querySelectorAll("tbody tr").length : 0,
                   "| page links", [...det.querySelectorAll("a")].filter((a) => /#page=\d+/.test(a.href)).length);

  // compare two items
  const boxes = d.querySelectorAll("article.card .actions input[type=checkbox]");
  boxes[0].click(); await new Promise((r) => setTimeout(r, 5));
  d.querySelectorAll("article.card .actions input[type=checkbox]")[1].click();
  await new Promise((r) => setTimeout(r, 5));
  const cmp = d.querySelector(".compare");
  if (!cmp) fail("compare view missing");
  else console.log("compare:", cmp.querySelector("h2").firstChild.textContent, "| columns", cmp.querySelectorAll("thead th").length);

  // language: English is primary, switcher order EN / DE / HU
  if (d.documentElement.lang !== "en") fail("default language is " + d.documentElement.lang);
  const order = [...d.querySelectorAll(".lang button")].map((b) => b.textContent).join(" ");
  if (order !== "EN DE HU") fail("language order " + order);
  [...d.querySelectorAll(".lang button")].find((b) => b.textContent === "DE").click();
  await new Promise((r) => setTimeout(r, 5));
  console.log("DE:", d.querySelector("h2").textContent, "|", d.querySelector(".count").textContent, "| hash", w.location.hash);

  // market links
  const m = [...d.querySelectorAll(".market a")].slice(0, 5).map((a) => a.href);
  console.log("market:", m.join("  "));
  }

  // XSS probe: search for the hostile record, open its details
  w = await boot("#browse=0&min_slots=1&min_lanes=8&min_gen=3&unk=1&text=evil");
  d = w.document;
  {
  const evilCard = [...d.querySelectorAll("article.card")].find((c) => c.textContent.includes("EVILMODEL"));
  if (!evilCard) fail("hostile record not found by search");
  else {
    evilCard.querySelector(".actions button").click();
    await new Promise((r) => setTimeout(r, 10));
  }
  const imgs = d.querySelectorAll("img").length;
  const jsLinks = [...d.querySelectorAll("a")].filter((a) => (a.getAttribute("href") || "").startsWith("javascript:")).length;
  console.log("xss probe: <img> elements", imgs, "| javascript: links", jsLinks, "| PWNED", w.PWNED);
  if (imgs || jsLinks || w.PWNED) fail("hostile content was interpreted");
  }

  // browse mode: every model without a PCIe condition (also those no PCIe filter can reach)
  const nRows = catalog.products.reduce((n, p) => n + Object.keys(p.derived).length, 0);
  // the page opens on Browse (owner 2026-12-13: every model visible, not only a PCIe preset's hits)
  const plain = (await boot("")).document.querySelectorAll("article.card").length;
  if (plain !== nRows) fail(`the default view shows ${plain} of ${nRows} rows (expected Browse)`);
  w = await boot("#browse=1");
  d = w.document;
  let btitles;  // card titles as text: this window is closed later
  {
  const bcards = d.querySelectorAll("article.card");
  btitles = [...bcards].map((c) => c.querySelector("h3").textContent);
  console.log("browse:", d.querySelector(".count").textContent, "| cards", bcards.length, "of", nRows, "rows");
  if (bcards.length !== nRows) fail(`browse shows ${bcards.length} of ${nRows} rows`);
  if (d.querySelector("select")) {
    const labels = [...d.querySelectorAll(".filters .field span")].map((x) => x.textContent);
    if (labels.some((l) => /PCIe|GPU/.test(l))) fail("browse mode still shows PCIe fields: " + labels.join(", "));
  }
  // coverage: per-vendor table in browse mode, a "missing" / "complete" line on every card, missing-group filter
  if (catalog.coverage && !d.querySelector(".coverage table")) fail("browse mode shows no coverage table");
  if (d.querySelectorAll("article.card .missing").length !== bcards.length) fail("not every card states its missing groups");
  }
  const rowsOf = (pred) => catalog.products.reduce((n, p) => n + Object.values(p.derived).filter(pred).length, 0);
  const nMem = rowsOf((v) => v.coverage && v.coverage.memory === false);
  const nFull = rowsOf((v) => v.coverage && !Object.values(v.coverage).includes(false));
  const mem = (await boot("#browse=1&f=missing:memory")).document.querySelectorAll("article.card").length;
  const full = (await boot("#browse=1&f=missing:complete")).document.querySelectorAll("article.card").length;
  console.log("missing memory:", mem, "| complete:", full);
  if (mem !== nMem || full !== nFull) fail(`missing filter: ${mem}/${nMem} memory, ${full}/${nFull} complete`);
  // open filter table: every value's count = the result count after clicking it (browse mode, no other filter)
  w = await boot("#browse=1");
  const nTr = w.document.querySelectorAll(".ftable tr").length;
  if (nTr < 10) fail(`filter table has only ${nTr} rows`);
  for (const label of ["vendor", "mem_type", "cap_min", "slot_gen"]) {
    w = await boot("#browse=1");
    const th = [...w.document.querySelectorAll(".ftable th")].find((x) => x.textContent === w.HWDB_I18N.en["f_" + label]);
    if (!th) { fail("filter row missing: " + label); continue; }
    const chip = th.parentNode.querySelector("button.chip");
    const want = Number(chip.querySelector(".n").textContent.replace(/[^0-9]/g, ""));
    chip.click();
    await new Promise((r) => setTimeout(r, 5));
    const got = w.document.querySelectorAll("article.card").length;
    console.log(`facet ${label} '${chip.firstChild.textContent}': ${got} cards (count ${want})`);
    if (got !== want) fail(`facet ${label}: count ${want} but ${got} cards`);
  }
  // side panel: a card title opens the model page with its spec table
  w = await boot("#browse=1");
  w.document.querySelector("article.card h3 a").click();
  await new Promise((r) => setTimeout(r, 5));
  if (!w.document.querySelector(".drawer table.spec") || !w.location.hash.includes("item=")) fail("model side panel did not open");
  const loose = await boot("#browse=0&min_slots=1&min_lanes=8&min_gen=3&unk=1&cond=1");
  const reach = new Set([...loose.document.querySelectorAll("article.card h3")].map((h) => h.textContent));
  loose.close();
  const hidden = btitles.filter((x) => !reach.has(x));
  console.log("browse-only models (not reachable by the loosest PCIe search):", hidden.length);
  if (hidden.length) {
    const name = hidden[0].split(" · ")[0];
    w = await boot("#browse=1&text=" + encodeURIComponent(name.toLowerCase()));
    d = w.document;
    const c = [...d.querySelectorAll("article.card")].find((x) => x.querySelector("h3").textContent.startsWith(name));
    if (!c) fail("name search in browse mode misses " + name);
    else {
      c.querySelector(".actions button").click();
      await new Promise((r) => setTimeout(r, 10));
      const again = [...d.querySelectorAll("article.card")].find((x) => x.querySelector("h3").textContent.startsWith(name));
      again.querySelector(".actions input[type=checkbox]").click();
      await new Promise((r) => setTimeout(r, 10));
      if (!d.querySelector(".details")) fail("browse details did not open for " + name);
      if (!d.querySelector(".compare")) fail("browse compare did not open for " + name);
    }
  }
  [...w.document.querySelectorAll(".presets.view button")][0].click();
  await new Promise((r) => setTimeout(r, 5));
  if (w.location.hash.includes("browse=1")) fail("PCIe-search button did not leave browse mode");

  // filters: 4 GPUs, direct CPU only
  w = await boot("#browse=0&min_slots=4&direct=1");
  console.log("4x direct-cpu:", w.document.querySelector(".count").textContent);
  console.log(process.exitCode ? "SMOKE FAILED" : "SMOKE OK");
})();
