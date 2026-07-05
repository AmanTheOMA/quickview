// Quickview frontend — talks to the Flask backend via fetch() and renders
// plain HTML tables/cards. No frameworks, no build step.

let currentColumns = [];
let currentDtypes = {};

const el = (id) => document.getElementById(id);

// ── Upload ─────────────────────────────────────────────────────────────

const dropzone = el("dropzone");
const fileInput = el("fileInput");

["dragover", "dragenter"].forEach((evt) =>
  dropzone.addEventListener(evt, (e) => { e.preventDefault(); dropzone.classList.add("dragover"); })
);
["dragleave", "drop"].forEach((evt) =>
  dropzone.addEventListener(evt, (e) => { e.preventDefault(); dropzone.classList.remove("dragover"); })
);
dropzone.addEventListener("drop", (e) => {
  const file = e.dataTransfer.files[0];
  if (file) uploadFile(file);
});
fileInput.addEventListener("change", () => {
  if (fileInput.files[0]) uploadFile(fileInput.files[0]);
});

el("changeFileBtn").addEventListener("click", () => {
  el("workspace").hidden = true;
  el("uploadSection").hidden = false;
  el("navFile").hidden = true;
});

async function uploadFile(file) {
  hide("uploadError");
  el("uploadLoading").hidden = false;

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/upload", { method: "POST", body: formData });
    const data = await res.json();
    el("uploadLoading").hidden = true;

    if (!res.ok) {
      showError("uploadError", data.error);
      return;
    }

    el("navFileName").textContent = data.filename;
    el("navFile").hidden = false;
    el("uploadSection").hidden = true;
    el("workspace").hidden = false;

    onDatasetLoaded(data.overview, data.describe, data.preview);
  } catch (err) {
    el("uploadLoading").hidden = true;
    showError("uploadError", "Upload failed — please try again.");
  }
}

function onDatasetLoaded(overview, describeRows, preview) {
  currentColumns = overview.column_names;
  currentDtypes = overview.dtypes;

  renderOverviewCards(overview);
  renderColumnControls();
  renderTable("previewHead", "previewBody", preview);
  renderDescribeTable(describeRows);
  el("matchedRows").textContent = `${overview.rows} rows`;
}

// ── Overview cards ───────────────────────────────────────────────────────

function renderOverviewCards(overview) {
  const cards = [
    { label: "Rows", value: overview.rows.toLocaleString() },
    { label: "Columns", value: overview.columns },
    { label: "Memory usage", value: formatBytes(overview.memory_usage_bytes) },
    { label: "Missing values", value: overview.total_missing.toLocaleString() },
    { label: "Duplicate rows", value: overview.duplicate_rows.toLocaleString() },
  ];
  el("overviewCards").innerHTML = cards
    .map((c) => `<div class="stat-card"><div class="stat-value">${c.value}</div><div class="stat-label">${c.label}</div></div>`)
    .join("");
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
}

// ── Column-dependent controls ─────────────────────────────────────────

function renderColumnControls() {
  const columnOptions = currentColumns.map((c) => `<option value="${c}">${c} (${currentDtypes[c]})</option>`).join("");

  el("sortCol").innerHTML = `<option value="">None</option>` + columnOptions;
  el("filterColumn").innerHTML = columnOptions;
  el("dropColumnSelect").innerHTML = columnOptions;
  el("chartX").innerHTML = columnOptions;
  el("chartY").innerHTML = columnOptions;
  el("chartHue").innerHTML = `<option value="">None</option>` + columnOptions;

  el("columnChecks").innerHTML = currentColumns
    .map((c) => `<label><input type="checkbox" class="col-check" value="${c}" checked> ${c}</label>`)
    .join("");
  document.querySelectorAll(".col-check").forEach((cb) => cb.addEventListener("change", fetchView));
}

// ── Table rendering ──────────────────────────────────────────────────────

function renderTable(headId, bodyId, rows) {
  const headEl = el(headId);
  const bodyEl = el(bodyId);

  if (!rows || rows.length === 0) {
    headEl.innerHTML = "";
    bodyEl.innerHTML = `<tr><td>No rows to display.</td></tr>`;
    return;
  }

  const columns = Object.keys(rows[0]);
  headEl.innerHTML = columns.map((c) => `<th>${c}</th>`).join("");
  bodyEl.innerHTML = rows
    .map((row) => `<tr>${columns.map((c) => `<td>${formatCell(row[c])}</td>`).join("")}</tr>`)
    .join("");
}

function formatCell(value) {
  if (value === null || value === undefined) return `<span class="muted">null</span>`;
  return String(value);
}

function renderDescribeTable(rows) {
  if (!rows || rows.length === 0) {
    el("describeHead").innerHTML = "";
    el("describeBody").innerHTML = "";
    return;
  }
  const columns = Object.keys(rows[0]);
  el("describeHead").innerHTML = columns.map((c) => `<th>${c}</th>`).join("");
  el("describeBody").innerHTML = rows
    .map((row) => `<tr>${columns.map((c) => `<td>${formatCell(row[c])}</td>`).join("")}</tr>`)
    .join("");
}

// ── View controls (head/tail/sample, search, sort, visible columns) ────

["viewMode", "viewRows", "sortCol", "sortDir"].forEach((id) =>
  el(id).addEventListener("change", fetchView)
);
let searchDebounce;
el("searchInput").addEventListener("input", () => {
  clearTimeout(searchDebounce);
  searchDebounce = setTimeout(fetchView, 300);
});

async function fetchView() {
  const checkedColumns = Array.from(document.querySelectorAll(".col-check:checked")).map((cb) => cb.value);

  const res = await fetch("/view", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      mode: el("viewMode").value,
      rows: el("viewRows").value,
      columns: checkedColumns,
      search: el("searchInput").value,
      sort_col: el("sortCol").value,
      sort_dir: el("sortDir").value,
    }),
  });
  const data = await res.json();
  if (!res.ok) return;

  renderTable("previewHead", "previewBody", data.preview);
  el("matchedRows").textContent = `${data.matched_rows} rows match`;
}

// ── Transform operations ────────────────────────────────────────────────

async function runTransform(payload) {
  hide("opFeedback");
  const res = await fetch("/transform", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();

  if (!res.ok) {
    showError("opFeedback", data.error);
    return;
  }

  currentColumns = data.overview.column_names;
  currentDtypes = data.overview.dtypes;

  renderOverviewCards(data.overview);
  renderColumnControls();
  renderTable("previewHead", "previewBody", data.preview);
  if (data.describe) renderDescribeTable(data.describe);
  el("searchInput").value = "";
  el("matchedRows").textContent = `${data.overview.rows} rows`;
  showFeedback("opFeedback", "Done.");
}

el("applyFilterBtn").addEventListener("click", () => {
  runTransform({
    action: "filter",
    column: el("filterColumn").value,
    operator: el("filterOperator").value,
    value: el("filterValue").value,
  });
});

el("dropColumnsBtn").addEventListener("click", () => {
  const columns = Array.from(el("dropColumnSelect").selectedOptions).map((o) => o.value);
  if (columns.length === 0) return;
  runTransform({ action: "drop_columns", columns });
});

el("dropnaBtn").addEventListener("click", () => runTransform({ action: "dropna" }));
el("fillMeanBtn").addEventListener("click", () => runTransform({ action: "fillna", method: "mean" }));
el("fillMedianBtn").addEventListener("click", () => runTransform({ action: "fillna", method: "median" }));
el("fillModeBtn").addEventListener("click", () => runTransform({ action: "fillna", method: "mode" }));
el("dropDuplicatesBtn").addEventListener("click", () => runTransform({ action: "drop_duplicates" }));
el("resetBtn").addEventListener("click", () => runTransform({ action: "reset" }));

// ── SQL workspace ────────────────────────────────────────────────────────

el("exampleQueries").addEventListener("change", (e) => {
  if (e.target.value) el("sqlEditor").value = e.target.value;
});

el("runSqlBtn").addEventListener("click", async () => {
  hide("sqlError");
  el("sqlRowCount").textContent = "Running…";

  const res = await fetch("/sql", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query: el("sqlEditor").value }),
  });
  const data = await res.json();

  if (!res.ok) {
    el("sqlRowCount").textContent = "";
    showError("sqlError", data.error);
    renderTable("sqlHead", "sqlBody", []);
    return;
  }

  el("sqlRowCount").textContent = `${data.row_count} rows`;
  renderTable("sqlHead", "sqlBody", data.preview);
});

// ── Visualization ────────────────────────────────────────────────────────

el("generateChartBtn").addEventListener("click", async () => {
  hide("chartError");

  const res = await fetch("/chart", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      chart_type: el("chartType").value,
      x: el("chartX").value,
      y: el("chartY").value,
      hue: el("chartHue").value,
    }),
  });
  const data = await res.json();

  if (!res.ok) {
    showError("chartError", data.error);
    el("chartArea").hidden = true;
    return;
  }

  el("chartImage").src = `data:image/png;base64,${data.image}`;
  el("chartArea").hidden = false;
});

el("clearChartBtn").addEventListener("click", () => {
  el("chartArea").hidden = true;
  el("chartImage").src = "";
  hide("chartError");
});

// ── Helpers ──────────────────────────────────────────────────────────────

function hide(id) {
  const target = el(id);
  target.hidden = true;
  target.classList.remove("is-error");
}

function showError(id, message) {
  const target = el(id);
  target.textContent = message;
  target.hidden = false;
  target.classList.add("is-error");
}

function showFeedback(id, message) {
  const target = el(id);
  target.textContent = message;
  target.hidden = false;
  target.classList.remove("is-error");
}
