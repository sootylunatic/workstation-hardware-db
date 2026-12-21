/* Workstation Hardware DB — static search UI over catalog.json.
 * Security: catalog data comes from public pull requests, so every value is rendered with
 * textContent (never innerHTML) and only https: links are emitted. */
(function () {
  "use strict";
  const E = window.HwdbEngine, F = window.HwdbFacets, I18N = window.HWDB_I18N, MARKETS = window.HWDB_MARKETS;
  const REPO = (window.HWDB_CONFIG || {}).repo || "";
  const VENDORS = { supermicro: "Supermicro", "asrock-rack": "ASRock Rack", lenovo: "Lenovo", hp: "HP", dell: "Dell",
                    asus: "ASUS", gigabyte: "GIGABYTE", tyan: "Tyan", hpe: "HPE", fujitsu: "Fujitsu", msi: "MSI" };
  const LANGS = ["en", "de", "hu"];  // primary language first
  const ISSUE_FORM = { en: "1-data-error-en.yml", de: "3-data-error-de.yml", hu: "5-data-error-hu.yml" };
  const DEFAULTS = { lang: "en", min_slots: 2, min_lanes: 16, min_gen: 4, mode: "strict", direct: 0, ev: 0,
                     cond: 1, unk: 0, cat: "", vendor: "", text: "", browse: 1, f: "", item: "" };  // opens on Browse: every model
  const S = Object.assign({}, DEFAULTS);
  const compare = [], moreOpen = new Set(), closedGroups = new Set();
  let catalog = null, rows = [], filtersOpen = null, lastBase = [], currentRows = [], nResults = 0;

  // ------------------------------------------------------------------ helpers
  const t = (k, vars) => {
    let s = (I18N[S.lang] && I18N[S.lang][k]) || I18N.en[k] || k;
    for (const [a, b] of Object.entries(vars || {})) s = s.replace(`{${a}}`, b);
    return s;
  };
  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else if (k === "href") { const u = safeUrl(v); if (u) n.setAttribute("href", u); }
      else n.setAttribute(k, v === true ? "" : String(v));
    }
    for (const c of kids.flat(Infinity)) if (c != null && c !== false) n.append(c instanceof Node ? c : document.createTextNode(String(c)));
    return n;
  }
  function safeUrl(u) {
    try { const x = new URL(u, location.href); return x.protocol === "https:" || x.origin === location.origin ? x.href : null; }
    catch (_) { return null; }
  }
  const vendorName = (m) => VENDORS[m] || m;
  const keyOf = (r) => `${r.product}/${r.variant}`;
  const evName = (n) => E.EVIDENCE[n];
  const fmt = (v) => (v == null ? t("unknown") : v);
  // field groups of the coverage report that are empty in this variant (export: derived.coverage)
  const missingOf = (r) => Object.entries((r.entry.derived[r.variant] || {}).coverage || {})
    .filter(([, ok]) => !ok).map(([g]) => g);

  // ------------------------------------------------------------------ URL state
  function readHash() {
    const p = new URLSearchParams(location.hash.slice(1));
    for (const k of Object.keys(DEFAULTS)) {  // a key missing from the URL is back at its default
      if (!p.has(k)) { S[k] = DEFAULTS[k]; continue; }
      const v = p.get(k);
      S[k] = typeof DEFAULTS[k] === "number" ? Number(v) || 0 : v;
    }
    if (!I18N[S.lang]) S.lang = "en";
  }
  function writeHash() {
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(S)) if (v !== DEFAULTS[k]) p.set(k, v);
    history.replaceState(null, "", "#" + p.toString());
  }

  // ------------------------------------------------------------------ filters
  function select(name, options, label) {
    return el("label", { class: "field" }, el("span", {}, label),
      el("select", { onchange: (e) => set(name, e.target.value) },
        options.map(([v, l]) => el("option", { value: v, selected: String(S[name]) === String(v) }, l))));
  }
  function check(name, label) {
    return el("label", { class: "check" },
      el("input", { type: "checkbox", checked: !!S[name], onchange: (e) => set(name, e.target.checked ? 1 : 0) }), label);
  }
  function set(name, value) {
    S[name] = typeof DEFAULTS[name] === "number" ? Number(value) : value;
    writeHash();
    render();
  }

  function renderFilters() {
    const presets = Object.entries(catalog.presets).map(([name, p]) =>
      el("button", { class: "preset", type: "button", onclick: () => {
        Object.assign(S, { min_slots: p.query.min_slots, min_lanes: p.query.min_lanes, min_gen: p.query.min_gen,
                           mode: p.query.mode, direct: p.query.direct_cpu_only ? 1 : 0, browse: 0 });
        writeHash(); render();
      } }, (window.HWDB_PRESET_LABELS || {})[name] || name));
    if (filtersOpen === null) filtersOpen = !(window.matchMedia && window.matchMedia("(max-width: 800px)").matches);
    const modeBtn = (v, label) => el("button", { type: "button", class: "preset" + (S.browse === v ? " on" : ""),
      "aria-pressed": S.browse === v ? "true" : "false", onclick: () => set("browse", v) }, label);
    const pcie = S.browse ? null : [
      select("min_slots", [1, 2, 3, 4, 5, 6, 7, 8].map((n) => [n, `${n}`]), t("min_slots")),
      select("min_lanes", [[8, "x8"], [16, "x16"]], t("min_lanes")),
      select("min_gen", [[3, "Gen3"], [4, "Gen4"], [5, "Gen5"]], t("min_gen")),
      select("mode", [["strict", t("mode_strict")], ["bandwidth", t("mode_bandwidth")]], t("mode")),
      check("direct", t("direct_cpu")),
      select("ev", [0, 1, 2].map((n) => [n, t("ev_" + evName(n))]), t("min_evidence")),
      check("cond", t("show_conditional")),
      check("unk", t("show_unknown"))];
    return el("aside", { class: "filters" },
      el("div", { class: "presets view" }, modeBtn(0, t("view_pcie")), modeBtn(1, t("view_browse"))),
      S.browse ? el("p", { class: "note" }, t("browse_hint"))
               : [el("h2", {}, t("presets")), el("div", { class: "presets" }, presets)],
      pcie ? el("details", { open: filtersOpen, ontoggle: (e) => { filtersOpen = e.target.open; } },
        el("summary", {}, t("pcie_filters")), pcie) : null);
  }
  function debounce(f, ms) { let h; return (...a) => { clearTimeout(h); h = setTimeout(() => f(...a), ms); }; }

  // ------------------------------------------------------------------ search
  function variantOf(r) { return r.entry.record.variants.find((v) => v.id === r.variant); }
  // factory configurations (SKUs) of this row: the model's, minus those bound to another variant
  function configsOf(r) { return (r.entry.record.configurations || []).filter((c) => !c.variant || c.variant === r.variant); }
  function textOf(r) {
    const p = r.entry.record, v = variantOf(r);
    return [p.id, p.canonical_model, r.variant, ...(p.aliases || []).map((a) => a.alias),
            ...((v && v.aliases) || []).map((a) => a.alias),
            ...configsOf(r).map((c) => c.part_number)].join(" ").toLowerCase();  // factory SKUs: found by part number
  }
  // browse mode: every catalog row passing the name / vendor / category filters, without any PCIe condition
  function browseRows(pool) {
    const name = (r) => `${r.entry.record.manufacturer} ${r.entry.record.canonical_model} ${r.variant}`.toLowerCase();
    return pool.map((r) => ({ product: r.product, variant: r.variant, entry: r.entry, bucket: "browse",
                              evidence: null, best: null }))
      .sort((a, b) => (name(a) < name(b) ? -1 : name(a) > name(b) ? 1 : 0));
  }
  function results() {
    const needle = S.text.trim().toLowerCase();
    let pool = rows.filter((r) => (!S.cat || r.entry.record.category === S.cat) &&
      (!S.vendor || r.entry.record.manufacturer === S.vendor) && (!needle || textOf(r).includes(needle)));
    const act = F.decode(S.f);
    if (S.browse) {
      lastBase = pool;
      return { browse: browseRows(F.filter(pool, act)) };
    }
    const q = { min_slots: S.min_slots, min_lanes: S.min_lanes, min_gen: S.min_gen, mode: S.mode,
                direct_cpu_only: !!S.direct, min_evidence: S.ev };
    // facet counts must describe the rows the PCIe query shows, not the rows before it (review 2026-12-05 #8)
    const res = E.search(pool, q, { include_conditional: !!S.cond, include_unknown: !!S.unk });
    lastBase = ["match", "conditional", "unknown"].flatMap((b) => res[b]);
    for (const b of ["match", "conditional", "unknown"]) res[b] = F.filter(res[b], act);
    return res;
  }

  // ------------------------------------------------------------------ cards
  function badge(text, cls) { return el("span", { class: "badge " + (cls || "") }, text); }
  function slotSummary(s) {
    const parts = [s.label];
    if (s.lanes != null) parts.push("x" + s.lanes);
    if (s.generation != null) parts.push("Gen" + s.generation);
    return parts.join(" ");
  }
  function facts(r) {
    const v = variantOf(r) || {}, m = v.memory || {};
    const out = [];
    out.push([t("sockets"), fmt(v.cpu_socket_count)]);
    if (m.type || m.max_capacity_gib) {
      out.push([t("memory"), [m.type, m.max_capacity_gib ? `${m.max_capacity_gib} GiB` : null,
                              m.dimm_slots ? `${m.dimm_slots} DIMM` : null,
                              m.max_module_gib ? `${t("per_dimm_max")} ${m.max_module_gib} GiB` : null,
                              m.max_mts ? `${m.max_mts} MT/s` : null]
        .filter(Boolean).join(" · ")]);
    }
    if (v.gpu && v.gpu.max_gpu_count) out.push([t("max_gpus"), v.gpu.max_gpu_count]);
    if (v.power && v.power.max_psu_w) out.push([t("psu"), `${v.power.max_psu_w} W`]);
    if (v.form_factor) out.push([t("form_factor"), v.form_factor]);
    const lc = r.entry.record.lifecycle_status;
    if (lc && lc !== "unknown") out.push([t("lifecycle"), t("lc_" + lc)]);
    return out;
  }
  function marketLinks(r) {
    const p = r.entry.record, v = variantOf(r) || {};
    const model = p.canonical_model || r.variant;
    const base = model.toLowerCase().startsWith(vendorName(p.manufacturer).toLowerCase())
      ? model : `${vendorName(p.manufacturer)} ${model}`;
    const queries = [base].concat(((v.aliases || []).concat(p.aliases || []))
      .filter((a) => a.type === "oem_part_number").map((a) => a.alias).slice(0, 2));
    return el("div", { class: "market" }, el("strong", {}, t("market") + ": "),
      queries.map((q) => el("span", { class: "mq" }, queries.length > 1 ? el("em", {}, q + " ") : null,
        MARKETS.map((m) => el("a", { href: m.url.replace("{q}", encodeURIComponent(q))
          .replace("{dash}", encodeURIComponent(q.toLowerCase().replace(/\s+/g, "-"))),
          target: "_blank", rel: "noopener noreferrer nofollow" }, m.name)))));
  }
  function quickSpecs(r) {
    const v = variantOf(r) || {}, m = v.memory || {}, pw = v.power || {};
    const out = [];
    const sock = joinNz([v.socket, v.cpu_socket_count > 1 ? `${v.cpu_socket_count}×` : null], " ");
    if (sock) out.push([t("f_socket"), sock]);
    const mem = joinNz([m.type, m.dimm_slots ? `${m.dimm_slots} DIMM` : null,
                        m.max_capacity_gib ? `≤ ${m.max_capacity_gib >= 1024 ? m.max_capacity_gib / 1024 + " TB" : m.max_capacity_gib + " GB"}` : null], " · ");
    if (mem) out.push([t("memory"), mem]);
    if (v.slots && v.slots.length) out.push(["PCIe", slotGroups(v)]);
    if (v.gpu && v.gpu.max_gpu_count) out.push([t("max_gpus"), v.gpu.max_gpu_count]);
    const psu = pw.max_psu_w || (pw.psu_watts && pw.psu_watts.length ? Math.max(...pw.psu_watts) : null);
    if (psu) out.push([t("psu"), `${psu} W`]);
    return out;
  }
  function card(r) {
    const p = r.entry.record, key = keyOf(r), best = r.best, v = variantOf(r) || {};
    const multi = p.variants.length > 1;
    const counted = best ? best.slots.filter((s) => best.counted.includes(s.label)) : [];
    const isOpen = S.item === key;
    return el("article", { class: "card bucket-" + r.bucket + (isOpen ? " sel" : "") },
      el("div", { class: "c-main" },
        el("h3", {}, el("a", { href: "#" + itemHash(key), onclick: (e) => { e.preventDefault(); set("item", key); } },
          p.canonical_model, multi ? el("small", {}, " · " + r.variant) : null)),
        el("div", { class: "meta" }, joinNz([vendorName(p.manufacturer), t("cat_" + p.category), v.form_factor]),
          best ? badge(t("ev_" + evName(r.evidence)), "ev-" + evName(r.evidence)) : null,
          r.entry.draft ? badge(t("draft"), "draft") : null,
          p.stale ? badge(t("stale"), "stale") : null),
        el("dl", { class: "qs" }, quickSpecs(r).map(([a, b]) => el("div", {}, el("dt", {}, a), el("dd", {}, b)))),
        counted.length ? el("p", { class: "hit" }, el("strong", {}, t("counted") + ": "), counted.map(slotSummary).join(", ")) : null,
        best && best.requirements.length ? el("p", { class: "note" }, el("strong", {}, t("requirements") + ": "),
          best.requirements.join("; ")) : null,
        best && best.cpu_note ? el("p", { class: "note" }, el("strong", {}, t("cpu_note") + ": "), best.cpu_note) : null,
        best && best.storage_off && best.storage_off.length
          ? el("p", { class: "note" }, el("strong", {}, t("storage_off") + ": "), best.storage_off.join(", ")) : null),
      el("div", { class: "c-side" },
        missingLine(r),
        el("div", { class: "actions" },
          el("button", { type: "button", class: "btn", onclick: () => set("item", isOpen ? "" : key) },
            isOpen ? t("hide") : t("details")),
          el("label", { class: "check" }, el("input", { type: "checkbox", checked: compare.includes(key),
            onchange: (e) => toggleCompare(key, e.target.checked) }), t("compare")))));
  }
  // one dot per field group of the category: filled = data present, hollow = missing
  function missingLine(r) {
    const cov = (r.entry.derived[r.variant] || {}).coverage || {};
    const miss = missingOf(r), keys = Object.keys(cov);
    const label = miss.length ? `${t("missing")}: ${miss.map((g) => t("grp_" + g)).join(", ")}` : t("complete");
    return el("div", { class: "missing" + (miss.length ? "" : " ok"), title: label, "aria-label": label },
      keys.map((g) => el("span", { class: "dot" + (cov[g] ? " on" : ""), title: t("grp_" + g) })),
      el("span", { class: "frac" }, `${keys.length - miss.length}/${keys.length}`));
  }
  function coverageView() {
    const c = catalog.coverage;
    if (!c) return null;
    const pct = (v, g) => (v[g + "_of"] ? `${Math.floor((100 * v[g]) / v[g + "_of"])}%` : "–");
    return el("details", { class: "coverage" }, el("summary", {}, t("cov_title")),
      table([t("cov_vendor"), t("cov_records"), t("cov_detailed")].concat(c.groups.map((g) => t("grp_" + g))),
        c.vendors.map((v) => [vendorName(v.vendor), v.records, `${v.detailed}${v.ok ? " ✓" : ""}`]
          .concat(c.groups.map((g) => pct(v, g))))),
      el("p", { class: "note" }, t("cov_note", { n: c.min_detailed })));
  }

  // ------------------------------------------------------------------ facets (open filter table)
  function itemHash(key) {
    const p = new URLSearchParams(location.hash.slice(1)); p.set("item", key); return p.toString();
  }
  const KIND = { m2: "M.2", u2: "U.2", sata: "SATA", sas: "SAS", oculink: "OCuLink", slimsas: "SlimSAS", mcio: "MCIO",
                 mini_sas_hd: "Mini-SAS HD", drive_bay: null, other: null };
  const UNIT = { cap_min: (v) => (v >= 1024 ? `${v / 1024} TB` : `${v} GB`), psu_min: (v) => `${v} W`,
                 mts_min: (v) => `${v} MT/s` };
  function facetValue(key, v) {
    switch (key) {
      case "vendor": return vendorName(v);
      case "category": return t("cat_" + v);
      case "chassis": return t("chassis_" + v);
      case "status": return t("st_" + v);
      case "missing": return v === "complete" ? t("complete") : t("grp_" + v);
      case "cpu_gen": case "slot_gen": return "Gen" + v;
      case "ecc": case "npu": case "mem_class": return t(v);
      case "storage_kind": return KIND[v] || t(v === "drive_bay" ? "spec_bays" : "other");
      default:
        if (F.BY_KEY[key].kind === "min") return "≥ " + (UNIT[key] ? UNIT[key](Number(v)) : v);
        return v;
    }
  }
  function toggleFacet(key, value) {
    const act = F.decode(S.f), f = F.BY_KEY[key];
    const cur = act[key] || [];
    if (f.kind === "min") act[key] = cur[0] === value ? [] : [value];
    else act[key] = cur.includes(value) ? cur.filter((x) => x !== value) : cur.concat(value);
    S.f = F.encode(act);
    writeHash(); render();
  }
  function facetPanel() {
    const act = F.decode(S.f), cnt = F.counts(lastBase, act), LIMIT = 14;
    const chips = Object.entries(act).flatMap(([k, vals]) => vals.map((v) =>
      el("button", { type: "button", class: "chip on", onclick: () => toggleFacet(k, v) },
        `${t("f_" + k)}: ${facetValue(k, v)} ✕`)));
    const groups = F.GROUP_ORDER.map((g) => {
      const facets = F.FACETS.filter((f) => f.group === g && cnt[f.key].length);
      if (!facets.length) return null;
      return el("details", { class: "fgroup", open: !closedGroups.has(g),
        ontoggle: (e) => { e.target.open ? closedGroups.delete(g) : closedGroups.add(g); } },
        el("summary", {}, t("g_" + g)),
        el("table", { class: "ftable" }, el("tbody", {}, facets.map((f) => {
          const items = cnt[f.key], more = moreOpen.has(f.key);
          const shown = more ? items : items.slice(0, LIMIT).concat(items.slice(LIMIT).filter((i) => i.on));
          return el("tr", {}, el("th", {}, t("f_" + f.key)),
            el("td", {}, shown.map((i) => el("button", { type: "button", class: "chip" + (i.on ? " on" : ""),
              "aria-pressed": i.on ? "true" : "false", onclick: () => toggleFacet(f.key, i.value) },
              facetValue(f.key, i.value), el("span", { class: "n" }, ` (${i.count})`))),
              items.length > LIMIT ? el("button", { type: "button", class: "chip more",
                onclick: () => { more ? moreOpen.delete(f.key) : moreOpen.add(f.key); render(); } },
                more ? t("less") : `${t("more")} (${items.length - LIMIT})`) : null));
        }))));
    });
    const allClosed = F.GROUP_ORDER.every((g) => closedGroups.has(g));
    return el("section", { class: "facets" },
      el("div", { class: "fbar" },
        el("a", { href: "#results", class: "jump", onclick: (e) => { e.preventDefault();
          const x = document.getElementById("results"); if (x && x.scrollIntoView) x.scrollIntoView({ behavior: "smooth" }); } },
          t("to_results", { n: nResults })),
        chips,
        chips.length ? el("button", { type: "button", class: "chip", onclick: () => { S.f = ""; writeHash(); render(); } }, t("clear_all")) : null,
        el("button", { type: "button", class: "chip fold", onclick: () => {
          if (allClosed) closedGroups.clear(); else F.GROUP_ORDER.forEach((g) => closedGroups.add(g)); render(); } },
          allClosed ? t("expand_all") : t("collapse_all"))),
      groups);
  }

  // ------------------------------------------------------------------ side panel (one model)
  function joinNz(a, sep) { return a.filter((x) => x != null && x !== "" && x !== false).join(sep || " · "); }
  function slotGroups(v) {
    const c = new Map();
    for (const s of v.slots) {
      const k = joinNz([s.electrical_lanes_max != null ? "x" + s.electrical_lanes_max : "x?",
                        s.generation != null ? "Gen" + s.generation : null], " ");
      c.set(k, (c.get(k) || 0) + 1);
    }
    return [...c.entries()].map(([k, n]) => `${n}× ${k}`).join(", ");
  }
  function storageText(v) {
    return (v.storage || []).map((s) => joinNz([`${s.count != null ? s.count + "× " : ""}${KIND[s.kind] || t("other")}`,
      s.pcie_generation || s.pcie_lanes ? joinNz([s.pcie_generation ? "PCIe Gen" + s.pcie_generation : "PCIe",
        s.pcie_lanes ? "x" + s.pcie_lanes : null], " ") : null,
      s.form_factors && s.form_factors.length ? s.form_factors.join("/") : null], " ")).join(", ");
  }
  // factory option list: first 6 inline, the rest behind a toggle
  function optList(items, fmtOne) {
    const parts = (items || []).map(fmtOne).filter(Boolean);
    if (!parts.length) return null;
    if (parts.length <= 6) return parts.join(" · ");
    return el("details", { class: "opts" }, el("summary", {}, parts.slice(0, 6).join(" · ") + " · " + t("more_n", { n: parts.length - 6 })),
      el("div", {}, parts.slice(6).join(" · ")));
  }
  const gpuText = (g) => g.name + (g.kind === "discrete" ? ` (${joinNz([g.memory_gib ? g.memory_gib + " GB" + (g.memory_type ? " " + g.memory_type : "") : null,
    g.power_w ? g.power_w + " W" : null, g.slot_width ? t("slot_wide", { n: g.slot_width }) : null], ", ")})`
    : ` (${joinNz([g.cpu, g.execution_units ? g.execution_units + (/amd|radeon/i.test(g.name) ? " CU" : " EU") : null,
      g.shaders ? g.shaders + " SP" : null, g.max_clock_ghz ? g.max_clock_ghz + " GHz" : null, g.architecture], ", ")})`).replace(" ()", "");
  const psuText = (x) => joinNz([x.watts ? x.watts + " W" : x.name, x.kind === "external" ? t("ext_adapter") : x.kind === "hot_swap" ? "hot-swap" : null,
    x.efficiency_pct ? x.efficiency_pct + "%" : null, x.rating, x.redundant ? t("redundant") : null], ", ");
  function specRows(r) {
    const p = r.entry.record, v = variantOf(r) || {}, m = v.memory || {}, pw = v.power || {};
    const pn = [v.oem_part_number].concat((v.aliases || []).concat(p.aliases || [])
      .filter((a) => a.type === "oem_part_number").map((a) => a.alias));
    const miss = missingOf(r);
    return [
      [t("spec_type"), joinNz([t("cat_" + p.category), v.chassis_type ? t("chassis_" + v.chassis_type) : null,
        v.form_factor && !["TOWER", "RACK", "DESKTOP"].includes(v.form_factor) ? v.form_factor : null])],
      [t("vendor"), vendorName(p.manufacturer)],
      [t("spec_part"), joinNz([...new Set(pn.filter(Boolean))], ", ")],
      [t("spec_socket"), joinNz([v.socket, v.cpu_socket_count ? `${v.cpu_socket_count}× CPU` : null, v.chipset])],
      [t("cpu"), (v.cpu_support || []).map((c) => c.family + (c.pcie_gen ? ` (PCIe Gen${c.pcie_gen})` : "")).join(", ")],
      [t("spec_cpu_opts"), optList(v.cpu_options, (c) => c.name + (c.cores ? ` (${c.cores}C${c.threads ? "/" + c.threads + "T" : ""})` : ""))],
      [t("spec_npu"), v.npu && (v.npu.name || v.npu.tops) ? joinNz([v.npu.name, v.npu.tops ? v.npu.tops + " TOPS" : null]) : null],
      [t("memory"), joinNz([joinNz([m.type, m.ecc === true ? "ECC" : m.ecc === false ? "non-ECC" : null], " "),
        m.dimm_slots ? `${m.dimm_slots} DIMM` : null, m.channels_per_cpu ? t("spec_channels", { n: m.channels_per_cpu }) : null,
        m.max_capacity_gib ? `max. ${m.max_capacity_gib} GiB` : null,
        m.max_module_gib ? `${t("per_dimm_max")} ${m.max_module_gib} GiB` : null,
        m.speeds_mts && m.speeds_mts.length > 1 ? m.speeds_mts.join(" / ") + " MT/s" : m.max_mts ? `${m.max_mts} MT/s` : null,
        (m.supported_module_types || []).join("/") || null,
        m.module_sizes_gib && m.module_sizes_gib.length ? t("spec_modules", { s: m.module_sizes_gib.map((x) => x + " GB").join(" / ") }) : null,
        m.bandwidth_gbs ? `${m.bandwidth_gbs} GB/s` : null])],
      [t("slots"), v.slots && v.slots.length ? slotGroups(v) : null],
      [t("spec_storage"), storageText(v)],
      [t("spec_raid"), optList(v.raid, (x) => x.name)],
      [t("spec_bays"), optList(v.bays, (x) => x.name)],
      [t("max_gpus"), v.gpu && joinNz([v.gpu.max_gpu_count, v.gpu.auxiliary_connectors], ", ")],
      [t("spec_igpu"), optList((v.gpu_options || []).filter((g) => g.kind === "integrated"), gpuText)],
      [t("spec_gpu_opts"), optList((v.gpu_options || []).filter((g) => g.kind !== "integrated"), gpuText)],
      [t("spec_psu"), (v.psu_options || []).length ? optList(v.psu_options, psuText) : joinNz([pw.max_psu_w ? `max. ${pw.max_psu_w} W` : null,
        pw.psu_watts && pw.psu_watts.length ? pw.psu_watts.map((w) => w + " W").join(" / ") : null, pw.psu_type])],
      ...["front", "rear", "side", "internal", null].map((loc) => {
        const rows = (v.ports || []).filter((x) => (x.location || null) === loc);
        return rows.length ? [t("spec_ports") + (loc ? " – " + t("port_" + loc) : ""), optList(rows, (x) =>
          `${x.count ? x.count + "× " : ""}${x.name}` + (x.standard && !x.name.includes(x.standard) ? ` (${x.standard})` : ""))] : null;
      }).filter(Boolean),
      [t("spec_net"), optList(v.network, (x) => x.name)],
      [t("spec_mgmt"), optList(v.management, (x) => x.name)],
      [t("spec_tpm"), v.tpm],
      [t("spec_other"), optList(v.other_hardware, (x) => x.name)],
      [t("spec_configs"), optList(configsOf(r), (c) => c.part_number
        + ((c.name || c.cpu) ? ": " + joinNz([c.name, c.cpu, c.memory, c.storage, c.gpu, c.psu, c.os, c.region], ", ") : "")
        + (c.status === "rejected" ? ` (${t("cfg_rejected")})` : c.status !== "source_supported" ? ` (${t("cfg_unverified")})` : ""))],
      [t("spec_dims"), joinNz([v.dimensions_mm, v.weight_kg ? `${v.weight_kg} kg` : null])],
      [t("lifecycle"), joinNz([p.release_year, p.lifecycle_status && p.lifecycle_status !== "unknown" ? t("lc_" + p.lifecycle_status) : null])],
      ...(v.notes ? [[t("spec_notes"), v.notes]] : []),
      [t("missing"), miss.length ? miss.map((g) => t("grp_" + g)).join(", ") : t("complete")],
      // fields this product cannot have (export: derived.not_applicable = {field: reason}); never counted as missing
      [t("not_applicable"), Object.values((r.entry.derived[r.variant] || {}).not_applicable || {}).map((w) => t("na_" + w)).join(", ") || null],
    ];
  }
  function panel(key) {
    const r = currentRows.find((x) => keyOf(x) === key) || rows.find((x) => keyOf(x) === key);
    if (!r) return null;
    const p = r.entry.record, multi = p.variants.length > 1;
    const close = () => set("item", "");
    return el("div", { class: "drawer-wrap", onclick: (e) => { if (e.target.classList.contains("drawer-wrap")) close(); } },
      el("aside", { class: "drawer", role: "dialog", "aria-label": p.canonical_model },
        el("header", {},
          el("button", { type: "button", class: "small close", onclick: close, "aria-label": t("hide") }, "✕"),
          el("h2", {}, p.canonical_model, multi ? el("small", {}, " · " + r.variant) : null),
          el("div", { class: "meta" }, vendorName(p.manufacturer), " · ", t("cat_" + p.category),
            r.entry.draft ? [" ", badge(t("draft"), "draft")] : null)),
        el("table", { class: "spec" }, el("tbody", {}, specRows(r).map(([a, b]) =>
          el("tr", { class: b == null || b === "" ? "nd" : "" }, el("th", {}, a), el("td", {}, b == null || b === "" ? t("no_data") : b))))),
        marketLinks(r),
        details(r)));
  }

  // ------------------------------------------------------------------ details
  function table(head, body) {
    return el("div", { class: "scroll" }, el("table", {}, el("thead", {}, el("tr", {}, head.map((h) => el("th", {}, h)))),
      el("tbody", {}, body.map((row) => el("tr", {}, row.map((c) => el("td", {}, c)))))));
  }
  function details(r) {
    const p = r.entry.record, v = variantOf(r), d = r.entry.derived[r.variant];
    const ev = (r.entry.evidence[r.variant] || []);
    const best = r.best;
    const slotRows = v.slots.map((s) => {
      const width = [s.max_card_width ? t("slot_wide", { n: s.max_card_width }) : null,
                     s.card_length ? t("len_" + s.card_length) : null].filter(Boolean).join(", ");
      return [s.label, fmt(s.generation), (s.electrical_lanes_max != null ? "x" + s.electrical_lanes_max : t("unknown"))
                + (s.bifurcation && s.bifurcation.length ? ` (${s.bifurcation.map((b) => (b === "none" ? t("no_bifurcation") : b)).join(", ")})` : ""),
              s.physical_width != null ? "x" + s.physical_width : t("unknown"),
              s.upstream_type + (s.connector_type !== "cem" ? ` (${s.connector_type})` : ""),
              s.cpu_index != null ? "CPU" + (s.cpu_index + 1) : t("none"), fmt(s.power_w), width || t("none")];
    });
    const why = !best ? [] : best.slots.filter((s) => s.meets !== true && s.reasons.length)
      .map((s) => el("li", {}, `${s.label}: ${s.reasons.join("; ")}`));
    const links = p.sources.map((s) => el("li", {}, el("a", { href: s.url, target: "_blank", rel: "noopener noreferrer" },
      s.title || s.url), ` (${s.source_type})`));
    const evRows = ev.filter((c) => c.quote || c.status === "human_verified").map((c) => [
      c.field, c.value == null ? t("none") : typeof c.value === "object" ? JSON.stringify(c.value) : String(c.value),
      c.status === "unverified" && c.quote ? t("pending") : t("ev_" + c.status) || c.status,
      el("span", {}, c.quote ? `“${c.quote}” ` : "",
        c.link ? el("a", { href: c.link, target: "_blank", rel: "noopener noreferrer" }, `p.${c.page}`) : null)]);
    const cpus = (d.cpu_families || []).map((c) => el("li", {}, c.family + (c.pcie_gen ? ` · PCIe Gen${c.pcie_gen}` : "")));
    return el("section", { class: "details" },
      el("h4", {}, t("slots")),
      table([t("col_slot"), t("col_gen"), t("col_lanes"), t("col_phys"), t("col_up"), t("col_cpu"), t("col_power"),
             t("col_width")], slotRows),
      best ? el("h4", {}, `${t("topology")}: ${best.name}`) : null,
      why.length ? el("div", {}, el("strong", {}, t("reasons") + ":"), el("ul", {}, why)) : null,
      cpus.length ? [el("h4", {}, t("cpu")), el("ul", {}, cpus)] : null,
      el("h4", {}, t("sources")), el("ul", {}, links),
      evRows.length ? [el("h4", {}, t("evidence")),
        table([t("col_field"), t("col_value"), t("col_status"), t("col_quote")], evRows)] : null,
      REPO ? el("p", {}, el("a", { href: `${REPO}/issues/new?template=${ISSUE_FORM[S.lang]}&title=` +
        encodeURIComponent(`[data] ${p.id}: `), target: "_blank", rel: "noopener noreferrer" }, t("report"))) : null);
  }

  // ------------------------------------------------------------------ compare
  function toggleCompare(key, on) {
    const i = compare.indexOf(key);
    if (on && i < 0) { compare.push(key); if (compare.length > 4) compare.shift(); }
    if (!on && i >= 0) compare.splice(i, 1);
    render();
  }
  function compareView(all) {
    if (!compare.length) return null;
    const byKey = new Map(all.map((r) => [keyOf(r), r]));
    const sel = compare.map((k) => byKey.get(k)).filter(Boolean);
    if (!sel.length) return null;
    const lines = [
      [t("vendor"), (r) => vendorName(r.entry.record.manufacturer)],
      [t("category"), (r) => t("cat_" + r.entry.record.category)],
      [t("min_evidence"), (r) => (r.best ? t("ev_" + evName(r.evidence)) : t("none"))],
      [t("counted"), (r) => (r.best && r.best.slots.filter((s) => r.best.counted.includes(s.label)).map(slotSummary)
        .join(", ")) || t("none")],
      [t("requirements"), (r) => (r.best && r.best.requirements.join("; ")) || t("none")],
    ];
    const factKeys = [t("sockets"), t("memory"), t("max_gpus"), t("psu"), t("form_factor"), t("lifecycle")];
    return el("section", { class: "compare" },
      el("h2", {}, t("compare_n", { n: sel.length }),
        el("button", { type: "button", class: "small", onclick: () => { compare.length = 0; render(); } }, t("clear"))),
      table([""].concat(sel.map((r) => r.entry.record.canonical_model)),
        lines.map(([label, f]) => [label].concat(sel.map(f)))
          .concat(factKeys.map((k) => [k].concat(sel.map((r) => (facts(r).find(([a]) => a === k) || [, t("none")])[1]))))));
  }

  // ------------------------------------------------------------------ page
  function render() {
    document.documentElement.lang = S.lang;
    document.title = t("title");
    const res = results();
    const buckets = S.browse ? ["browse"] : ["match", "conditional", "unknown"];
    const all = buckets.flatMap((b) => res[b]);
    // compare also works for items outside the current result list
    let pool;
    if (S.browse) pool = browseRows(rows);
    else {
      const everything = E.search(rows, { min_slots: S.min_slots, min_lanes: S.min_lanes, min_gen: S.min_gen, mode: S.mode,
        direct_cpu_only: !!S.direct, min_evidence: 0 }, { include_conditional: true, include_unknown: true });
      pool = ["match", "conditional", "unknown"].flatMap((b) => everything[b]);
    }
    currentRows = all;
    nResults = all.length;
    const main = el("main", {},
      S.browse ? coverageView() : null,
      facetPanel(),
      compareView(pool),
      el("p", { class: "count", id: "results" }, all.length ? t("results", { n: all.length }) : t("no_results")),
      buckets.filter((b) => res[b].length).map((b) =>
        el("section", { class: "bucket" }, el("h2", {}, `${t("bucket_" + b)} (${res[b].length})`), res[b].map(card))));
    const app = document.getElementById("app");
    const focused = document.activeElement && document.activeElement.type === "search";
    app.replaceChildren(header(), el("div", { class: "layout" }, renderFilters(), main), footer(), S.item ? panel(S.item) : null);
    document.body.classList.toggle("noscroll", !!S.item);
    if (focused) { const s = app.querySelector("input[type=search]"); s.focus(); s.setSelectionRange(s.value.length, s.value.length); }
  }
  // theme: auto (system) / light / dark, remembered in this browser only
  const THEMES = [["auto", "◐"], ["light", "☀"], ["dark", "☾"]];
  function theme() { try { return localStorage.getItem("hwdb-theme") || "auto"; } catch (_) { return "auto"; } }
  function applyTheme(v) {
    if (v === "auto") delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = v;
  }
  function setTheme(v) { try { localStorage.setItem("hwdb-theme", v); } catch (_) { /* private mode */ } applyTheme(v); render(); }
  function header() {
    const c = catalog.counts, th = theme();
    return el("header", { class: "top" },
      el("div", { class: "brand" }, el("h1", {}, t("title"), " ", el("span", { class: "beta", title: t("beta_hint") }, t("beta"))),
        el("p", { class: "info" }, t("catalog_info", { v: catalog.catalog_version, p: c.products, d: c.drafts || 0 }))),
      el("input", { type: "search", class: "bigsearch", placeholder: t("search_ph"), "aria-label": t("search"), value: S.text,
        oninput: debounce((e) => set("text", e.target.value), 200) }),
      el("div", { class: "tools" },
        el("nav", { class: "seg theme", "aria-label": t("theme") }, THEMES.map(([v, icon]) =>
          el("button", { type: "button", class: v === th ? "on" : "", title: t("theme_" + v), "aria-label": t("theme_" + v),
            onclick: () => setTheme(v) }, icon))),
        el("nav", { class: "seg lang" }, LANGS.map((l) =>
          el("button", { type: "button", class: l === S.lang ? "on" : "", onclick: () => set("lang", l) }, l.toUpperCase())))));
  }
  function footer() {
    return el("footer", {}, t("footer"), REPO ? [" ", el("a", { href: REPO, target: "_blank", rel: "noopener noreferrer" }, "GitHub")] : null);
  }

  // ------------------------------------------------------------------ boot
  readHash();
  applyTheme(theme());
  const app = document.getElementById("app");
  app.textContent = t("loading");
  fetch("catalog.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((data) => { catalog = data; rows = E.rowsOf(data); render(); })
    .catch((e) => { console.error(e); app.textContent = t("load_error"); });
  window.addEventListener("hashchange", () => { readHash(); if (catalog) render(); });
  window.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.item) set("item", ""); });
})();
