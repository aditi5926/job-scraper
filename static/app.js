"use strict";

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------
let CONFIG = null;       // /api/sources response
let LAST_JOBS = [];      // most recent result set (for CSV + sorting)
let SORT = { key: "date_posted", dir: -1 };

const $ = (sel) => document.querySelector(sel);

// ---------------------------------------------------------------------------
// Boot: load source list and build the form controls
// ---------------------------------------------------------------------------
async function boot() {
  const res = await fetch("api/sources");
  CONFIG = await res.json();

  // Level + age selects. Pass dedicated label maps so "any" reads correctly in
  // each (the level "any" and age "any" share the value but need different text).
  fillSelect($("#level"), CONFIG.levels, "any", LEVEL_LABELS);
  fillSelect($("#age"), CONFIG.age_presets, "7d", AGE_LABELS);

  // Source checkboxes, grouped.
  const container = $("#sources");
  for (const [group, items] of Object.entries(CONFIG.groups)) {
    const block = document.createElement("div");
    block.className = "source-group";
    block.innerHTML = `<h4>${group}</h4>`;
    const checks = document.createElement("div");
    checks.className = "checks";
    for (const p of items) {
      const id = `src-${p.id}`;
      // Default-check reliable company sites so first search returns something.
      const pre = p.tier === "reliable" && group === "Company Sites";
      const lbl = document.createElement("label");
      lbl.className = "check";
      lbl.innerHTML =
        `<input type="checkbox" value="${p.id}" id="${id}" ${pre ? "checked" : ""}/>` +
        `${p.label} <span class="badge ${p.tier}">${p.tier.replace("_", " ")}</span>`;
      checks.appendChild(lbl);
    }
    block.appendChild(checks);
    container.appendChild(block);
  }

  addCustomRow(); // start with one empty custom-company row
}

function fillSelect(sel, values, def, labels) {
  sel.innerHTML = "";
  for (const v of values) {
    const opt = document.createElement("option");
    opt.value = v;
    opt.textContent = (labels && labels[v]) || v;
    if (v === def) opt.selected = true;
    sel.appendChild(opt);
  }
}

const LEVEL_LABELS = {
  any: "Any level", entry: "Entry", mid: "Mid", senior: "Senior", staff: "Staff",
};
const AGE_LABELS = {
  "24h": "Last 24 hours", "3d": "Last 3 days", "7d": "Last 7 days",
  "30d": "Last 30 days", any: "Any time",
};

// ---------------------------------------------------------------------------
// Custom-company rows
// ---------------------------------------------------------------------------
function addCustomRow() {
  const row = document.createElement("div");
  row.className = "custom-row";
  const opts = (CONFIG.custom_ats || [])
    .map((a) => `<option value="${a}">${a}</option>`)
    .join("");
  row.innerHTML =
    `<select class="custom-ats">${opts}</select>` +
    `<input type="text" class="custom-slug" placeholder="company slug, e.g. stripe, airbnb" />` +
    `<button type="button" class="ghost remove">✕</button>`;
  row.querySelector(".remove").addEventListener("click", () => row.remove());
  $("#custom-rows").appendChild(row);
}

function collectCustom() {
  const custom = {};
  document.querySelectorAll(".custom-row").forEach((row) => {
    const ats = row.querySelector(".custom-ats").value;
    const slug = row.querySelector(".custom-slug").value.trim();
    if (slug) {
      (custom[ats] = custom[ats] || []).push(slug);
    }
  });
  return custom;
}

// ---------------------------------------------------------------------------
// Search
// ---------------------------------------------------------------------------
async function runSearch(evt) {
  evt.preventDefault();
  const sources = Array.from(
    document.querySelectorAll("#sources input:checked")
  ).map((c) => c.value);
  const custom = collectCustom();

  if (sources.length === 0 && Object.keys(custom).length === 0) {
    alert("Pick at least one source (or add a company).");
    return;
  }

  const body = {
    query: $("#query").value,
    location: $("#location").value,
    level: $("#level").value,
    age: $("#age").value,
    limit: $("#limit").value,
    country_indeed: $("#country").value,
    sources,
    custom,
  };

  setLoading(true);
  $("#summary").textContent = "Searching…";
  try {
    const res = await fetch("api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) {
      $("#summary").textContent = data.error || "Search failed.";
      return;
    }
    LAST_JOBS = data.jobs || [];
    renderStatus(data.status || []);
    renderTable();
    $("#summary").textContent = `${data.total} job${data.total === 1 ? "" : "s"} found.`;
    $("#export").disabled = LAST_JOBS.length === 0;
  } catch (e) {
    $("#summary").textContent = "Network error: " + e.message;
  } finally {
    setLoading(false);
  }
}

function setLoading(on) {
  $("#search-form").classList.toggle("loading", on);
  $("#go").disabled = on;
}

function renderStatus(statuses) {
  const banner = $("#status-banner");
  banner.innerHTML = "";
  for (const s of statuses) {
    const chip = document.createElement("span");
    chip.className = "chip " + (s.ok ? "ok" : "bad");
    const detail = s.ok ? `${s.count}` : (s.message || "failed");
    chip.textContent = `${s.source}: ${detail}`;
    chip.title = s.message || "";
    banner.appendChild(chip);
  }
}

// ---------------------------------------------------------------------------
// Results table
// ---------------------------------------------------------------------------
function renderTable() {
  const table = $("#results");
  const tbody = table.querySelector("tbody");
  const empty = $("#empty");
  tbody.innerHTML = "";

  if (LAST_JOBS.length === 0) {
    table.hidden = true;
    empty.hidden = false;
    return;
  }
  empty.hidden = true;
  table.hidden = false;

  const sorted = [...LAST_JOBS].sort((a, b) => {
    const x = (a[SORT.key] || "").toString().toLowerCase();
    const y = (b[SORT.key] || "").toString().toLowerCase();
    return x < y ? -SORT.dir : x > y ? SORT.dir : 0;
  });

  for (const j of sorted) {
    const tr = document.createElement("tr");
    tr.innerHTML =
      `<td>${j.url ? `<a href="${j.url}" target="_blank" rel="noopener">${esc(j.title)}</a>` : esc(j.title)}</td>` +
      `<td>${esc(j.company)}</td>` +
      `<td>${esc(j.location)}</td>` +
      `<td>${j.level ? `<span class="lvl">${esc(j.level)}</span>` : ""}</td>` +
      `<td>${esc(j.date_posted)}</td>` +
      `<td>${esc(j.source)}</td>`;
    tbody.appendChild(tr);
  }
}

function esc(s) {
  return (s == null ? "" : String(s)).replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])
  );
}

function initSorting() {
  document.querySelectorAll("#results th").forEach((th) => {
    th.addEventListener("click", () => {
      const key = th.dataset.key;
      SORT.dir = SORT.key === key ? -SORT.dir : 1;
      SORT.key = key;
      renderTable();
    });
  });
}

// ---------------------------------------------------------------------------
// CSV export (client-side)
// ---------------------------------------------------------------------------
function exportCsv() {
  if (LAST_JOBS.length === 0) return;
  const cols = ["title", "company", "location", "level", "date_posted", "source", "url"];
  const lines = [cols.join(",")];
  for (const j of LAST_JOBS) {
    lines.push(cols.map((c) => csvCell(j[c])).join(","));
  }
  const blob = new Blob([lines.join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "jobs.csv";
  a.click();
  URL.revokeObjectURL(a.href);
}

function csvCell(v) {
  const s = v == null ? "" : String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

// ---------------------------------------------------------------------------
// Wire up
// ---------------------------------------------------------------------------
$("#search-form").addEventListener("submit", runSearch);
$("#add-custom").addEventListener("click", addCustomRow);
$("#export").addEventListener("click", exportCsv);
initSorting();
boot();
