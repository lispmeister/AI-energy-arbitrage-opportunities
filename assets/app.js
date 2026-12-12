(function () {
"use strict";

// ---------- constants ----------
var TYPE_LABEL = {
  "1_coal_plant": "Coal plant", "2_aluminum_smelter": "Aluminum smelter", "3_steel_mill": "Steel mill",
  "4_gas_oil_plant": "Gas / oil plant", "5_nuclear_plant": "Nuclear plant", "6_pulp_paper_mill": "Pulp & paper mill",
  "7_chemical_chlor_alkali": "Chemical / chlor-alkali", "8_refinery": "Refinery", "9_cement_plant": "Cement plant",
  "10_auto_heavy_mfg": "Auto / heavy manufacturing", "18_wind_congested": "Wind (low-output proxy)", "19_solar_curtailed": "Solar (low-output proxy)"
};
var FAMILY_OF = {
  "1_coal_plant": "coal", "4_gas_oil_plant": "gas", "5_nuclear_plant": "nuclear", "2_aluminum_smelter": "metals", "3_steel_mill": "metals",
  "6_pulp_paper_mill": "industry", "7_chemical_chlor_alkali": "industry", "8_refinery": "industry", "9_cement_plant": "industry",
  "10_auto_heavy_mfg": "industry", "18_wind_congested": "wind", "19_solar_curtailed": "solar"
};
var FAMILIES = [
  { k: "coal", label: "Coal", color: "#e4572e" }, { k: "gas", label: "Gas / oil", color: "#f6ae2d" },
  { k: "nuclear", label: "Nuclear", color: "#9b5de5" }, { k: "metals", label: "Aluminum & steel", color: "#00b4d8" },
  { k: "industry", label: "Other industry", color: "#8d99ae" }, { k: "wind", label: "Wind", color: "#2ec4b6" },
  { k: "solar", label: "Solar", color: "#ff70a6" }
];
var FAM = {}; FAMILIES.forEach(function (f) { FAM[f.k] = f; });
var GRADES = [{ k: "A", color: "#22c55e" }, { k: "B", color: "#3b82f6" }, { k: "C", color: "#f59e0b" }, { k: "D", color: "#94a3b8" }];
var GCOL = {}; GRADES.forEach(function (g) { GCOL[g.k] = g.color; });
var STATUS_GROUPS = [
  { k: "full", label: "Fully retired", statuses: ["retired_full"] },
  { k: "partial", label: "Partly retired", statuses: ["retired_partial"] },
  { k: "planned", label: "Retirement planned", statuses: ["retiring_planned"] },
  { k: "industrial", label: "Industrial closure signal", statuses: ["closure_signal_stopped_reporting", "idled_per_usgs", "acquired_in_redevelopment"] },
  { k: "proxy", label: "Low-output wind/solar", statuses: ["operating_low_cf_proxy"] }
];
var STATUS_LABEL = {
  retired_full: "Fully retired", retired_partial: "Partly retired (plant still runs)", retiring_planned: "Retirement planned 2026-30",
  closure_signal_stopped_reporting: "Industrial: stopped reporting to EPA", idled_per_usgs: "Idled per USGS",
  acquired_in_redevelopment: "Acquired, in redevelopment", operating_low_cf_proxy: "Operating, low capacity factor"
};
var STATUS_GROUP_OF = {}; STATUS_GROUPS.forEach(function (g) { g.statuses.forEach(function (s) { STATUS_GROUP_OF[s] = g.k; }); });
var BASIS_LABEL = {
  retired_plant_nameplate: "retired nameplate, a proxy for past injection", planned_retirement_nameplate: "nameplate of units planned to retire",
  operating_nameplate: "operating nameplate", psc_filing: "regulator filing", retired_and_planned_nameplate: "retired and planned nameplate"
};
var ISO_ORDER = ["PJM", "MISO", "ERCOT", "CAISO", "SPP", "ISO-NE", "NYISO", "Non-RTO", "Unmapped"];

var $ = function (id) { return document.getElementById(id); };
var fmt = function (n) { return Math.round(n).toLocaleString("en-US"); };
var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
var cssVar = function (n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); };
var famOf = function (s) { return FAMILY_OF[s.t] || "industry"; };

var DATA, SOURCES, META, BUNDLES, STATES_GJ, SITES;
var filt = { types: new Set(), grades: new Set(), status: new Set(), isos: new Set(), state: "all", mwMin: 0, mwMax: Infinity, noMw: true, colorBy: "type", bundles: false };
var statesLayer, map, markerLayer, bundleLayer, renderer, charts = {};

function fetchJson(u) { return fetch(u).then(function (r) { if (!r.ok) throw new Error(u + " " + r.status); return r.json(); }); }

Promise.all([fetchJson("data/sites.json"), fetchJson("data/meta.json"), fetchJson("data/bundles.json"), fetchJson("data/us-states.geojson")])
  .then(function (res) {
    DATA = res[0]; SOURCES = DATA.sources; SITES = DATA.sites; META = res[1]; BUNDLES = res[2]; STATES_GJ = res[3];
    SITES.forEach(function (s) { s._fam = famOf(s); s._sg = STATUS_GROUP_OF[s.s] || "industrial"; });
    init();
  })
  .catch(function (e) { console.error(e); document.body.insertAdjacentHTML("afterbegin", '<p style="padding:20px;color:#f66">Could not load site data: ' + esc(e.message) + "</p>"); });

function init() {
  setupTheme(); buildHero(); buildFilters(); buildMap(); buildBundles(); buildCharts(); buildTable(); buildFooter();
  applyFilters();
  window.__ready = true;
}

// ---------- theme ----------
function setupTheme() {
  $("theme-toggle").addEventListener("click", function () {
    var t = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", t); localStorage.setItem("theme", t);
    drawHero(); if (statesLayer) statesLayer.setStyle(stateStyle()); drawBundles(); if (charts.iso) { applyChartTheme(); updateCharts(); }
  });
}

// ---------- hero ----------
function countUp(el, to) {
  var t0 = performance.now(), d = 900;
  function step(t) { var p = Math.min(1, (t - t0) / d); el.textContent = fmt(to * (1 - Math.pow(1 - p, 3))); if (p < 1) requestAnimationFrame(step); }
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) el.textContent = fmt(to); else requestAnimationFrame(step);
}
function buildHero() {
  var gcount = {}, gmw = {};
  SITES.forEach(function (s) { gcount[s.g] = (gcount[s.g] || 0) + 1; gmw[s.g] = (gmw[s.g] || 0) + (s.mw || 0); });
  var tiles = [
    [META.total_sites, "candidate sites", ""], [META.total_mw / 1000, "listed nameplate, upper bound", "GW"],
    [META.firm_mw / 1000, "in " + META.firm_sites + " fully retired plants with nothing left on site", "GW"],
    [META.singles_ge_500, "single retired sites of 500 MW or more", "hl"], [BUNDLES.length, "zone bundles that reach 500 MW from small sites", "hl"]
  ];
  var box = $("hero-stats");
  tiles.forEach(function (t) {
    var d = document.createElement("div"); d.className = "stat" + (t[2] === "hl" ? " hl" : "");
    d.innerHTML = "<b></b><span>" + esc(t[1]) + "</span>"; box.appendChild(d);
    var b = d.firstChild;
    if (t[2] === "GW") { b.textContent = "0"; var el = document.createElement("small"); }
    countUp(b, t[0]);
    if (t[2] === "GW") { var u = document.createElement("small"); u.textContent = " GW"; u.style.cssText = "font-size:.55em;font-weight:500;margin-left:2px"; b.parentNode.insertBefore(u, b.nextSibling); b.style.display = "inline"; }
  });
  var gdesc = { A: "regulator filing", B: "retired, grid-corroborated", C: "partial / planned / uncorroborated", D: "inferred or MW unknown" };
  $("hero-grades").innerHTML = GRADES.map(function (g) {
    return '<span class="gpill"><i style="background:' + g.color + '">' + g.k + "</i>" + fmt(gcount[g.k] || 0) + " sites · " + gdesc[g.k] + "</span>";
  }).join("");
  drawHero(); window.addEventListener("resize", drawHero);
}

function albers(lon, lat) {
  var r = Math.PI / 180, p1 = 29.5 * r, p2 = 45.5 * r, p0 = 37.5 * r, l0 = -96 * r;
  var n = (Math.sin(p1) + Math.sin(p2)) / 2, C = Math.cos(p1) * Math.cos(p1) + 2 * n * Math.sin(p1);
  var rho0 = Math.sqrt(C - 2 * n * Math.sin(p0)) / n, rho = Math.sqrt(C - 2 * n * Math.sin(lat * r)) / n, th = n * (lon * r - l0);
  return [rho * Math.sin(th), -(rho0 - rho * Math.cos(th))];
}
function drawHero() {
  var cv = $("hero-canvas"), box = cv.parentNode, w = box.clientWidth, h = box.clientHeight, dpr = window.devicePixelRatio || 1;
  cv.width = w * dpr; cv.height = h * dpr; var c = cv.getContext("2d"); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, w, h);
  var polys = [];
  STATES_GJ.features.forEach(function (f) {
    var g = f.geometry, ps = g.type === "Polygon" ? [g.coordinates] : g.coordinates;
    ps.forEach(function (p) { polys.push(p.map(function (ring) { return ring.map(function (pt) { return albers(pt[0], pt[1]); }); })); });
  });
  var x0 = 1e9, x1 = -1e9, y0 = 1e9, y1 = -1e9;
  polys.forEach(function (p) { p[0].forEach(function (q) { x0 = Math.min(x0, q[0]); x1 = Math.max(x1, q[0]); y0 = Math.min(y0, q[1]); y1 = Math.max(y1, q[1]); }); });
  var wide = w > 900, mw_ = wide ? w * 0.62 : w * 0.96, mh_ = h * 0.82;
  var sc = Math.min(mw_ / (x1 - x0), mh_ / (y1 - y0));
  var ox = wide ? w - mw_ * 0.5 - (x1 - x0) * sc * 0.5 - 10 : (w - (x1 - x0) * sc) / 2, oy = (h - (y1 - y0) * sc) / 2 + (wide ? 20 : 60);
  var P = function (q) { return [ox + (q[0] - x0) * sc, oy + (q[1] - y0) * sc]; };
  c.lineWidth = 1; c.strokeStyle = cssVar("--landline"); c.fillStyle = cssVar("--land"); c.globalAlpha = wide ? 0.9 : 0.55;
  polys.forEach(function (p) { c.beginPath(); p.forEach(function (ring) { ring.forEach(function (q, i) { var a = P(q); i ? c.lineTo(a[0], a[1]) : c.moveTo(a[0], a[1]); }); c.closePath(); }); c.fill(); c.stroke(); });
  c.globalAlpha = 1;
  var dark = document.documentElement.getAttribute("data-theme") === "dark";
  c.globalCompositeOperation = dark ? "lighter" : "source-over";
  SITES.filter(function (s) { return s.la != null; }).sort(function (a, b) { return (b.mw || 0) - (a.mw || 0); }).forEach(function (s) {
    var q = P(albers(s.lo, s.la)); if (q[0] < -50) return;
    var r = 1.6 + Math.sqrt(s.mw || 20) * (wide ? 0.12 : 0.08), col = FAM[s._fam].color;
    var g = c.createRadialGradient(q[0], q[1], 0, q[0], q[1], r * 2.6);
    g.addColorStop(0, col + (dark ? "cc" : "dd")); g.addColorStop(0.4, col + (dark ? "55" : "88")); g.addColorStop(1, col + "00");
    c.fillStyle = g; c.beginPath(); c.arc(q[0], q[1], r * 2.6, 0, 7); c.fill();
  });
  c.globalCompositeOperation = "source-over";
}

// ---------- filters ----------
function chip(parent, label, color, on, cb) {
  var b = document.createElement("button"); b.className = "chip" + (on ? " on" : ""); b.type = "button";
  b.style.setProperty("--c", color || "var(--accent)"); b.innerHTML = "<i></i>" + esc(label);
  b.addEventListener("click", function () { b.classList.toggle("on"); cb(b.classList.contains("on")); applyFilters(); });
  parent.appendChild(b); return b;
}
function toggleSet(set, key) { return function (on) { on ? set.add(key) : set.delete(key); }; }
var chipEls = [];
function buildFilters() {
  var types = Object.keys(TYPE_LABEL).sort(function (a, b) { return parseInt(a) - parseInt(b); });
  types.forEach(function (t) { filt.types.add(t); chipEls.push(chip($("f-type"), TYPE_LABEL[t], FAM[FAMILY_OF[t]].color, true, toggleSet(filt.types, t))); });
  GRADES.forEach(function (g) { filt.grades.add(g.k); chipEls.push(chip($("f-grade"), "Grade " + g.k, g.color, true, toggleSet(filt.grades, g.k))); });
  STATUS_GROUPS.forEach(function (g) { filt.status.add(g.k); chipEls.push(chip($("f-status"), g.label, null, true, toggleSet(filt.status, g.k))); });
  ISO_ORDER.forEach(function (i) { filt.isos.add(i); chipEls.push(chip($("f-iso"), i, null, true, toggleSet(filt.isos, i))); });
  var states = {}; SITES.forEach(function (s) { if (s.st) states[s.st] = 1; });
  $("f-state").innerHTML = '<option value="all">All states</option>' + Object.keys(states).sort().map(function (s) { return '<option value="' + s + '">' + s + "</option>"; }).join("");
  $("f-state").addEventListener("change", function (e) { filt.state = e.target.value; applyFilters(); });
  $("f-mwmin").addEventListener("input", function (e) { filt.mwMin = parseFloat(e.target.value) || 0; applyFilters(); });
  $("f-mwmax").addEventListener("input", function (e) { var v = parseFloat(e.target.value); filt.mwMax = isNaN(v) ? Infinity : v; applyFilters(); });
  $("f-nomw").addEventListener("change", function (e) { filt.noMw = e.target.checked; applyFilters(); });
  $("f-bundles").addEventListener("change", function (e) { filt.bundles = e.target.checked; drawBundles(); });
  [].forEach.call($("colorby").children, function (b) {
    b.addEventListener("click", function () {
      [].forEach.call($("colorby").children, function (x) { x.classList.remove("on"); }); b.classList.add("on"); filt.colorBy = b.dataset.v; applyFilters();
    });
  });
  $("f-reset").addEventListener("click", function () {
    chipEls.forEach(function (c) { c.classList.add("on"); });
    Object.keys(TYPE_LABEL).forEach(function (t) { filt.types.add(t); }); GRADES.forEach(function (g) { filt.grades.add(g.k); });
    STATUS_GROUPS.forEach(function (g) { filt.status.add(g.k); }); ISO_ORDER.forEach(function (i) { filt.isos.add(i); });
    filt.state = "all"; $("f-state").value = "all"; filt.mwMin = 0; $("f-mwmin").value = 0; filt.mwMax = Infinity; $("f-mwmax").value = "";
    filt.noMw = true; $("f-nomw").checked = true; applyFilters();
  });
}
function passes(s) {
  if (!filt.types.has(s.t) || !filt.grades.has(s.g) || !filt.status.has(s._sg)) return false;
  if (!filt.isos.has(s.iso || "Unmapped")) return false;
  if (filt.state !== "all" && s.st !== filt.state) return false;
  if (s.mw == null) return filt.noMw;
  return s.mw >= filt.mwMin && s.mw <= filt.mwMax;
}

// ---------- map ----------
function stateStyle() { return { color: cssVar("--landline"), weight: 0.8, fillColor: cssVar("--land"), fillOpacity: 1 }; }
function buildMap() {
  map = L.map("map", { preferCanvas: true, zoomSnap: 0.25, minZoom: 2, maxZoom: 11, zoomControl: true, worldCopyJump: false });
  map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>');
  map.attributionControl.addAttribution('State outlines: US Census via <a href="https://github.com/topojson/us-atlas">us-atlas</a> · Sites: EIA, EPA, HIFLD, USGS');
  statesLayer = L.geoJSON(STATES_GJ, { interactive: false, style: stateStyle }).addTo(map);
  var US = [[24.5, -125], [49.5, -66.5]];
  map.fitBounds(US);
  map.setMaxBounds([[5, -180], [75, -40]]);
  map.whenReady(function () { setTimeout(function () { map.invalidateSize(); map.fitBounds(US); }, 50); });
  window.__map = map;
  renderer = L.canvas({ padding: 0.5 });
  markerLayer = L.layerGroup().addTo(map); bundleLayer = L.layerGroup().addTo(map);
  window.addEventListener("resize", function () { map.invalidateSize(); });
}
function colorOf(s) { return filt.colorBy === "grade" ? GCOL[s.g] : FAM[s._fam].color; }
function radiusOf(s) { return s.mw == null ? 3.5 : 3 + Math.sqrt(s.mw) * 0.24; }
var markerById = {};
function drawMarkers(list) {
  markerLayer.clearLayers(); markerById = {};
  list.filter(function (s) { return s.la != null; }).sort(function (a, b) { return (b.mw || 0) - (a.mw || 0); }).forEach(function (s) {
    var col = colorOf(s), hollow = s.mw == null;
    var m = L.circleMarker([s.la, s.lo], { renderer: renderer, radius: radiusOf(s), color: col, weight: hollow ? 1.5 : 1, opacity: hollow ? 0.9 : 0.95, fillColor: col, fillOpacity: hollow ? 0.08 : 0.55 });
    m.bindTooltip(esc(s.n) + (s.mw != null ? " · " + fmt(s.mw) + " MW" : ""), { direction: "top", offset: [0, -4] });
    m.bindPopup(function () { return popupHtml(s); }, { maxWidth: 360 });
    m.addTo(markerLayer); markerById[s.id] = m;
  });
}
function popupHtml(s) {
  var kv = function (k, v) { return v == null || v === "" ? "" : "<dt>" + k + "</dt><dd>" + v + "</dd>"; };
  var dist = function (km, n) { return km == null ? null : km + " km" + (n ? " (" + esc(n) + ")" : ""); };
  var mwtxt = s.mw != null ? "<b>" + fmt(s.mw) + " MW</b> <span class='small'>(" + esc(BASIS_LABEL[s.mb] || s.mb || "basis n/a") + (s.mc ? "; MW grade " + esc(s.mc) : "") + ")</span>" : "unknown (no MW in bulk data)";
  var srcs = (s.src || []).map(function (i) { return esc(SOURCES[i]); }).join("; ");
  var closed = s.cy ? s.cy : (s.pr ? "planned " + s.pr : null);
  var h = '<div class="pop"><h4>' + esc(s.n) + '</h4><div class="badges"><span class="badge g" style="background:' + GCOL[s.g] + '">Grade ' + s.g + "</span>" +
    '<span class="badge" style="border-color:' + FAM[s._fam].color + '">' + esc(TYPE_LABEL[s.t]) + "</span><span class=\"badge\">" + esc(STATUS_LABEL[s.s] || s.s) + "</span></div><dl>" +
    kv("Capacity", mwtxt) + kv("Location", esc([s.co && s.co + " Co.", s.st].filter(Boolean).join(", "))) +
    kv("ISO / RTO", esc(s.iso || "Unmapped (no balancing authority match)") + (s.bp ? " <span class='small'>(proxy from nearest plant)</span>" : "") + (s.ba ? " · BA " + esc(s.ba) : "")) +
    kv("Last operator", esc(s.op)) + kv("Built", s.by) + kv("Closed", closed) +
    kv("Still operating", s.omw ? fmt(s.omw) + " MW on site" : null) + kv("Planned retire", s.tmw ? fmt(s.tmw) + " MW (2026-30)" : null) +
    kv("New units planned", s.nmw ? '<span class="flag">' + fmt(s.nmw) + " MW (repower signal)</span>" : null) +
    kv("EIA grid voltage", s.kv ? s.kv + " kV" : null) + kv("Nearest substation", dist(s.sk, s.sn)) + kv("Max substation kV within 5 km", s.skv ? s.skv + " kV" : null) +
    kv("Max line kV within 2 km", s.lkv ? s.lkv + " kV" : null) + kv("Nearest line", dist(s.lk)) +
    kv("Capacity factor 2025", s.cf != null ? Math.round(s.cf * 100) + "%" + (s.cfp != null ? " (percentile " + Math.round(s.cfp * 100) + " in ISO)" : "") : null) +
    kv("Peak GHG", s.ghg ? fmt(s.ghg) + " tCO2e" + (s.gy ? " (last reported " + s.gy + ")" : "") : null) +
    kv("Deal status", esc((s.ds || "").replace(/_/g, " "))) + "</dl>" +
    (s.why ? '<p class="why"><b>Why grade ' + s.g + ":</b> " + esc(s.why) + "</p>" : "") +
    (s.pp ? '<p class="why flag">Needs paper-record check.</p>' : "") +
    '<p class="small" style="margin:8px 0 0">Sources: ' + srcs + ' · ID ' + esc(s.id) + "</p>" +
    '<div class="links"><a target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=' + s.la + "&mlon=" + s.lo + "#map=14/" + s.la + "/" + s.lo + '">OpenStreetMap</a>' +
    '<a target="_blank" rel="noopener" href="https://www.google.com/maps/@' + s.la + "," + s.lo + ',1200m/data=!3m1!1e3">Satellite</a></div></div>';
  return h;
}
function renderLegend() {
  var items = filt.colorBy === "grade" ? GRADES.map(function (g) { return [g.color, "Grade " + g.k]; }) : FAMILIES.map(function (f) { return [f.color, f.label]; });
  $("legend").innerHTML = items.map(function (i) { return '<span><i style="background:' + i[0] + '"></i>' + i[1] + "</span>"; }).join("") + "<span>○ no MW</span>";
}
var current = [];
function applyFilters() {
  current = SITES.filter(passes);
  drawMarkers(current); renderLegend();
  var mw = current.reduce(function (a, s) { return a + (s.mw || 0); }, 0);
  $("map-count").innerHTML = "Showing <b>" + fmt(current.length) + "</b> of " + fmt(SITES.length) + " sites · <b>" + (mw / 1000).toFixed(1) + " GW</b> listed nameplate";
  if (charts.iso) updateCharts();
}

// ---------- bundles ----------
var focusBundle = null;
function buildBundles() {
  $("bundle-intro").textContent = "119 single retired sites top 500 MW on paper, but they are the first to be sold or reused. A more robust path is to bundle smaller plants in one grid zone. Five zones reach 500 MW this way, with 2 to 4 sites each.";
  var grid = $("bundle-grid");
  BUNDLES.forEach(function (b, i) {
    var d = document.createElement("div"); d.className = "bcard"; d.tabIndex = 0;
    var maxmw = 700, pct = Math.min(100, b.mw / maxmw * 100), tgt = 500 / maxmw * 100;
    d.innerHTML = "<h3>" + esc(b.zone) + '</h3><div class="mw">' + fmt(b.mw) + " <small>MW · " + b.members.length + " sites</small></div>" +
      '<div class="meter" title="500 MW target marker"><i style="width:' + pct + '%"></i><u style="left:' + tgt + '%"></u></div>' +
      "<ul>" + b.members.map(function (m) { return "<li><span>" + esc(m.n) + ", " + esc(m.st) + "</span><span>" + fmt(m.mw) + " MW · " + esc(m.g) + "</span></li>"; }).join("") + "</ul>" +
      '<div class="small">Within ' + b.spread_km + ' km of the anchor</div><div class="go">Show on map →</div>';
    var go = function () { focusBundle = i; $("f-bundles").checked = true; filt.bundles = true; drawBundles(); document.getElementById("map-section").scrollIntoView(); };
    d.addEventListener("click", go); d.addEventListener("keydown", function (e) { if (e.key === "Enter") go(); });
    grid.appendChild(d);
  });
}
function drawBundles() {
  bundleLayer.clearLayers();
  if (!filt.bundles) { focusBundle = null; return; }
  var all = [];
  BUNDLES.forEach(function (b, i) {
    var dim = focusBundle != null && focusBundle !== i, pts = b.members.map(function (m) { return [m.la, m.lo]; });
    var col = dim ? "#888" : cssVar("--accent2");
    var cx = pts.reduce(function (a, p) { return a + p[0]; }, 0) / pts.length, cy = pts.reduce(function (a, p) { return a + p[1]; }, 0) / pts.length;
    pts.forEach(function (p, k) {
      L.polyline([[cx, cy], p], { renderer: renderer, color: col, weight: 1.5, dashArray: "4 4", opacity: dim ? 0.3 : 0.9 }).addTo(bundleLayer);
      var m = b.members[k];
      L.circleMarker(p, { renderer: renderer, radius: 3 + Math.sqrt(m.mw) * 0.24 + 5, color: col, weight: 2.5, fill: false, opacity: dim ? 0.3 : 1 })
        .bindTooltip("Bundle " + esc(b.zone) + ": " + esc(m.n) + " · " + fmt(m.mw) + " MW (" + fmt(b.mw) + " MW total)").addTo(bundleLayer);
      if (!dim) all.push(p);
    });
  });
  if (focusBundle != null) map.fitBounds(L.latLngBounds(BUNDLES[focusBundle].members.map(function (m) { return [m.la, m.lo]; })).pad(0.6), { maxZoom: 8 });
  else map.fitBounds(L.latLngBounds(all).pad(0.1));
}

// ---------- charts ----------
function applyChartTheme() {
  Chart.defaults.color = cssVar("--muted"); Chart.defaults.borderColor = cssVar("--line"); Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
}
function sumBy(list, keyFn) { var o = {}; list.forEach(function (s) { var k = keyFn(s); (o[k] = o[k] || { mw: 0, n: 0, fam: {}, nfam: {} }); o[k].mw += s.mw || 0; o[k].n++; o[k].fam[s._fam] = (o[k].fam[s._fam] || 0) + (s.mw || 0); o[k].nfam[s._fam] = (o[k].nfam[s._fam] || 0) + 1; }); return o; }
function stackedDatasets(groups, keys, field) {
  return FAMILIES.map(function (f) { return { label: f.label, backgroundColor: f.color, borderWidth: 0, data: keys.map(function (k) { return (groups[k] && groups[k][field][f.k]) || 0; }) }; })
    .filter(function (d) { return d.data.some(function (v) { return v > 0; }); });
}
function buildCharts() {
  applyChartTheme();
  Chart.defaults.maintainAspectRatio = false; Chart.defaults.animation.duration = 350;
  var tip = { callbacks: { label: function (c) { return c.dataset.label + ": " + fmt(c.parsed.x != null && c.chart.options.indexAxis === "y" ? c.parsed.x : c.parsed.y) + (c.chart.$unit || " MW"); } } };
  var hbar = function (id) {
    charts[id] = new Chart($("ch-" + id), { type: "bar", data: { labels: [], datasets: [] }, options: { indexAxis: "y", scales: { x: { stacked: true, title: { display: true, text: "MW (listed nameplate)" }, ticks: { callback: function (v) { return fmt(v); } } }, y: { stacked: true, grid: { display: false }, ticks: { autoSkip: false } } }, plugins: { legend: { position: "bottom", labels: { boxWidth: 10 } }, tooltip: tip } } });
  };
  hbar("iso"); hbar("state");
  charts.type = new Chart($("ch-type"), { type: "bar", data: { labels: [], datasets: [{ data: [], backgroundColor: [] }] }, options: { indexAxis: "y", scales: { x: { title: { display: true, text: "MW (listed nameplate)" }, ticks: { maxRotation: 0, maxTicksLimit: 8, callback: function (v) { return fmt(v); } } }, y: { grid: { display: false }, ticks: { autoSkip: false } } }, plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (c) { return fmt(c.parsed.x) + " MW · " + c.chart.$n[c.dataIndex] + " sites"; } } } } } });
  charts.grade = new Chart($("ch-grade"), { type: "doughnut", data: { labels: [], datasets: [{ data: [], backgroundColor: GRADES.map(function (g) { return g.color; }), borderWidth: 0 }] }, options: { cutout: "62%", plugins: { legend: { position: "right", labels: { boxWidth: 10 } }, tooltip: { callbacks: { label: function (c) { return c.label + ": " + fmt(c.parsed) + " MW · " + c.chart.$n[c.dataIndex] + " sites"; } } } } } });
  charts.size = new Chart($("ch-size"), { type: "bar", data: { labels: [], datasets: [] }, options: { scales: { x: { stacked: true, grid: { display: false }, title: { display: true, text: "Site MW band" } }, y: { stacked: true, title: { display: true, text: "Sites" } } }, plugins: { legend: { position: "bottom", labels: { boxWidth: 10 } } } } });
}
var BANDS = [["<50", 0, 50], ["50-100", 50, 100], ["100-250", 100, 250], ["250-500", 250, 500], ["500-1,000", 500, 1000], ["1,000-2,000", 1000, 2000], ["2,000+", 2000, 1e9]];
function updateCharts() {
  var L_ = current;
  var iso = sumBy(L_, function (s) { return s.iso || "Unmapped"; }), isoKeys = Object.keys(iso).sort(function (a, b) { return iso[b].mw - iso[a].mw; });
  charts.iso.data.labels = isoKeys; charts.iso.data.datasets = stackedDatasets(iso, isoKeys, "fam"); charts.iso.update();
  var st = sumBy(L_, function (s) { return s.st || "n/a"; }), stKeys = Object.keys(st).sort(function (a, b) { return st[b].mw - st[a].mw; }).slice(0, 15);
  charts.state.data.labels = stKeys; charts.state.data.datasets = stackedDatasets(st, stKeys, "fam"); charts.state.update();
  var ty = sumBy(L_, function (s) { return s.t; }), tyKeys = Object.keys(ty).sort(function (a, b) { return ty[b].mw - ty[a].mw; });
  charts.type.$n = tyKeys.map(function (k) { return ty[k].n; });
  charts.type.data.labels = tyKeys.map(function (k) { return TYPE_LABEL[k]; });
  charts.type.data.datasets[0].data = tyKeys.map(function (k) { return Math.round(ty[k].mw); });
  charts.type.data.datasets[0].backgroundColor = tyKeys.map(function (k) { return FAM[FAMILY_OF[k]].color; }); charts.type.update();
  var gr = sumBy(L_, function (s) { return s.g; });
  charts.grade.$n = GRADES.map(function (g) { return gr[g.k] ? gr[g.k].n : 0; });
  charts.grade.data.labels = GRADES.map(function (g) { return "Grade " + g.k; });
  charts.grade.data.datasets[0].data = GRADES.map(function (g) { return gr[g.k] ? Math.round(gr[g.k].mw) : 0; }); charts.grade.update();
  var dn = gr.D ? gr.D.n : 0, dmw = L_.filter(function (s) { return s.g === "D" && s.mw != null; }).length;
  $("grade-note").textContent = dn ? "Grade D has " + dn + " sites; only " + dmw + " carry a MW figure (the low-output wind/solar proxies)." : "";
  var bands = BANDS.map(function (b) { var o = {}; L_.forEach(function (s) { if (s.mw != null && s.mw >= b[1] && s.mw < b[2]) o[s._fam] = (o[s._fam] || 0) + 1; }); return o; });
  charts.size.data.labels = BANDS.map(function (b) { return b[0]; });
  charts.size.data.datasets = FAMILIES.map(function (f) { return { label: f.label, backgroundColor: f.color, borderWidth: 0, data: bands.map(function (o) { return o[f.k] || 0; }) }; }).filter(function (d) { return d.data.some(function (v) { return v > 0; }); });
  charts.size.update();
}

// ---------- table ----------
var TCOLS = [
  { k: "n", label: "Site", get: function (s) { return s.n; } },
  { k: "st", label: "State", get: function (s) { return s.st || ""; } },
  { k: "co", label: "County", get: function (s) { return s.co || ""; } },
  { k: "iso", label: "ISO / RTO", get: function (s) { return s.iso || "Unmapped"; } },
  { k: "t", label: "Type", get: function (s) { return TYPE_LABEL[s.t]; } },
  { k: "s", label: "Status", get: function (s) { return STATUS_LABEL[s.s]; } },
  { k: "g", label: "Grade", get: function (s) { return s.g; } },
  { k: "mw", label: "MW", num: true, get: function (s) { return s.mw; } },
  { k: "cy", label: "Closed / planned", num: true, get: function (s) { return s.cy || s.pr || null; } },
  { k: "lkv", label: "Max line kV within 2 km", num: true, get: function (s) { return s.lkv || null; } },
  { k: "rp", label: "Repower signal", get: function (s) { return s.rp ? "yes" : ""; } }
];
var tstate = { sort: "mw", dir: -1, shown: 25, q: "", norepower: false }, TOP = [];
function buildTable() {
  TOP = SITES.filter(function (s) { return (s.s === "retired_full" || s.s === "retiring_planned") && s.g !== "D" && s.mw >= 100; });
  var head = $("top-head");
  head.innerHTML = '<th></th>' + TCOLS.map(function (c) { return '<th data-k="' + c.k + '"' + (c.num ? ' class="num"' : "") + ">" + c.label + "</th>"; }).join("");
  head.addEventListener("click", function (e) {
    var k = e.target.dataset && e.target.dataset.k; if (!k) return;
    if (tstate.sort === k) tstate.dir *= -1; else { tstate.sort = k; tstate.dir = k === "mw" || k === "lkv" ? -1 : 1; }
    renderTable();
  });
  $("t-search").addEventListener("input", function (e) { tstate.q = e.target.value.toLowerCase(); tstate.shown = 25; renderTable(); });
  $("t-norepower").addEventListener("change", function (e) { tstate.norepower = e.target.checked; tstate.shown = 25; renderTable(); });
  $("t-more").addEventListener("click", function () { tstate.shown += 50; renderTable(); });
  $("top-body").addEventListener("click", function (e) {
    var b = e.target.closest(".pin"); if (!b) return; locate(b.dataset.id);
  });
  renderTable();
}
function renderTable() {
  var col = TCOLS.filter(function (c) { return c.k === tstate.sort; })[0];
  var rows = TOP.filter(function (s) {
    if (tstate.norepower && s.rp) return false;
    if (!tstate.q) return true;
    return [s.n, s.st, s.co, s.op, s.iso].join(" ").toLowerCase().indexOf(tstate.q) >= 0;
  });
  rows.sort(function (a, b) {
    var x = col.get(a), y = col.get(b);
    if (x == null || x === "") return 1; if (y == null || y === "") return -1;
    return (x < y ? -1 : x > y ? 1 : 0) * tstate.dir;
  });
  [].forEach.call($("top-head").children, function (th) { th.className = (th.className.indexOf("num") >= 0 ? "num " : "") + (th.dataset.k === tstate.sort ? "sorted" + (tstate.dir > 0 ? " asc" : "") : ""); });
  $("t-count").textContent = fmt(rows.length) + " of " + fmt(TOP.length) + " candidates";
  $("top-body").innerHTML = rows.slice(0, tstate.shown).map(function (s) {
    return '<tr><td><button class="pin" title="Locate on map" data-id="' + esc(s.id) + '">⌖</button></td>' + TCOLS.map(function (c) {
      var v = c.get(s);
      if (c.k === "g") return '<td><span class="gb" style="background:' + GCOL[s.g] + '">' + s.g + "</span></td>";
      if (c.k === "mw") return '<td class="num">' + (v == null ? "" : fmt(v)) + "</td>";
      if (c.num) return '<td class="num">' + (v == null ? "" : v) + "</td>";
      return "<td>" + esc(v) + "</td>";
    }).join("") + "</tr>";
  }).join("");
  $("t-more").style.display = rows.length > tstate.shown ? "" : "none";
}
function locate(id) {
  var s = SITES.filter(function (x) { return x.id === id; })[0]; if (!s || s.la == null) return;
  if (!passes(s)) { $("f-reset").click(); }
  $("map-section").scrollIntoView();
  map.setView([s.la, s.lo], 9);
  var m = markerById[id]; if (m) m.openPopup();
}

function buildFooter() {
  $("f-retrieved").textContent = META.data_retrieved; $("f-commit").textContent = META.data_commit; $("f-built").textContent = META.built_utc; $("f-repo").href = META.repo;
}
})();
