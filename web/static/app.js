"use strict";

const form = document.querySelector("#filter-form");
const statusMessage = document.querySelector("#app-status");
const errorState = document.querySelector("#error-state");
const errorMessage = document.querySelector("#error-message");
const emptyState = document.querySelector("#empty-state");
const dashboard = document.querySelector("#dashboard-content");
const sourceStatus = document.querySelector("#source-status");
let requestGeneration = 0;

const integerFormat = new Intl.NumberFormat("en-CA");

function formatCad(cents) {
  const amount = Number.isSafeInteger(cents) ? cents : 0;
  const sign = amount < 0 ? "-" : "";
  const absolute = Math.abs(amount);
  const dollars = Math.floor(absolute / 100);
  const remainder = String(absolute % 100).padStart(2, "0");
  return `${sign}$${integerFormat.format(dollars)}.${remainder} CAD`;
}

function formatRate(decimalText) {
  if (decimalText === null || decimalText === undefined) return "—";
  return `${(Number(decimalText) * 100).toFixed(2)}%`;
}

function titleCase(value) {
  return value.replaceAll("_", " ").replace(/\b\w/g, character => character.toUpperCase());
}

function readableDate(value) {
  if (!value) return "—";
  const date = new Date(value.length === 10 ? `${value}T00:00:00Z` : value);
  return new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" }).format(date);
}

function transactionParams() {
  const params = new URLSearchParams();
  const data = new FormData(form);
  for (const name of ["start_date", "end_date", "status", "province", "city", "category"]) {
    const value = String(data.get(name) || "").trim();
    if (value) params.set(name, value);
  }
  return params;
}

function allParams() {
  const params = transactionParams();
  const data = new FormData(form);
  for (const name of ["anomaly_type", "minimum_severity"]) {
    const value = String(data.get(name) || "").trim();
    if (value) params.set(name, value);
  }
  return params;
}

function endpoint(path, params, extras = {}) {
  const query = new URLSearchParams(params);
  for (const [key, value] of Object.entries(extras)) query.set(key, value);
  return `${path}${query.size ? `?${query}` : ""}`;
}

async function fetchJson(url) {
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;
    try {
      const payload = await response.json();
      if (payload.detail) detail = payload.detail;
    } catch (_) {
      // Keep the generic sanitized message.
    }
    throw new Error(detail);
  }
  return response.json();
}

function populateSelect(id, values, placeholder) {
  const select = document.querySelector(`#${id}`);
  select.replaceChildren();
  const empty = document.createElement("option");
  empty.value = "";
  empty.textContent = placeholder;
  select.append(empty);
  for (const value of values) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = titleCase(value);
    select.append(option);
  }
}

function restoreFiltersFromUrl() {
  const params = new URLSearchParams(window.location.search);
  for (const [name, value] of params.entries()) {
    const control = form.elements.namedItem(name);
    if (control) control.value = value;
  }
}

async function loadFilterOptions() {
  const options = await fetchJson("/api/filters");
  populateSelect("status-filter", options.statuses, "All statuses");
  populateSelect("province-filter", options.provinces, "All provinces");
  populateSelect("city-filter", options.cities, "All cities");
  populateSelect("category-filter", options.categories, "All categories");
  populateSelect("anomaly-filter", options.anomaly_types, "All signal types");
  populateSelect("severity-filter", options.severities, "Any severity");
  document.querySelector("#start-date").min = options.minimum_date || "";
  document.querySelector("#start-date").max = options.maximum_date || "";
  document.querySelector("#end-date").min = options.minimum_date || "";
  document.querySelector("#end-date").max = options.maximum_date || "";
  restoreFiltersFromUrl();
  sourceStatus.className = "source-status is-ready";
  sourceStatus.lastElementChild.textContent = `${options.source_type.toUpperCase()} snapshot · UTC`;
}

function setMetric(id, value) {
  document.querySelector(`#${id}`).textContent = value;
}

function renderSummary(summary) {
  setMetric("metric-approved-value", formatCad(summary.approved_amount_cents));
  setMetric("metric-total", integerFormat.format(summary.transaction_count));
  setMetric("metric-approved", integerFormat.format(summary.approved_transaction_count));
  setMetric("metric-approval-rate", `${formatRate(summary.approval_rate)} approval rate`);
  setMetric("metric-reversals", integerFormat.format(summary.reversal_count));
  setMetric("metric-reversal-value", `${formatCad(summary.reversed_amount_cents)} reversal proxy`);
  setMetric("metric-customers", integerFormat.format(summary.unique_customer_count));
  setMetric("metric-merchants", integerFormat.format(summary.merchant_location_count));
  setMetric("metric-anomalies", integerFormat.format(summary.anomaly_count));
  document.querySelector("#period-label").textContent = summary.period_start_utc
    ? `${readableDate(summary.period_start_utc)} — ${readableDate(summary.period_end_utc)}`
    : "No active UTC period";
  renderBars("status-bars", summary.status_distribution, "transaction_count");
  renderBars("province-bars", [...summary.province_distribution].sort((a, b) => b.transaction_count - a.transaction_count).slice(0, 8), "transaction_count");
}

function renderBars(containerId, rows, valueKey) {
  const container = document.querySelector(`#${containerId}`);
  container.replaceChildren();
  if (!rows.length) {
    const note = document.createElement("p");
    note.className = "app-status";
    note.textContent = "No values in this population.";
    container.append(note);
    return;
  }
  const maximum = Math.max(...rows.map(row => row[valueKey]), 1);
  for (const row of rows) {
    const wrapper = document.createElement("div");
    wrapper.className = "bar-row";
    const label = document.createElement("span");
    label.className = "bar-label";
    label.title = titleCase(row.key);
    label.textContent = titleCase(row.key);
    const track = document.createElement("div");
    track.className = "bar-track";
    track.setAttribute("aria-hidden", "true");
    const fill = document.createElement("div");
    fill.className = "bar-fill";
    fill.style.width = `${Math.max((row[valueKey] / maximum) * 100, 1)}%`;
    track.append(fill);
    const value = document.createElement("span");
    value.className = "bar-value";
    value.textContent = integerFormat.format(row[valueKey]);
    wrapper.append(label, track, value);
    container.append(wrapper);
  }
}

function svgElement(name, attributes = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, String(value));
  return element;
}

function renderLineChart(containerId, rows, valueKey, accessibleLabel, valueFormatter) {
  const container = document.querySelector(`#${containerId}`);
  container.replaceChildren();
  if (!rows.length) {
    container.textContent = "No daily values in this population.";
    return;
  }
  const width = 760;
  const height = 230;
  const padding = { top: 18, right: 12, bottom: 32, left: 12 };
  const maximum = Math.max(...rows.map(row => row[valueKey]), 1);
  const x = index => padding.left + (index / Math.max(rows.length - 1, 1)) * (width - padding.left - padding.right);
  const y = value => height - padding.bottom - (value / maximum) * (height - padding.top - padding.bottom);
  const points = rows.map((row, index) => `${x(index).toFixed(2)},${y(row[valueKey]).toFixed(2)}`).join(" ");
  const svg = svgElement("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": accessibleLabel });
  const title = svgElement("title");
  title.textContent = accessibleLabel;
  svg.append(title);
  for (const ratio of [0, 0.5, 1]) {
    const lineY = padding.top + ratio * (height - padding.top - padding.bottom);
    svg.append(svgElement("line", { x1: padding.left, x2: width - padding.right, y1: lineY, y2: lineY, class: "chart-gridline" }));
  }
  const areaPoints = `${padding.left},${height - padding.bottom} ${points} ${width - padding.right},${height - padding.bottom}`;
  const defs = svgElement("defs");
  const gradient = svgElement("linearGradient", { id: `${containerId}-fill`, x1: 0, y1: 0, x2: 0, y2: 1 });
  gradient.append(svgElement("stop", { offset: "0%", "stop-color": "#0b7568", "stop-opacity": "0.45" }));
  gradient.append(svgElement("stop", { offset: "100%", "stop-color": "#0b7568", "stop-opacity": "0" }));
  defs.append(gradient);
  svg.append(defs);
  const area = svgElement("polygon", { points: areaPoints, fill: `url(#${containerId}-fill)` });
  const line = svgElement("polyline", { points, class: "chart-line" });
  svg.append(area, line);
  container.append(svg);
  const footnote = document.createElement("div");
  footnote.className = "chart-footnote";
  const first = document.createElement("span");
  first.textContent = readableDate(rows[0].period_start);
  const peak = document.createElement("span");
  peak.textContent = `Peak ${valueFormatter(maximum)}`;
  const last = document.createElement("span");
  last.textContent = readableDate(rows.at(-1).period_start);
  footnote.append(first, peak, last);
  container.append(footnote);
}

function appendCell(row, value) {
  const cell = document.createElement("td");
  cell.textContent = value;
  row.append(cell);
}

function renderMerchants(items) {
  const body = document.querySelector("#merchant-table");
  body.replaceChildren();
  for (const item of items) {
    const row = document.createElement("tr");
    appendCell(row, `${item.merchant_name} · ${item.city}, ${item.province}`);
    appendCell(row, titleCase(item.category));
    appendCell(row, integerFormat.format(item.approved_transaction_count));
    appendCell(row, formatCad(item.approved_revenue_cents));
    body.append(row);
  }
}

function renderCustomers(items) {
  const body = document.querySelector("#customer-table");
  body.replaceChildren();
  for (const item of items) {
    const row = document.createElement("tr");
    appendCell(row, item.account_id);
    appendCell(row, integerFormat.format(item.approved_transaction_count));
    appendCell(row, formatCad(item.approved_spend_cents));
    appendCell(row, formatRate(item.approval_rate));
    body.append(row);
  }
}

function evidenceList(evidence, ruleId) {
  const list = document.createElement("dl");
  list.className = "evidence-grid";
  for (const [key, value] of Object.entries({ ...evidence, rule_id: ruleId })) {
    const term = document.createElement("dt");
    term.textContent = titleCase(key);
    const description = document.createElement("dd");
    description.textContent = String(value);
    list.append(term, description);
  }
  return list;
}

function renderAnomalies(payload) {
  renderBars("anomaly-bars", payload.counts_by_type, "count");
  const feed = document.querySelector("#anomaly-feed");
  feed.replaceChildren();
  if (!payload.items.length) {
    const panel = document.createElement("article");
    panel.className = "state-panel";
    panel.innerHTML = "<h3>No review signals match these filters.</h3><p>The absence of a flag is not a guarantee that activity is risk-free.</p>";
    feed.append(panel);
    return;
  }
  for (const anomaly of payload.items) {
    const card = document.createElement("article");
    card.className = "anomaly-card";
    card.dataset.severity = anomaly.severity;
    const top = document.createElement("div");
    top.className = "anomaly-card__top";
    const heading = document.createElement("strong");
    heading.textContent = titleCase(anomaly.anomaly_type);
    const severity = document.createElement("span");
    severity.className = "severity-pill";
    severity.dataset.severity = anomaly.severity;
    severity.textContent = anomaly.severity;
    top.append(heading, severity);
    const reason = document.createElement("p");
    reason.textContent = anomaly.reason;
    const context = document.createElement("div");
    context.className = "anomaly-context";
    for (const value of [
      anomaly.account_id,
      anomaly.merchant_location,
      anomaly.occurred_at_utc || anomaly.window_end_utc,
      anomaly.evidence.amount_cents !== undefined ? formatCad(anomaly.evidence.amount_cents) : null,
    ].filter(Boolean)) {
      const item = document.createElement("span");
      item.textContent = value.includes?.("T") ? readableDate(value) : value;
      context.append(item);
    }
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "Inspect technical evidence";
    details.append(summary, evidenceList(anomaly.evidence, anomaly.rule_id));
    card.append(top, reason, context, details);
    feed.append(card);
  }
}

function updateExportLinks() {
  const query = allParams();
  document.querySelector("#export-json").href = endpoint("/api/export/report.json", query);
  document.querySelector("#export-anomalies").href = endpoint("/api/export/anomalies.csv", query);
  document.querySelector("#export-daily").href = endpoint("/api/export/daily_metrics.csv", transactionParams());
}

function showError(error) {
  sourceStatus.className = "source-status is-error";
  sourceStatus.lastElementChild.textContent = "Source unavailable";
  statusMessage.textContent = "Analytics could not be refreshed.";
  statusMessage.className = "app-status";
  errorMessage.textContent = error.message || "Check the local data-source configuration and try again.";
  errorState.hidden = false;
  emptyState.hidden = true;
  dashboard.hidden = true;
}

async function loadDashboard() {
  const generation = ++requestGeneration;
  const txParams = transactionParams();
  const anomalyParams = allParams();
  errorState.hidden = true;
  emptyState.hidden = true;
  statusMessage.textContent = "Loading analytics…";
  statusMessage.className = "app-status is-loading";
  try {
    const [summary, time, merchants, customers, anomalies] = await Promise.all([
      fetchJson(endpoint("/api/summary", txParams)),
      fetchJson(endpoint("/api/time-series", txParams)),
      fetchJson(endpoint("/api/merchants", txParams, { page_size: 5, sort: "successful_revenue" })),
      fetchJson(endpoint("/api/customers", txParams, { page_size: 5, sort: "successful_spend" })),
      fetchJson(endpoint("/api/anomalies", anomalyParams, { page_size: 8 })),
    ]);
    if (generation !== requestGeneration) return;
    if (summary.transaction_count === 0) {
      dashboard.hidden = true;
      emptyState.hidden = false;
      statusMessage.textContent = "No records match the current filters.";
      statusMessage.className = "app-status";
      return;
    }
    renderSummary({ ...summary, anomaly_count: anomalies.page.total_items });
    renderLineChart("volume-chart", time.daily, "approved_transaction_count", "Daily approved transaction volume in UTC", value => integerFormat.format(value));
    renderLineChart("value-chart", time.daily, "approved_amount_cents", "Daily approved transaction value in Canadian cents", value => formatCad(value));
    renderMerchants(merchants.items);
    renderCustomers(customers.items);
    renderAnomalies(anomalies);
    updateExportLinks();
    dashboard.hidden = false;
    statusMessage.textContent = `${integerFormat.format(summary.transaction_count)} transactions in the current review set.`;
    statusMessage.className = "app-status";
  } catch (error) {
    if (generation === requestGeneration) showError(error);
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  const params = allParams();
  history.replaceState(null, "", `${location.pathname}${params.size ? `?${params}` : ""}`);
  loadDashboard();
});

document.querySelector("#reset-filters").addEventListener("click", () => {
  form.reset();
  history.replaceState(null, "", location.pathname);
  loadDashboard();
});

document.querySelector("#retry-button").addEventListener("click", loadDashboard);

(async function initialize() {
  try {
    await loadFilterOptions();
    await loadDashboard();
  } catch (error) {
    showError(error);
  }
})();
