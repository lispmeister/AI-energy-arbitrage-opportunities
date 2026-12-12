(function () {
"use strict";

var $ = function (id) { return document.getElementById(id); };
var esc = function (v) { return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
var num = function (v) { if (v === null || v === undefined || v === "" || v === false) return null; var n = Number(v); return Number.isFinite(n) ? n : null; };
var fmt = function (v, digits) { var n = num(v); return n === null ? "Unknown" : n.toLocaleString("en-US", { maximumFractionDigits: digits == null ? 1 : digits }); };
var text = function (v, fallback) { return v === null || v === undefined || String(v).trim() === "" ? (fallback || "Not reported") : String(v); };
var yes = function (v) { return v === true || v === 1 || String(v).toLowerCase() === "true" || String(v) === "1"; };
var css = function (key) { return getComputedStyle(document.documentElement).getPropertyValue(key).trim(); };

var TYPE_LABEL = {
  "1_coal_plant": "Coal plant", "2_aluminum_smelter": "Aluminum smelter", "3_steel_mill": "Steel mill",
  "4_gas_oil_plant": "Gas / oil plant", "5_nuclear_plant": "Nuclear plant", "6_pulp_paper_mill": "Pulp & paper mill",
  "7_chemical_chlor_alkali": "Chemical / chlor-alkali", "8_refinery": "Refinery", "9_cement_plant": "Cement plant",
  "10_auto_heavy_mfg": "Auto / heavy manufacturing", "18_wind_congested": "Wind · low-output proxy", "19_solar_curtailed": "Solar · low-output proxy"
};
var FAMILIES = [
  { key: "coal", label: "Coal", color: "#df6547" }, { key: "gas", label: "Gas / oil", color: "#efa93e" },
  { key: "nuclear", label: "Nuclear", color: "#aa82e5" }, { key: "metals", label: "Aluminum & steel", color: "#37b6c7" },
  { key: "industry", label: "Other industry", color: "#98a9a0" }, { key: "wind", label: "Wind", color: "#4cc3aa" },
  { key: "solar", label: "Solar", color: "#e783ae" }
];
var FAMILY_BY_TYPE = {
  "1_coal_plant": "coal", "4_gas_oil_plant": "gas", "5_nuclear_plant": "nuclear", "2_aluminum_smelter": "metals", "3_steel_mill": "metals",
  "6_pulp_paper_mill": "industry", "7_chemical_chlor_alkali": "industry", "8_refinery": "industry", "9_cement_plant": "industry", "10_auto_heavy_mfg": "industry",
  "18_wind_congested": "wind", "19_solar_curtailed": "solar"
};
var FAMILY = {}; FAMILIES.forEach(function (f) { FAMILY[f.key] = f; });
var GRADES = [{ key: "A", color: "#53ce8e" }, { key: "B", color: "#58a8dd" }, { key: "C", color: "#e9b64d" }, { key: "D", color: "#9aa7a1" }];
var GRADE_COLOR = {}; GRADES.forEach(function (g) { GRADE_COLOR[g.key] = g.color; });
var STATUS_LABEL = {
  retired_full: "Fully retired", retired_partial: "Partly retired · plant still runs", retiring_planned: "Retirement planned",
  closure_signal_stopped_reporting: "Industrial · stopped EPA reporting", idled_per_usgs: "Idled per USGS",
  acquired_in_redevelopment: "Acquired / in redevelopment", operating_low_cf_proxy: "Operating · low capacity factor"
};
var BASIS = {
  retired: { field: "rmw", label: "Retired plant nameplate", help: "Historic generator nameplate; not current service." },
  scheduled: { field: "tmw", label: "Scheduled retirement nameplate, 2026–2030", help: "Nameplate scheduled to retire in the stated period." },
  operating: { field: "omw", label: "Remaining operating nameplate", help: "Nameplate still reported as operating." },
  new: { field: "nmw", label: "Planned new nameplate", help: "Planned additions under the same plant ID." },
  load: { field: "lmw", label: "Verified load service", help: "Direct evidence of utility load service; blank means no verified value." },
  best: { field: "mw", label: "Record-specific best available MW", help: "Per-record measure; this filter is useful for finding records, but its values are not summed." }
};
var COHORTS = [
  { key: "all", label: "All records" }, { key: "retired", label: "Retired candidates" }, { key: "watchlist", label: "Watchlist" }
];

var DATA, SITES = [], SOURCES = [], META = {}, BUNDLES = [], STATES_GJ = null;
var map = null, markerLayer = null, bundleLayer = null, markers = {}, charts = {}, current = [], visibleResults = 40;
var filt = { cohort: "all", types: new Set(), grades: new Set(), statuses: new Set(), isos: new Set(), state: "all", basis: "retired", min: 0, max: Infinity, includeUnknown: true, search: "", colorBy: "type", focusBundle: null };
var tableState = { cohort: "retired", sort: "retired_mw", dir: -1, shown: 25, search: "" };
var FEATURED = [];

function fetchJson(path) { return fetch(path).then(function (res) { if (!res.ok) throw new Error(path + " returned " + res.status); return res.json(); }); }
function validCoords(s) {
  var lat = num(s.la), lon = num(s.lo);
  return lat !== null && lon !== null && lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180;
}
function familyOf(s) { return FAMILY_BY_TYPE[s.t] || "industry"; }
function labelType(type) { return TYPE_LABEL[type] || (type ? String(type).replace(/^[0-9]+_/, "").replace(/_/g, " ") : "Unmapped type"); }
function normalizedIso(s) { return text(s.iso, "Unmapped"); }
function basisValue(s, key) { return num(s[BASIS[key].field]); }
function isRetired(s) { return yes(s.re) || (!Object.prototype.hasOwnProperty.call(s, "re") && s.s === "retired_full"); }
function isWatchlist(s) { return yes(s.we) || (!Object.prototype.hasOwnProperty.call(s, "we") && s.s === "retiring_planned"); }
function statusKey(s) { return text(s.s, "Unmapped"); }

function boot() {
  setupTheme(); setupMenu(); setupDownloadState();
  loadCore();
}
function loadCore() {
  var mapPromise = fetchJson("data/us-states.geojson").catch(function () { return null; });
  var metaPromise = fetchJson("data/meta.json").catch(function () { return {}; });
  var bundlesPromise = fetchJson("data/bundles.json").catch(function () { return []; });
  Promise.all([fetchJson("data/sites.json"), mapPromise, metaPromise, bundlesPromise]).then(function (r) {
    $("data-error").hidden = true; $("asset-status").textContent = "";
    DATA = r[0] || {}; SITES = Array.isArray(DATA.sites) ? DATA.sites : []; SOURCES = Array.isArray(DATA.sources) ? DATA.sources : [];
    STATES_GJ = r[1]; META = r[2] || {}; BUNDLES = Array.isArray(r[3]) ? r[3] : [];
    SITES.forEach(function (s) { s._valid = validCoords(s); s._family = familyOf(s); });
    try { initialize(); } catch (err) { console.error("Could not initialize site explorer", err); var status = $("asset-status"); if (status) status.textContent = "The site data loaded but part of the explorer could not initialize."; }
  }).catch(function (err) {
    console.error("Could not load core site data", err);
    var status = $("asset-status"), alert = $("data-error");
    if (alert) { alert.hidden = false; alert.innerHTML = "Site records could not be loaded. " + esc(err.message) + ' <button id="retry-data" class="text-button" type="button">Retry site data</button>'; }
    if (status) status.textContent = "Site records unavailable";
    if ($("retry-data")) $("retry-data").addEventListener("click", function () { alert.textContent = "Retrying site records…"; loadCore(); });
  });
}
function initialize() {
  setupFilters(); renderHero(); renderBundles(); setupCandidateTable(); setupResultsEvents(); setupChartEngine(); renderFooter();
  initializeMap();
  applyFilters();
  window.__ready = true;
}
function setupTheme() {
  var toggle = $("theme-toggle");
  toggle.addEventListener("click", function () {
    var next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) {}
    toggle.setAttribute("aria-label", "Switch to " + (next === "light" ? "dark" : "light") + " color theme");
    if (map) map.invalidateSize(); updateChartTheme(); updateCharts();
  });
}
function setupMenu() {
  var button = $("menu-toggle"), nav = $("site-nav");
  button.addEventListener("click", function () {
    var open = button.getAttribute("aria-expanded") !== "true";
    button.setAttribute("aria-expanded", String(open)); nav.classList.toggle("open", open);
    button.querySelector(".sr-only").textContent = open ? "Close navigation menu" : "Open navigation menu";
    button.querySelector("[aria-hidden]").textContent = open ? "×" : "☰";
  });
  nav.addEventListener("click", function (e) { if (e.target.closest("a")) { nav.classList.remove("open"); button.setAttribute("aria-expanded", "false"); button.querySelector(".sr-only").textContent = "Open navigation menu"; button.querySelector("[aria-hidden]").textContent = "☰"; } });
}
function setupDownloadState() {
  document.querySelectorAll("a[download]").forEach(function (a) {
    a.addEventListener("click", function () { var status = $("asset-status"); if (status) status.textContent = " Download started: " + a.getAttribute("download"); });
  });
}
function renderHero() {
  var mapped = SITES.filter(function (s) { return s._valid; }).length, unlocated = SITES.length - mapped, withMw = SITES.filter(function (s) { return num(s.mw) !== null; }).length;
  var cards = [[SITES.length, "source records"], [mapped, "records with valid map points"], [unlocated, "records without valid map points"], [withMw, "records with a reported MW measure"], [SITES.length - withMw, "records with MW unknown"]];
  $("hero-stats").innerHTML = cards.map(function (c) { return '<div class="hero-stat"><b>' + fmt(c[0], 0) + '</b><span>' + esc(c[1]) + "</span></div>"; }).join("");
  var bases = Array.isArray(META.capacity_by_basis) ? META.capacity_by_basis : [];
  var basisNames = {
    retired_plant_nameplate: "Retired nameplate", planned_retirement_nameplate_2026_2030: "Scheduled retirement nameplate · 2026–30",
    operating_nameplate_remaining: "Remaining operating nameplate", planned_new_nameplate: "Planned new nameplate",
    verified_load_service: "Verified load service", psc_filing: "Regulator filing"
  };
  var cohorts = [
    { key: "retired_candidates", label: "Retired-candidate nameplate · retired MW" },
    { key: "watchlist_candidates", label: "Scheduled retirement nameplate · 2026–2030" },
    { key: "verified_load_service", label: "Verified utility load service" }
  ];
  var cohortPills = cohorts.map(function (c) {
    var stat = META[c.key] || {}, total = num(stat.mw), known = num(stat.sites_with_mw) || 0, count = num(stat.sites) || 0;
    return '<span class="capacity-pill"><b>' + (total === null ? "MW unknown" : fmt(total / 1000, 3) + " GW") + '</b><span>' + esc(c.label) + '</span><small>' + fmt(known, 0) + " of " + fmt(count, 0) + " records with MW</small></span>";
  }).join("");
  var basisPills = bases.map(function (b) {
    var basis = basisNames[b.basis] || String(b.basis).replace(/_/g, " ");
    var total = num(b.mw);
    return '<span class="capacity-pill"><b>' + (total === null ? "MW unknown" : fmt(total / 1000, 3) + " GW") + '</b><span>Best available capacity · ' + esc(basis) + '</span><small>' + fmt(b.sites, 0) + ' records</small></span>';
  }).join("");
  $("capacity-strip").innerHTML = '<div class="capacity-subhead">COHORT MEASURES</div>' + cohortPills + '<div class="capacity-subhead">BEST AVAILABLE CAPACITY BY RECORDED BASIS</div>' + basisPills;
}
function chip(container, label, key, set, color) {
  var button = document.createElement("button"); button.type = "button"; button.className = "chip"; button.textContent = label;
  button.style.setProperty("--c", color || "var(--accent)"); button.setAttribute("aria-pressed", String(set.has(key)));
  button.addEventListener("click", function () { if (set.has(key)) set.delete(key); else set.add(key); button.setAttribute("aria-pressed", String(set.has(key))); visibleResults = 40; applyFilters(); });
  container.appendChild(button); return button;
}
function setAll(set, values) { set.clear(); values.forEach(function (v) { set.add(v); }); }
function setupFilters() {
  var cohort = $("cohort-view");
  cohort.innerHTML = COHORTS.map(function (c) { return '<button type="button" data-cohort="' + c.key + '" aria-pressed="' + String(c.key === filt.cohort) + '">' + c.label + '</button>'; }).join("");
  cohort.addEventListener("click", function (e) { var b = e.target.closest("button[data-cohort]"); if (!b) return; filt.cohort = b.dataset.cohort; [].forEach.call(cohort.children, function (x) { x.setAttribute("aria-pressed", String(x === b)); }); syncBasisForCohort(); applyFilters(); });
  var types = Array.from(new Set(SITES.map(function (s) { return s.t || "Unmapped"; }))).sort();
  var grades = Array.from(new Set(SITES.map(function (s) { return s.g || "Unmapped"; }))).sort();
  var statuses = Array.from(new Set(SITES.map(statusKey))).sort();
  var isos = Array.from(new Set(SITES.map(normalizedIso))).sort(function (a, b) { return a === "Unmapped" ? 1 : b === "Unmapped" ? -1 : a.localeCompare(b); });
  setAll(filt.types, types); setAll(filt.grades, grades); setAll(filt.statuses, statuses); setAll(filt.isos, isos);
  types.forEach(function (v) { chip($("f-type"), labelType(v), v, filt.types, FAMILY[familyOf({ t: v })].color); });
  grades.forEach(function (v) { chip($("f-grade"), "Grade " + v, v, filt.grades, GRADE_COLOR[v] || "#8f9c95"); });
  statuses.forEach(function (v) { chip($("f-status"), STATUS_LABEL[v] || v.replace(/_/g, " "), v, filt.statuses, "#c2b28d"); });
  isos.forEach(function (v) { chip($("f-iso"), v, v, filt.isos, "#79a69c"); });
  var states = Array.from(new Set(SITES.map(function (s) { return s.st; }).filter(Boolean))).sort();
  $("f-state").innerHTML = '<option value="all">All states and territories</option>' + states.map(function (s) { return '<option value="' + esc(s) + '">' + esc(s) + '</option>'; }).join("");
  $("f-state").addEventListener("change", function () { filt.state = this.value; applyFilters(); if (this.value !== "all") fitSelectedState(this.value); });
  $("f-basis").addEventListener("change", function () { filt.basis = this.value; applyFilters(); });
  $("f-mwmin").addEventListener("input", function () { filt.min = Math.max(0, num(this.value) || 0); applyFilters(); });
  $("f-mwmax").addEventListener("input", function () { var v = num(this.value); filt.max = v === null ? Infinity : v; applyFilters(); });
  $("f-nomw").addEventListener("change", function () { filt.includeUnknown = this.checked; applyFilters(); });
  $("colorby").addEventListener("click", function (e) { var b = e.target.closest("button[data-v]"); if (!b) return; filt.colorBy = b.dataset.v; [].forEach.call(this.children, function (x) { x.setAttribute("aria-pressed", String(x === b)); }); applyFilters(); });
  $("f-reset").addEventListener("click", resetFilters);
  $("f-clear-bundle").addEventListener("click", clearBundleFocus);
  $("bundle-clear").addEventListener("click", clearBundleFocus);
  $("site-search").addEventListener("input", function () { filt.search = this.value.trim().toLowerCase(); visibleResults = 40; applyFilters(); });
}
function syncBasisForCohort() {
  if (filt.cohort === "retired") { filt.basis = "retired"; $("f-basis").value = "retired"; }
  else if (filt.cohort === "watchlist") { filt.basis = "scheduled"; $("f-basis").value = "scheduled"; }
}
function resetFilters() {
  setAll(filt.types, Array.from(new Set(SITES.map(function (s) { return s.t || "Unmapped"; }))));
  setAll(filt.grades, Array.from(new Set(SITES.map(function (s) { return s.g || "Unmapped"; }))));
  setAll(filt.statuses, Array.from(new Set(SITES.map(statusKey))));
  setAll(filt.isos, Array.from(new Set(SITES.map(normalizedIso))));
  filt.cohort = "all"; filt.state = "all"; filt.basis = "retired"; filt.min = 0; filt.max = Infinity; filt.includeUnknown = true; filt.colorBy = "type"; filt.search = "";
  filt.focusBundle = null; visibleResults = 40;
  $("f-state").value = "all"; $("f-basis").value = "retired"; $("f-mwmin").value = "0"; $("f-mwmax").value = ""; $("f-nomw").checked = true; $("site-search").value = "";
  [].forEach.call($("cohort-view").children, function (b) { b.setAttribute("aria-pressed", String(b.dataset.cohort === "all")); });
  [].forEach.call($("colorby").children, function (b) { b.setAttribute("aria-pressed", String(b.dataset.v === "type")); });
  ["f-type", "f-grade", "f-status", "f-iso"].forEach(function (id) { $(id).querySelectorAll(".chip").forEach(function (b) { b.setAttribute("aria-pressed", "true"); }); });
  applyFilters();
}
function matchesSearch(s) {
  if (!filt.search) return true;
  return [s.n, s.id, s.st, s.co, s.op, s.ow, s.iso, s.ba, s.t].join(" ").toLowerCase().indexOf(filt.search) >= 0;
}
function passes(s) {
  if (filt.cohort === "retired" && !isRetired(s)) return false;
  if (filt.cohort === "watchlist" && !isWatchlist(s)) return false;
  if (!filt.types.has(s.t || "Unmapped") || !filt.grades.has(s.g || "Unmapped") || !filt.statuses.has(statusKey(s)) || !filt.isos.has(normalizedIso(s))) return false;
  if (filt.state !== "all" && s.st !== filt.state) return false;
  if (!matchesSearch(s)) return false;
  if (filt.focusBundle !== null) {
    var b = FEATURED[filt.focusBundle]; if (!b || !b.members.some(function (m) { return m.id === s.id; })) return false;
  }
  var mw = basisValue(s, filt.basis);
  if (mw === null) return filt.includeUnknown;
  return mw >= filt.min && mw <= filt.max;
}
function applyFilters() {
  current = SITES.filter(passes);
  renderResultCount(); renderResults(); drawMarkers(current); renderLegend(); renderBundles(); updateCharts();
}
function renderResultCount() {
  var mapped = current.filter(function (s) { return s._valid; }).length, unlocated = current.length - mapped;
  $("map-count").textContent = fmt(current.length, 0) + " matching · " + fmt(mapped, 0) + " mapped · " + fmt(unlocated, 0) + " unlocated";
  var cohortTitle = filt.cohort === "retired" ? "Retired candidates" : filt.cohort === "watchlist" ? "Watchlist" : "All sites";
  $("results-title").textContent = cohortTitle;
  var known = current.filter(function (s) { return basisValue(s, filt.basis) !== null; }).length;
  $("result-summary").textContent = fmt(current.length, 0) + " matching records · " + fmt(mapped, 0) + " with valid map points · " + fmt(unlocated, 0) + " without valid map points · " + fmt(known, 0) + " with " + BASIS[filt.basis].label.toLowerCase();
  var prior = document.querySelector(".focus-banner"); if (prior) prior.remove();
  if (filt.focusBundle !== null) {
    var bundle = FEATURED[filt.focusBundle];
    if (bundle) { var banner = document.createElement("div"); banner.className = "focus-banner"; banner.innerHTML = '<span>Focused on ' + esc(bundle.zone) + ' illustration · results, counters, and charts show the matching members only.</span><button class="text-button" type="button">Clear focus</button>'; banner.querySelector("button").addEventListener("click", clearBundleFocus); $("result-summary").after(banner); }
  }
  $("f-clear-bundle").hidden = filt.focusBundle === null; $("bundle-clear").hidden = filt.focusBundle === null;
}

// ---------- map ----------
function mapError(message, retry) {
  var box = $("map-error"); box.hidden = false;
  box.innerHTML = esc(message) + (retry ? ' <button class="text-button" id="map-retry" type="button">Retry map</button>' : "");
  if (retry) $("map-retry").addEventListener("click", function () {
    box.hidden = true;
    if (!window.L) { var script = document.createElement("script"); script.src = "vendor/leaflet.js"; script.onload = initializeMap; script.onerror = function () { mapError("Map library still unavailable. The matching record list, charts, and downloads remain available.", true); }; document.head.appendChild(script); }
    else initializeMap();
  });
}
function initializeMap() {
  if (map) { map.invalidateSize(); return; }
  if (!window.L) { mapError("Interactive map library unavailable. The matching record list and downloads work without it.", true); return; }
  try {
    map = L.map("map", { preferCanvas: true, zoomSnap: .25, minZoom: 2, maxZoom: 12, worldCopyJump: false, scrollWheelZoom: false });
    map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>');
    map.attributionControl.addAttribution('State outlines: US Census via <a href="https://github.com/topojson/us-atlas">us-atlas</a> · Sites: EIA, EPA, HIFLD, USGS');
    if (STATES_GJ && STATES_GJ.features) L.geoJSON(STATES_GJ, { interactive: false, style: function () { return { color: css("--landline"), weight: .8, fillColor: css("--land"), fillOpacity: 1 }; } }).addTo(map);
    map.fitBounds([[24.3, -125], [49.6, -66.5]]);
    map.setMaxBounds([[-60, -180], [80, 180]]);
    markerLayer = L.layerGroup().addTo(map); bundleLayer = L.layerGroup().addTo(map);
    map.whenReady(function () { setTimeout(function () { map.invalidateSize(); }, 30); });
    map.getContainer().addEventListener("click", function (e) { var link = e.target.closest("[data-detail]"); if (link) { e.preventDefault(); openAccessibleDetail(link.dataset.detail); } });
    window.__map = map;
    if (!STATES_GJ) { $("map-footnote").textContent = "State-outline data is unavailable; the map still shows valid site markers. Choose a state or use the record list to locate sites."; }
    drawMarkers(current); renderLegend();
  } catch (e) { map = null; mapError("Map could not initialize. The matching record list, charts, and downloads remain available.", true); console.error(e); }
}
function colorOf(s) { return filt.colorBy === "grade" ? (GRADE_COLOR[s.g] || "#9aa7a1") : (FAMILY[s._family] || FAMILY.industry).color; }
function markerRadius(s) { var mw = basisValue(s, filt.basis); return mw === null ? 4 : Math.min(15, 3 + Math.sqrt(Math.max(0, mw)) * .2); }
var markerById = {};
function drawMarkers(list) {
  if (!map || !markerLayer) return;
  markerLayer.clearLayers(); markerById = {};
  list.filter(function (s) { return s._valid; }).slice().sort(function (a, b) { return (basisValue(b, filt.basis) || 0) - (basisValue(a, filt.basis) || 0); }).forEach(function (s) {
    var color = colorOf(s), mw = basisValue(s, filt.basis);
    var marker = L.circleMarker([Number(s.la), Number(s.lo)], { radius: markerRadius(s), color: color, weight: mw === null ? 1.7 : 1, fillColor: color, fillOpacity: mw === null ? .08 : .58, opacity: .95 });
    marker.bindTooltip(esc(s.n) + (mw === null ? " · " + BASIS[filt.basis].label + " unknown" : " · " + fmt(mw) + " MW " + BASIS[filt.basis].label.toLowerCase()), { direction: "top", offset: [0, -4] });
    marker.bindPopup(function () { return popupHtml(s); }, { maxWidth: 380, autoPanPadding: [18, 18] });
    marker.addTo(markerLayer); markerById[s.id] = marker;
  });
  drawBundleOverlay();
}
function popupHtml(s) {
  var rows = [
    ["Retired plant nameplate", s.rmw], ["Scheduled retirement nameplate · 2026–2030", s.tmw],
    ["Remaining operating nameplate", s.omw], ["Planned new nameplate", s.nmw], ["Verified load service", s.lmw],
    ["Status", STATUS_LABEL[s.s] || s.s], ["Last unit retirement", s.ltry], ["Planned retirement", plannedText(s)],
    ["Location", [s.co && s.co + " County", s.st].filter(Boolean).join(", ")], ["Nearby EIA IDs", nearbySummary(s)], ["Deal status", dealLabel(s.ds)]
  ];
  var content = rows.map(function (r) { return r[1] == null || r[1] === "" ? "" : "<dt>" + esc(r[0]) + "</dt><dd>" + esc(typeof r[1] === "number" ? fmt(r[1]) + " MW" : r[1]) + "</dd>"; }).join("");
  return '<div class="pop"><h4>' + esc(s.n) + '</h4><dl>' + content + '</dl>' + (s.why ? '<p class="why">' + esc(s.why) + '</p>' : '') + '<div class="links"><a href="#record-' + encodeURIComponent(s.id) + '" data-detail="' + esc(s.id) + '">Open accessible record details</a></div></div>';
}
function renderLegend() {
  var items = filt.colorBy === "grade" ? GRADES.map(function (g) { return [g.color, "Grade " + g.key]; }) : FAMILIES.map(function (f) { return [f.color, f.label]; });
  $("legend").innerHTML = '<span class="legend-note">Circle size: ' + esc(BASIS[filt.basis].label.toLowerCase()) + '</span>' + items.map(function (x) { return '<span><i style="background:' + x[0] + '"></i>' + esc(x[1]) + '</span>'; }).join("") + '<span><i style="background:transparent;border:1px solid currentColor"></i>Measure unknown</span>';
}
function fitSelectedState(state) {
  if (!map) return;
  var points = current.filter(function (s) { return s._valid && s.st === state; }).map(function (s) { return [Number(s.la), Number(s.lo)]; });
  if (!points.length) { $("map-footnote").textContent = "No matching records with valid coordinates in " + state + ". The record list still includes unlocated matches."; return; }
  $("map-footnote").textContent = points.length + " valid map point" + (points.length === 1 ? "" : "s") + " in " + state + ". Alaska, Hawaii, and territories are fitted to their own matching records.";
  if (points.length === 1) map.setView(points[0], state === "AK" ? 4 : 6);
  else map.fitBounds(L.latLngBounds(points).pad(.12), { maxZoom: state === "AK" ? 5 : 8 });
}
function locateSite(id) {
  var s = SITES.find(function (x) { return x.id === id; });
  if (!s || !s._valid || !map) return;
  clearBundleFocus();
  if (!passes(s)) {
    resetFilters();
    if (s.st) { filt.state = s.st; $("f-state").value = s.st; applyFilters(); }
  }
  $("explorer").scrollIntoView(); map.setView([Number(s.la), Number(s.lo)], 8);
  if (markerById[id]) markerById[id].openPopup();
}

// ---------- result list and evidence ----------
function siteBasisRows(s) {
  return [
    ["Retired plant nameplate", s.rmw, "Historical nameplate of retired units; not deliverable load."],
    ["Scheduled retirement nameplate (2026–2030)", s.tmw, "Nameplate scheduled to retire in this period."],
    ["Remaining operating nameplate", s.omw, "Generation still operating under this plant ID."],
    ["Planned new nameplate", s.nmw, "Planned additions under this plant ID."],
    ["Verified load service", s.lmw, "Directly evidenced utility load service."],
    ["Record-specific best available measure", s.mw, "One record-level value only; its basis is " + text(s.mb, "not reported") + ". Never add this value across mixed bases."]
  ];
}
function plannedText(s) { if (!s.pr) return "Not reported"; return s.prly && String(s.prly) !== String(s.pr) ? String(s.pr) + "–" + String(s.prly) : String(s.pr); }
function nearbySummary(s) {
  var list = s.noe == null ? "" : String(s.noe).trim();
  if (!list && !num(s.noc)) return "No flagged nearby IDs in this data release";
  var values = list.split(/[;,|]/).map(function (x) { return x.trim(); }).filter(Boolean);
  var statuses = text(s.nes, "");
  var near = s.ned != null ? " · nearest " + fmt(s.ned) + " m" : "";
  return (values.length ? values.join(", ") : fmt(s.noc, 0) + " nearby ID(s)") + (statuses ? " · " + statuses : "") + near + ". Parcel identity is not established.";
}
function dealLabel(value) { var labels = { not_checked: "Not checked", unresolved: "Unresolved", retired_confirmed: "Retired status confirmed", acquired: "Acquired", redevelopment: "In redevelopment", operating: "Operating" }; return labels[value] || (value ? value.replace(/_/g, " ") : "Not checked"); }
function evidenceStatus(value) { return value == null || String(value).trim() === "" ? "Unknown · no documented evidence" : "Documented · " + String(value); }
function safeHttps(url) { try { var u = new URL(url, window.location.href); return u.protocol === "https:" ? u.href : null; } catch (e) { return null; } }
function detailHtml(s) {
  var facts = [
    ["Record ID", s.id], ["Asset type", labelType(s.t)], ["Status", STATUS_LABEL[s.s] || s.s], ["Confidence", s.g ? "Grade " + s.g + " · " + text(s.why, "Reason not reported") : "Not graded"],
    ["Cohort eligibility", (isRetired(s) ? "Retired candidate" : "") + (isRetired(s) && isWatchlist(s) ? " · " : "") + (isWatchlist(s) ? "Watchlist" : "") || "Neither flag is set"],
    ["Location", [s.co && s.co + " County", s.st].filter(Boolean).join(", ") || "Not reported"],
    ["Coordinates", s._valid ? Number(s.la).toFixed(4) + ", " + Number(s.lo).toFixed(4) + " · valid range" : text(s.pin_reason, "Missing or invalid latitude/longitude")],
    ["Balancing authority", text(s.ba)], ["ISO / RTO", text(s.iso, "Unmapped")],
    ["Geography proxy", yes(s.bp) ? "Proxy match: " + text(s.bpc) + " from " + text(s.bpd) + (s.bpk != null ? " · " + fmt(s.bpk) + " km" : "") + " · " + text(s.bpo) : "No proxy flag"],
    ["Physical site crosswalk", text(s.psi, "Not confirmed")], ["Nearby operating / planned EIA IDs", nearbySummary(s)],
    ["Last unit retirement", text(s.ltry)], ["Planned retirement window", plannedText(s)], ["Last EPA report", s.gy ? String(s.gy) + " · reporting history only, not a closure date" : "Not reported"],
    ["Confirmed closure year", s.cy || "Not reported"], ["Build year", s.by || "Not reported"],
    ["Last operator", text(s.op)], ["Current owner", text(s.ow)], ["Deal review status", dealLabel(s.ds)],
    ["Site control", evidenceStatus(s.sc)], ["Utility territory", evidenceStatus(s.ut)],
    ["Load service", evidenceStatus(s.ls) + (s.lmw != null ? " · " + fmt(s.lmw) + " MW documented" : " · verified MW unknown")],
    ["Redevelopment evidence", s.rv == null ? "Unknown · no positive evidence recorded" : yes(s.rv) ? "Positive evidence recorded" : "Reviewed · no positive evidence found"],
    ["Repower signal", s.rp == null ? "Unknown" : yes(s.rp) ? "Yes" : "No"], ["Paper-record check", yes(s.pp) ? "Needed" : "Not flagged"],
    ["Nearest substation", text(s.sn) + (s.sk != null ? " · " + fmt(s.sk, 3) + " km" : "") + (s.skv != null ? " · " + fmt(s.skv, 0) + " kV" : "")],
    ["Nearest substation feature ID", text(s.nsi)], ["Substation voltage ambiguity", s.nsva == null ? "Not reported" : yes(s.nsva) ? "Ambiguous nearby voltage" : "Not flagged"], ["Substation feature IDs within 5 km", text(s.nsf5)],
    ["Nearest transmission line", (s.lk != null ? fmt(s.lk, 3) + " km" : "Not reported") + (s.lkv != null ? " · " + fmt(s.lkv, 0) + " kV within 2 km" : "")],
    ["Nearest line feature ID", text(s.nlf)], ["Nearest line reported status", text(s.nls)], ["Nearest line source date", text(s.nld)], ["Nearest line reported voltage", s.nlv == null ? "Not reported" : fmt(s.nlv, 0) + " kV"],
    ["Line voltage ambiguity", s.nlva == null ? "Not reported" : yes(s.nlva) ? "Ambiguous nearby voltage" : "Not flagged"], ["Line feature IDs within 2 km", text(s.nlf2)], ["Line feature IDs within 5 km", text(s.nlf5)],
    ["Grid evidence", yes(s.gc) ? "Geographic corroboration reported; does not establish energized service" : "Not corroborated in this dataset"],
    ["2025 capacity factor", s.cf != null ? fmt(Number(s.cf) * 100, 1) + "% · low-output proxy is not proof of curtailment" : "Not reported"],
    ["Peak reported GHG", s.ghg != null ? fmt(s.ghg, 0) + " tCO₂e" + (s.gy ? " · last EPA year " + s.gy : "") : "Not reported"]
  ];
  var basis = siteBasisRows(s).map(function (r) { return '<div class="detail-item"><b>' + esc(r[0]) + '</b>' + esc(r[1] == null ? "Unknown" : fmt(r[1]) + " MW") + '<div class="small">' + esc(r[2]) + '</div></div>'; }).join("");
  var factsHtml = facts.map(function (f) { return '<div class="detail-item"><b>' + esc(f[0]) + '</b>' + esc(f[1]) + '</div>'; }).join("");
  var review = reviewMarkup(s);
  var sourceList = (Array.isArray(s.src) ? s.src : []).map(function (i) { return SOURCES[i]; }).filter(Boolean);
  var sourcesHtml = sourceList.length ? '<div class="detail-item full"><b>Record source set</b>' + esc(sourceList.join(" · ")) + '</div>' : '<div class="detail-item full"><b>Record source set</b>See field-level provenance download.</div>';
  var links = [];
  var osm = s._valid ? 'https://www.openstreetmap.org/?mlat=' + encodeURIComponent(s.la) + '&mlon=' + encodeURIComponent(s.lo) + '#map=13/' + encodeURIComponent(s.la) + '/' + encodeURIComponent(s.lo) : null;
  if (osm) links.push('<a target="_blank" rel="noopener" href="' + osm + '">OpenStreetMap</a>');
  if (safeHttps(s.du)) links.push('<a target="_blank" rel="noopener" href="' + esc(safeHttps(s.du)) + '">Review source</a>');
  return '<div class="detail-grid">' + factsHtml + basis + sourcesHtml + review + '</div>' + (links.length ? '<div class="detail-links">' + links.join("") + '</div>' : "");
}
function reviewMarkup(s) {
  if (!(s.dt || s.dr || s.dn || s.du)) return "";
  var url = safeHttps(s.du);
  var desc = [s.dr ? "Latest review date " + s.dr : "Review date unknown", s.dt || "Source titles unknown", s.dn || "Reviewer notes unavailable"].join(" · ");
  return '<div class="detail-item full"><b>Recorded review sources and notes, ordered by review date</b><span>' + esc(desc) + '</span>' + (url ? ' · <a target="_blank" rel="noopener" href="' + esc(url) + '">Open source</a>' : " · Source link unavailable") + '<div class="small">Review findings do not establish a sale, site control, utility territory, or load service.</div></div>';
}
function resultCard(s) {
  var mw = basisValue(s, filt.basis), grade = s.g || "?", color = GRADE_COLOR[grade] || "#9aa7a1";
  var meta = [s.st, s.co && s.co + " County", STATUS_LABEL[s.s] || s.s, s.iso || "Unmapped"].filter(Boolean).join(" · ");
  var pin = s._valid ? '<button class="pin" type="button" data-locate="' + esc(s.id) + '">Locate</button>' : '<button class="pin" type="button" disabled title="' + esc(s.pin_reason || "Coordinates missing or outside valid latitude/longitude range") + '">No map point</button>';
  var detailsId = "record-" + encodeURIComponent(s.id);
  return '<li class="site-result" id="' + esc(detailsId) + '"><div class="result-row"><div class="result-main"><div class="result-title"><strong>' + esc(s.n) + '</strong><span class="badge grade" style="background:' + color + '">Grade ' + esc(grade) + '</span><span class="badge">' + esc(filt.cohort === "watchlist" ? "Watchlist · scheduled retirement nameplate" : filt.cohort === "retired" ? "Retired · retired nameplate" : "Record") + '</span></div><div class="result-meta"><span>' + esc(meta || "Location/status not reported") + '</span><span>' + esc(mw === null ? BASIS[filt.basis].label + ": unknown" : fmt(mw) + " MW · " + BASIS[filt.basis].label) + '</span></div></div><div class="result-actions">' + pin + '<details class="record-disclosure"><summary class="details-toggle">Details</summary><div class="site-detail">' + detailHtml(s) + '</div></details></div></div></li>';
}
function setupResultsEvents() {
  $("site-results").addEventListener("click", function (e) { var b = e.target.closest("[data-locate]"); if (b) locateSite(b.dataset.locate); });
  $("results-more").addEventListener("click", function () { visibleResults += 80; renderResults(); });
}
function openAccessibleDetail(id) {
  var index = current.findIndex(function (s) { return s.id === id; });
  if (index < 0) return;
  visibleResults = Math.max(visibleResults, index + 1); renderResults();
  var row = document.getElementById("record-" + encodeURIComponent(id));
  if (!row) return;
  var disclosure = row.querySelector("details.record-disclosure"); if (disclosure) disclosure.open = true;
  row.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
  var summary = row.querySelector("summary"); if (summary) summary.focus();
}
function renderResults() {
  var list = current.slice(0, visibleResults);
  $("site-results").innerHTML = list.map(resultCard).join("");
  $("results-more").hidden = current.length <= visibleResults;
  $("results-more").textContent = "Show more records (" + fmt(Math.min(80, current.length - visibleResults), 0) + ")";
  if (!current.length) $("site-results").innerHTML = '<li class="bundle-empty">No records match these filters. Reset filters or adjust the selected measure range.</li>';
}

// ---------- shortlist table ----------
var TABLE_COLS = [
  { key: "name", label: "Site", value: function (s) { return s.n || ""; } },
  { key: "state", label: "State", value: function (s) { return s.st || ""; } },
  { key: "type", label: "Asset type", value: function (s) { return labelType(s.t); } },
  { key: "retired_mw", label: "Retired nameplate MW", value: function (s) { return num(s.rmw); }, numeric: true },
  { key: "scheduled_mw", label: "Scheduled retirement MW · 2026–2030", value: function (s) { return num(s.tmw); }, numeric: true },
  { key: "grade", label: "Grade", value: function (s) { return s.g || ""; } },
  { key: "years", label: "Retirement years", value: function (s) { return tableState.cohort === "watchlist" ? plannedText(s) : (s.ltry || ""); } },
  { key: "grid", label: "Grid corroboration", value: function (s) { return yes(s.gc) ? "Reported" : "Not reported"; } },
  { key: "deal", label: "Deal status", value: function (s) { return dealLabel(s.ds); } },
  { key: "repower", label: "Repower signal", value: function (s) { return s.rp == null ? "Unknown" : yes(s.rp) ? "Yes" : "No"; } }
];
function setupCandidateTable() {
  $("candidate-tabs").innerHTML = '<button type="button" data-candidate="retired" aria-pressed="true">Retired cohort</button><button type="button" data-candidate="watchlist" aria-pressed="false">Watchlist</button><button type="button" data-candidate="combined" aria-pressed="false">Combined view</button>';
  $("candidate-tabs").addEventListener("click", function (e) { var b = e.target.closest("button[data-candidate]"); if (!b) return; tableState.cohort = b.dataset.candidate; tableState.shown = 25; tableState.sort = "retired_mw"; tableState.dir = -1; [].forEach.call(this.children, function (x) { x.setAttribute("aria-pressed", String(x === b)); }); renderCandidateTable(); });
  $("candidate-search").addEventListener("input", function () { tableState.search = this.value.toLowerCase().trim(); tableState.shown = 25; renderCandidateTable(); });
  $("candidate-more").addEventListener("click", function () { tableState.shown += 50; renderCandidateTable(); });
  $("candidate-head").addEventListener("click", function (e) { var b = e.target.closest("button[data-sort]"); if (!b) return; var key = b.dataset.sort; if (tableState.sort === key) tableState.dir *= -1; else { tableState.sort = key; tableState.dir = key.indexOf("_mw") >= 0 ? -1 : 1; } renderCandidateTable(); });
  $("candidate-body").addEventListener("click", function (e) { var b = e.target.closest("[data-table-locate]"); if (b) locateSite(b.dataset.tableLocate); });
  renderCandidateTable();
}
function candidateRows() {
  var retired = SITES.filter(function (s) { return isRetired(s) && num(s.rmw) !== null && num(s.rmw) >= 100; });
  var watch = SITES.filter(function (s) { return isWatchlist(s) && num(s.tmw) !== null && num(s.tmw) >= 100; });
  if (tableState.cohort === "retired") return retired;
  if (tableState.cohort === "watchlist") return watch;
  var mapRows = new Map();
  retired.forEach(function (s) { mapRows.set(s.id, s); });
  watch.forEach(function (s) { if (!mapRows.has(s.id)) mapRows.set(s.id, s); });
  return Array.from(mapRows.values());
}
function renderCandidateTable() {
  var head = $("candidate-head");
  head.innerHTML = '<th aria-label="Map location"></th>' + TABLE_COLS.map(function (c) { var sort = c.key === tableState.sort ? (tableState.dir > 0 ? "ascending" : "descending") : "none"; return '<th aria-sort="' + sort + '"' + (c.numeric ? ' class="num"' : "") + '><button type="button" data-sort="' + c.key + '">' + esc(c.label) + '</button></th>'; }).join("");
  var rows = candidateRows().filter(function (s) { return !tableState.search || [s.n, s.id, s.st, s.co, s.op, s.ow, s.iso].join(" ").toLowerCase().indexOf(tableState.search) >= 0; });
  var col = TABLE_COLS.find(function (c) { return c.key === tableState.sort; }) || TABLE_COLS[0];
  rows.sort(function (a, b) { var x = col.value(a), y = col.value(b); if (x == null || x === "") return 1; if (y == null || y === "") return -1; var cmp = col.numeric ? Number(x) - Number(y) : String(x).localeCompare(String(y), undefined, { numeric: true, sensitivity: "base" }); return cmp * tableState.dir || String(a.id).localeCompare(String(b.id)); });
  $("candidate-count").textContent = fmt(rows.length, 0) + " qualifying records · thresholds use each cohort’s separate measure";
  $("candidate-body").innerHTML = rows.slice(0, tableState.shown).map(function (s) {
    var pin = s._valid ? '<button class="table-pin" type="button" data-table-locate="' + esc(s.id) + '" aria-label="Locate ' + esc(s.n) + ' on map">⌖</button>' : '<button class="table-pin" type="button" disabled title="' + esc(s.pin_reason || "Coordinates missing or invalid") + '" aria-label="No valid map point for ' + esc(s.n) + '">⌖</button>';
    return '<tr><td>' + pin + '</td>' + TABLE_COLS.map(function (c) { var v = c.value(s); if (c.numeric && c.key.indexOf("_mw") >= 0) return '<td class="num">' + (num(v) === null ? "Unknown" : fmt(v) + " MW") + '</td>'; return '<td' + (c.numeric ? ' class="num"' : "") + '>' + esc(v == null ? "" : v) + '</td>'; }).join("") + '</tr>';
  }).join("");
  $("candidate-more").hidden = rows.length <= tableState.shown;
}

// ---------- bundle examples ----------
function featuredBundles() {
  var multis = BUNDLES.filter(function (b) { return b.kind === "multisite" && Array.isArray(b.members) && b.members.length > 1; });
  var byZone = new Map();
  multis.forEach(function (b) {
    var current = byZone.get(b.zone);
    var ids = b.members.map(function (m) { return m.id; }).slice().sort().join("|");
    var score = [Number(b.mw) >= 500 ? 1 : 0, Number(b.mw) || 0, -b.members.length, ids];
    if (!current || score[0] > current.score[0] || (score[0] === current.score[0] && (score[1] > current.score[1] || (score[1] === current.score[1] && ids < current.ids)))) byZone.set(b.zone, { b: b, score: score, ids: ids });
  });
  return Array.from(byZone.values()).map(function (x) { return x.b; }).sort(function (a, b) { return a.zone.localeCompare(b.zone); }).slice(0, 8);
}
function renderBundles() {
  if (!FEATURED.length) FEATURED = featuredBundles();
  var box = $("bundle-grid"); if (!box) return;
  var visible = FEATURED;
  $("bundle-count").textContent = visible.length ? "Showing " + visible.length + " of " + BUNDLES.length + " illustrative outputs · full file below" : "No eligible bundle illustrations in this release";
  if (!visible.length) { box.innerHTML = '<div class="bundle-empty">No multisite examples are available. The full downloads remain available below.</div>'; return; }
  box.innerHTML = visible.map(function (b, i) {
    var mw = num(b.mw), pct = mw === null ? 0 : Math.min(100, mw / 700 * 100), target = 500 / 700 * 100;
    return '<button class="bcard" type="button" data-bundle="' + i + '" aria-pressed="' + String(filt.focusBundle === i) + '"><h3>' + esc(b.zone) + '</h3><div class="mw">' + (mw === null ? "MW unknown" : fmt(mw) + ' <small>MW retired nameplate · ' + b.members.length + ' records</small>') + '</div><div class="meter" aria-label="Illustrative retired nameplate compared with 500 MW reference"><i style="width:' + pct + '%"></i><u style="left:' + target + '%"></u></div><ul>' + b.members.map(function (m) { return '<li><span>' + esc(m.n) + ', ' + esc(m.st || "State unknown") + '</span><span>' + fmt(m.mw) + ' MW · ' + esc(m.g || "Unrated") + ' · deal review ' + esc(dealLabel(m.deal_status)) + ' · site control ' + esc(text(m.site_control_status, "unknown")) + ' · utility ' + esc(text(m.utility_territory, "unknown")) + ' · load ' + esc(text(m.load_service_status, "unknown")) + '</span></li>'; }).join("") + '</ul><span class="small">Anchor: ' + esc(b.members.find(function (m) { return m.id === b.anchor_id; }) ? b.members.find(function (m) { return m.id === b.anchor_id; }).n : "Member not named") + ' · within ' + fmt(b.spread_km, 1) + ' km</span><span class="go">' + (filt.focusBundle === i ? "Focused · clear focus in filter panel" : "Focus matching members on the map") + '</span></button>';
  }).join("");
  box.querySelectorAll("[data-bundle]").forEach(function (button) { button.addEventListener("click", function () { var i = Number(button.dataset.bundle); filt.focusBundle = filt.focusBundle === i ? null : i; applyFilters(); if (filt.focusBundle !== null) fitFocusedBundle(); $("explorer").scrollIntoView(); }); });
}
function drawBundleOverlay() {
  if (!map || !bundleLayer) return;
  bundleLayer.clearLayers();
  if (filt.focusBundle === null) return;
  var b = FEATURED[filt.focusBundle]; if (!b) return;
  var members = b.members.filter(function (m) { var s = SITES.find(function (x) { return x.id === m.id; }); return s && s._valid && current.some(function (c) { return c.id === m.id; }); });
  members.forEach(function (m) {
    var s = SITES.find(function (x) { return x.id === m.id; });
    L.circleMarker([Number(s.la), Number(s.lo)], { radius: 11, color: css("--accent2"), weight: 2, fill: false, opacity: .95 }).bindTooltip("Illustrative group · " + esc(s.n)).addTo(bundleLayer);
  });
}
function fitFocusedBundle() {
  if (!map || filt.focusBundle === null) return;
  var b = FEATURED[filt.focusBundle]; if (!b) return;
  var points = b.members.map(function (m) { var s = SITES.find(function (x) { return x.id === m.id; }); return s && s._valid && current.some(function (c) { return c.id === s.id; }) ? [Number(s.la), Number(s.lo)] : null; }).filter(Boolean);
  if (!points.length) { $("map-footnote").textContent = "The focused illustration has no members with valid coordinates under the current filters. Clear the focus or filters to see matching points."; return; }
  if (points.length === 1) map.setView(points[0], 7); else map.fitBounds(L.latLngBounds(points).pad(.2), { maxZoom: 7 });
  $("map-footnote").textContent = "Focused illustration: " + b.zone + ". The counters and charts now show the filtered member set only; the grouping is not a power-service claim.";
}
function clearBundleFocus() {
  if (filt.focusBundle === null) return;
  filt.focusBundle = null; applyFilters();
  if (map && filt.state !== "all") fitSelectedState(filt.state);
  else if (map) map.fitBounds([[24.3, -125], [49.6, -66.5]]);
}

// ---------- five basis-specific charts and text alternatives ----------
function updateChartTheme() {
  if (!window.Chart) return;
  Chart.defaults.color = css("--muted"); Chart.defaults.borderColor = css("--line"); Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
}
function setupChartEngine() {
  if (!window.Chart) { $("chart-fallback").hidden = false; return; }
  updateChartTheme(); Chart.defaults.maintainAspectRatio = false; Chart.defaults.animation.duration = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 260;
  var tooltip = { callbacks: { label: function (c) { var n = c.parsed.x != null && c.chart.options.indexAxis === "y" ? c.parsed.x : c.parsed.y; return c.dataset.label + ": " + fmt(n) + " MW retired nameplate"; } } };
  var horizontal = function (id) { charts[id] = new Chart($("ch-" + id), { type: "bar", data: { labels: [], datasets: [] }, options: { indexAxis: "y", scales: { x: { stacked: true, title: { display: true, text: "Retired plant nameplate (MW)" }, ticks: { callback: function (v) { return fmt(v, 0); } } }, y: { stacked: true, grid: { display: false }, ticks: { autoSkip: false } } }, plugins: { legend: { position: "bottom", labels: { boxWidth: 9 } }, tooltip: tooltip } } }); };
  horizontal("iso"); horizontal("state");
  charts.type = new Chart($("ch-type"), { type: "bar", data: { labels: [], datasets: [{ data: [], backgroundColor: [] }] }, options: { indexAxis: "y", scales: { x: { title: { display: true, text: "Retired plant nameplate (MW)" }, ticks: { callback: function (v) { return fmt(v, 0); } } }, y: { grid: { display: false }, ticks: { autoSkip: false } } }, plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (c) { return fmt(c.parsed.x) + " MW retired nameplate · " + c.chart.$sites[c.dataIndex] + " records"; } } } } } });
  charts.grade = new Chart($("ch-grade"), { type: "doughnut", data: { labels: [], datasets: [{ data: [], backgroundColor: GRADES.map(function (g) { return g.color; }), borderWidth: 0 }] }, options: { cutout: "62%", plugins: { legend: { position: "right", labels: { boxWidth: 9 } }, tooltip: { callbacks: { label: function (c) { return c.label + ": " + fmt(c.parsed) + " MW retired nameplate · " + c.chart.$sites[c.dataIndex] + " records"; } } } } } });
  charts.size = new Chart($("ch-size"), { type: "bar", data: { labels: [], datasets: [] }, options: { scales: { x: { stacked: true, grid: { display: false }, title: { display: true, text: "Retired nameplate range (MW)" } }, y: { stacked: true, title: { display: true, text: "Records" } } }, plugins: { legend: { position: "bottom", labels: { boxWidth: 9 } } } } });
}
function grouped(list, keyFn) {
  var result = {};
  list.forEach(function (s) { var key = keyFn(s); if (!result[key]) result[key] = { knownMW: 0, records: 0, known: 0, unknown: 0, families: {}, familySites: {} }; var g = result[key]; g.records++; var mw = num(s.rmw); if (mw === null) g.unknown++; else { g.known++; g.knownMW += mw; var fam = s._family; g.families[fam] = (g.families[fam] || 0) + mw; g.familySites[fam] = (g.familySites[fam] || 0) + 1; } });
  return result;
}
function chartTable(id, rows, columns) {
  var el = $("table-" + id); el.innerHTML = '<table class="chart-table"><thead><tr>' + columns.map(function (c) { return '<th>' + esc(c.label) + '</th>'; }).join("") + '</tr></thead><tbody>' + rows.map(function (r) { return '<tr>' + columns.map(function (c) { return '<td' + (c.numeric ? ' class="num"' : "") + '>' + esc(c.get(r)) + '</td>'; }).join("") + '</tr>'; }).join("") + '</tbody></table>';
}
function drawHorizontal(id, data) {
  var labels = data.labels, groups = data.groups;
  if (charts[id]) {
    charts[id].data.labels = labels;
    charts[id].data.datasets = FAMILIES.map(function (f) { return { label: f.label, backgroundColor: f.color, borderWidth: 0, data: labels.map(function (label) { return groups[label] && groups[label].families[f.key] || 0; }) }; }).filter(function (ds) { return ds.data.some(function (v) { return v > 0; }); });
    charts[id].update();
  }
  var rows = labels.map(function (label) { return { label: label, g: groups[label] }; });
  chartTable(id, rows, [{ label: "Group", get: function (r) { return r.label; } }, { label: "Records", numeric: true, get: function (r) { return fmt(r.g.records, 0); } }, { label: "Known retired MW", numeric: true, get: function (r) { return fmt(r.g.knownMW); } }, { label: "Unknown retired MW", numeric: true, get: function (r) { return fmt(r.g.unknown, 0) + " records"; } }]);
}
var BANDS = [["< 50", 0, 50], ["50–99", 50, 100], ["100–249", 100, 250], ["250–499", 250, 500], ["500–999", 500, 1000], ["1,000–1,999", 1000, 2000], ["2,000+", 2000, Infinity], ["MW unknown", null, null]];
function updateCharts() {
  var retiredView = current;
  if (!document.getElementById("ch-iso")) return;
  var iso = grouped(retiredView, function (s) { return text(s.iso, "Unmapped"); });
  var isoKeys = Object.keys(iso).sort(function (a, b) { return iso[b].knownMW - iso[a].knownMW || a.localeCompare(b); }); drawHorizontal("iso", { labels: isoKeys, groups: iso });
  var state = grouped(retiredView, function (s) { return text(s.st, "Unmapped"); });
  var stateKeysAll = Object.keys(state).sort(function (a, b) { return state[b].knownMW - state[a].knownMW || a.localeCompare(b); });
  var stateKeys = stateKeysAll.slice(0, 15); if (stateKeysAll.length > 15 && state.Unmapped && !stateKeys.includes("Unmapped")) stateKeys.push("Unmapped");
  drawHorizontal("state", { labels: stateKeys, groups: state });
  var type = grouped(retiredView, function (s) { return labelType(s.t); }), typeKeys = Object.keys(type).sort(function (a, b) { return type[b].knownMW - type[a].knownMW || a.localeCompare(b); });
  if (charts.type) { charts.type.data.labels = typeKeys; charts.type.data.datasets[0].data = typeKeys.map(function (k) { return Math.round(type[k].knownMW); }); charts.type.data.datasets[0].backgroundColor = typeKeys.map(function (k) { var key = Object.keys(TYPE_LABEL).find(function (t) { return TYPE_LABEL[t] === k; }); return FAMILY[FAMILY_BY_TYPE[key] || "industry"].color; }); charts.type.$sites = typeKeys.map(function (k) { return type[k].known; }); charts.type.update(); }
  chartTable("type", typeKeys.map(function (k) { return { label: k, g: type[k] }; }), [{ label: "Asset type", get: function (r) { return r.label; } }, { label: "Records", numeric: true, get: function (r) { return fmt(r.g.records, 0); } }, { label: "Known retired MW", numeric: true, get: function (r) { return fmt(r.g.knownMW); } }, { label: "Unknown MW records", numeric: true, get: function (r) { return fmt(r.g.unknown, 0); } }]);
  var grade = grouped(retiredView, function (s) { return s.g || "Unmapped"; }), gradeKeys = GRADES.map(function (g) { return g.key; }).concat(Object.keys(grade).filter(function (g) { return !GRADE_COLOR[g]; }).sort());
  if (charts.grade) { charts.grade.data.labels = gradeKeys.map(function (g) { return g === "Unmapped" ? g : "Grade " + g; }); charts.grade.data.datasets[0].data = gradeKeys.map(function (g) { return Math.round((grade[g] && grade[g].knownMW) || 0); }); charts.grade.data.datasets[0].backgroundColor = gradeKeys.map(function (g) { return GRADE_COLOR[g] || "#65766d"; }); charts.grade.$sites = gradeKeys.map(function (g) { return grade[g] ? grade[g].known : 0; }); charts.grade.update(); }
  chartTable("grade", gradeKeys.map(function (k) { return { label: k === "Unmapped" ? k : "Grade " + k, g: grade[k] || { records: 0, knownMW: 0, unknown: 0 } }; }), [{ label: "Grade", get: function (r) { return r.label; } }, { label: "Records", numeric: true, get: function (r) { return fmt(r.g.records, 0); } }, { label: "Known retired MW", numeric: true, get: function (r) { return fmt(r.g.knownMW); } }, { label: "Unknown MW records", numeric: true, get: function (r) { return fmt(r.g.unknown, 0); } }]);
  var bandCounts = BANDS.map(function () { return { records: 0, byFam: {} }; });
  retiredView.forEach(function (s) { var mw = num(s.rmw), i = mw === null ? BANDS.length - 1 : BANDS.findIndex(function (b) { return b[1] !== null && mw >= b[1] && mw < b[2]; }); if (i < 0) return; bandCounts[i].records++; var fam = s._family; bandCounts[i].byFam[fam] = (bandCounts[i].byFam[fam] || 0) + 1; });
  if (charts.size) { charts.size.data.labels = BANDS.map(function (b) { return b[0]; }); charts.size.data.datasets = FAMILIES.map(function (f) { return { label: f.label, backgroundColor: f.color, borderWidth: 0, data: bandCounts.map(function (b) { return b.byFam[f.key] || 0; }) }; }).filter(function (ds) { return ds.data.some(function (v) { return v > 0; }); }); charts.size.update(); }
  chartTable("size", BANDS.map(function (b, i) { return { label: b[0], data: bandCounts[i] }; }), [{ label: "Retired nameplate band", get: function (r) { return r.label; } }, { label: "Records", numeric: true, get: function (r) { return fmt(r.data.records, 0); } }]);
}

function renderFooter() {
  $("f-retrieved").textContent = META.data_retrieved || "Not reported";
  $("f-revision").textContent = META.input_revision || "Not reported";
  $("f-build-revision").textContent = META.build_revision || "Not reported";
  $("f-repo").href = META.repo || "https://github.com/lispmeister/AI-energy-arbitrage-opportunities";
}
document.addEventListener("DOMContentLoaded", boot);
})();
