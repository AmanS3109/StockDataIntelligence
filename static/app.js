/**
 * app.js — Stock Data Intelligence Dashboard
 * ============================================
 * Orchestrates the entire frontend:
 *   • Fetches company list and populates sidebar
 *   • Renders Chart.js line charts (close, MA, predictions)
 *   • Builds summary cards and data table
 *   • Handles stock comparison mode
 *   • Manages loading/toast UI states
 */

// ─── Constants ───────────────────────────────────────────────
const API = "";  // Same origin — no prefix needed

// ─── State ───────────────────────────────────────────────────
let companies = [];
let activeSymbol = null;
let priceChart = null;
let compareChart = null;
let returnsChart = null;

// Dataset visibility toggles
let showClose = true;
let showMA = false;
let showPred = false;

// ─── Chart.js Global Config ─────────────────────────────────
Chart.defaults.color = "#94a3b8";
Chart.defaults.borderColor = "rgba(148,163,184,0.08)";
Chart.defaults.font.family = "'Inter', sans-serif";

// ─── Initialization ─────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  loadCompanies();
});

// ─── API Helpers ─────────────────────────────────────────────
async function apiFetch(path) {
  const res = await fetch(`${API}${path}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

// ─── Loading & Toast ─────────────────────────────────────────
function showLoading() {
  document.getElementById("loading-overlay").classList.add("loading-overlay--visible");
}
function hideLoading() {
  document.getElementById("loading-overlay").classList.remove("loading-overlay--visible");
}
function showToast(message, icon = "✅") {
  const toast = document.getElementById("toast");
  document.getElementById("toast-text").textContent = message;
  document.getElementById("toast-icon").textContent = icon;
  toast.classList.add("toast--visible");
  setTimeout(() => toast.classList.remove("toast--visible"), 3000);
}

// ─── Load Companies ──────────────────────────────────────────
async function loadCompanies() {
  try {
    companies = await apiFetch("/companies");
    renderSidebar();
    populateCompareSelects();
  } catch (e) {
    showToast("Failed to load companies: " + e.message, "❌");
  }
}

function renderSidebar() {
  const list = document.getElementById("company-list");
  list.innerHTML = companies.map(c => `
    <li class="sidebar__item" id="sidebar-${c.symbol}"
        onclick="selectStock('${c.symbol}')">
      <span class="sidebar__symbol">${c.symbol}</span>
      <span class="sidebar__name">${c.name}</span>
    </li>
  `).join("");
}

function populateCompareSelects() {
  const opt = (c) => `<option value="${c.symbol}">${c.symbol} — ${c.name}</option>`;
  const opts = companies.map(opt).join("");

  document.getElementById("compare-select1").innerHTML =
    '<option value="">Select Stock 1</option>' + opts;
  document.getElementById("compare-select2").innerHTML =
    '<option value="">Select Stock 2</option>' + opts;
}

// ─── Select a Stock ──────────────────────────────────────────
async function selectStock(symbol) {
  activeSymbol = symbol;
  showLoading();

  // Update sidebar active state
  document.querySelectorAll(".sidebar__item").forEach(el =>
    el.classList.remove("sidebar__item--active")
  );
  const el = document.getElementById(`sidebar-${symbol}`);
  if (el) el.classList.add("sidebar__item--active");

  try {
    // Fetch data and summary in parallel
    const [stockRes, summaryRes] = await Promise.all([
      apiFetch(`/data/${symbol}`),
      apiFetch(`/summary/${symbol}`),
    ]);

    // Hide empty state, show stock view, hide compare
    document.getElementById("empty-state").style.display = "none";
    document.getElementById("stock-view").style.display = "block";
    document.getElementById("compare-view").style.display = "none";

    renderSummaryCards(summaryRes);
    renderPriceChart(stockRes.data, symbol);
    renderDataTable(stockRes.data);
    addVolatilityBadge(summaryRes);

    hideLoading();
    showToast(`Loaded ${symbol} data`, "📈");
  } catch (e) {
    hideLoading();
    showToast("Error: " + e.message, "❌");
  }
}

// ─── Summary Cards ───────────────────────────────────────────
function renderSummaryCards(summary) {
  const cards = document.getElementById("summary-cards");
  const fmt = (v) => v != null ? `$${v.toLocaleString()}` : "—";
  const pctFmt = (v) => v != null ? (v * 100).toFixed(2) + "%" : "—";

  cards.innerHTML = `
    <div class="summary-card fade-in-up delay-1">
      <div class="summary-card__label">Latest Close</div>
      <div class="summary-card__value summary-card__value--teal">${fmt(summary.latest_close)}</div>
      <div class="summary-card__sub">${summary.latest_date || ""}</div>
    </div>
    <div class="summary-card fade-in-up delay-2">
      <div class="summary-card__label">52-Week High</div>
      <div class="summary-card__value summary-card__value--green">${fmt(summary.high_52w)}</div>
      <div class="summary-card__sub">Rolling maximum</div>
    </div>
    <div class="summary-card fade-in-up delay-3">
      <div class="summary-card__label">52-Week Low</div>
      <div class="summary-card__value summary-card__value--red">${fmt(summary.low_52w)}</div>
      <div class="summary-card__sub">Rolling minimum</div>
    </div>
    <div class="summary-card fade-in-up delay-4">
      <div class="summary-card__label">Avg Close (52w)</div>
      <div class="summary-card__value">${fmt(summary.avg_close)}</div>
      <div class="summary-card__sub">${summary.total_data_points || 0} data points</div>
    </div>
    <div class="summary-card fade-in-up delay-5">
      <div class="summary-card__label">Volatility Score</div>
      <div class="summary-card__value summary-card__value--amber">${pctFmt(summary.current_volatility)}</div>
      <div class="summary-card__sub">20-day rolling σ</div>
    </div>
  `;
}

// ─── Volatility Badge in Sidebar ─────────────────────────────
function addVolatilityBadge(summary) {
  // Remove existing badges first
  document.querySelectorAll(".sidebar__badge").forEach(b => b.remove());

  const el = document.getElementById(`sidebar-${summary.symbol}`);
  if (!el) return;

  const vol = summary.current_volatility || 0;
  const isHigh = vol > 0.025;
  const badge = document.createElement("span");
  badge.className = `sidebar__badge ${isHigh ? "sidebar__badge--red" : ""}`;
  badge.textContent = isHigh ? "HIGH VOL" : "STABLE";
  el.appendChild(badge);
}

// ─── Price Chart ─────────────────────────────────────────────
function renderPriceChart(data, symbol) {
  document.getElementById("chart-symbol").textContent = symbol;

  const realData = data.filter(d => !d.is_prediction);
  const predData = data.filter(d => d.is_prediction);

  const allDates = data.map(d => d.date);
  const closeValues = data.map(d => d.is_prediction ? null : d.close);
  const maValues = data.map(d => d.is_prediction ? null : d.ma_7);

  // For predictions, build an array that connects from last real point
  const predValues = data.map((d, i) => {
    if (d.is_prediction) return d.close;
    // Include the last real data point so the line connects
    if (i === realData.length - 1) return d.close;
    return null;
  });

  // Destroy existing chart
  if (priceChart) priceChart.destroy();

  const ctx = document.getElementById("price-chart").getContext("2d");

  // Gradient fill for close price
  const gradient = ctx.createLinearGradient(0, 0, 0, 400);
  gradient.addColorStop(0, "rgba(6, 182, 212, 0.15)");
  gradient.addColorStop(1, "rgba(6, 182, 212, 0)");

  priceChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: allDates,
      datasets: [
        {
          label: "Close Price",
          data: closeValues,
          borderColor: "#06b6d4",
          backgroundColor: gradient,
          fill: true,
          tension: 0.3,
          pointRadius: 0,
          pointHoverRadius: 5,
          borderWidth: 2,
          hidden: !showClose,
        },
        {
          label: "7-Day MA",
          data: maValues,
          borderColor: "#f59e0b",
          backgroundColor: "transparent",
          fill: false,
          tension: 0.3,
          pointRadius: 0,
          borderWidth: 2,
          borderDash: [6, 3],
          hidden: !showMA,
        },
        {
          label: "ML Predicted",
          data: predValues,
          borderColor: "#8b5cf6",
          backgroundColor: "transparent",
          fill: false,
          tension: 0,
          pointRadius: 4,
          pointBackgroundColor: "#8b5cf6",
          borderWidth: 2.5,
          borderDash: [4, 4],
          hidden: !showPred,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          display: true,
          position: "bottom",
          labels: {
            usePointStyle: true,
            padding: 20,
            font: { size: 11, weight: "600" },
          },
        },
        tooltip: {
          backgroundColor: "rgba(17, 24, 39, 0.95)",
          titleFont: { size: 12, weight: "700" },
          bodyFont: { size: 11 },
          padding: 12,
          cornerRadius: 8,
          displayColors: true,
          callbacks: {
            label: (ctx) => {
              if (ctx.raw == null) return null;
              return ` ${ctx.dataset.label}: $${ctx.raw.toFixed(2)}`;
            },
          },
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: {
            maxTicksLimit: 10,
            font: { size: 10 },
          },
        },
        y: {
          grid: { color: "rgba(148,163,184,0.06)" },
          ticks: {
            font: { size: 10 },
            callback: (v) => "$" + v.toLocaleString(),
          },
        },
      },
    },
  });
}

// ─── Toggle Chart Datasets ──────────────────────────────────
function toggleDataset(key) {
  if (key === "close") showClose = !showClose;
  if (key === "ma")    showMA = !showMA;
  if (key === "pred")  showPred = !showPred;

  // Update button states
  document.getElementById("toggle-close").classList.toggle("toggle-btn--active", showClose);
  document.getElementById("toggle-ma").classList.toggle("toggle-btn--active", showMA);
  document.getElementById("toggle-pred").classList.toggle("toggle-btn--active", showPred);

  // Update chart visibility
  if (priceChart) {
    priceChart.data.datasets[0].hidden = !showClose;
    priceChart.data.datasets[1].hidden = !showMA;
    priceChart.data.datasets[2].hidden = !showPred;
    priceChart.update();
  }
}

// ─── Data Table ──────────────────────────────────────────────
function renderDataTable(data) {
  const tbody = document.getElementById("data-table-body");
  const fmt = (v, d = 2) => v != null ? Number(v).toFixed(d) : "—";
  const volFmt = (v) => v != null ? (Number(v) * 100).toFixed(2) + "%" : "—";
  const retClass = (v) => {
    if (v == null) return "";
    return v > 0 ? "positive" : v < 0 ? "negative" : "";
  };

  // Show most recent first
  const reversed = [...data].reverse();

  tbody.innerHTML = reversed.map(d => `
    <tr class="${d.is_prediction ? 'prediction-row' : ''}">
      <td>${d.date}${d.is_prediction ? ' 🔮' : ''}</td>
      <td>${d.is_prediction ? '—' : '$' + fmt(d.open)}</td>
      <td><strong>$${fmt(d.close)}</strong></td>
      <td>${d.is_prediction ? '—' : '$' + fmt(d.high)}</td>
      <td>${d.is_prediction ? '—' : '$' + fmt(d.low)}</td>
      <td>${d.is_prediction ? '—' : Number(d.volume || 0).toLocaleString()}</td>
      <td class="${retClass(d.daily_return)}">${d.daily_return != null ? (d.daily_return > 0 ? '+' : '') + (d.daily_return * 100).toFixed(2) + '%' : '—'}</td>
      <td>${d.is_prediction ? '—' : '$' + fmt(d.ma_7)}</td>
      <td>${volFmt(d.volatility_score)}</td>
      <td>${d.sentiment_multiplier != null ? fmt(d.sentiment_multiplier, 4) : '—'}</td>
    </tr>
  `).join("");
}

// ─── Compare Stocks ──────────────────────────────────────────
async function compareStocks() {
  const s1 = document.getElementById("compare-select1").value;
  const s2 = document.getElementById("compare-select2").value;

  if (!s1 || !s2) {
    showToast("Please select two stocks to compare.", "⚠️");
    return;
  }
  if (s1 === s2) {
    showToast("Select two different stocks.", "⚠️");
    return;
  }

  showLoading();

  try {
    const data = await apiFetch(`/compare?symbol1=${s1}&symbol2=${s2}`);

    document.getElementById("empty-state").style.display = "none";
    document.getElementById("stock-view").style.display = "none";
    document.getElementById("compare-view").style.display = "block";

    renderCompareChart(data);
    renderReturnsChart(data);

    hideLoading();
    showToast(`Comparing ${s1} vs ${s2}`, "⚖️");
  } catch (e) {
    hideLoading();
    showToast("Error: " + e.message, "❌");
  }
}

function renderCompareChart(data) {
  document.getElementById("compare-chart-title").textContent =
    `Price Comparison — ${data.symbol1.symbol} vs ${data.symbol2.symbol}`;

  if (compareChart) compareChart.destroy();

  const ctx = document.getElementById("compare-chart").getContext("2d");

  compareChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: data.dates,
      datasets: [
        {
          label: data.symbol1.symbol,
          data: data.symbol1.close,
          borderColor: "#06b6d4",
          backgroundColor: "transparent",
          tension: 0.3,
          pointRadius: 0,
          borderWidth: 2,
        },
        {
          label: data.symbol2.symbol,
          data: data.symbol2.close,
          borderColor: "#f59e0b",
          backgroundColor: "transparent",
          tension: 0.3,
          pointRadius: 0,
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          position: "bottom",
          labels: { usePointStyle: true, padding: 20, font: { size: 11, weight: "600" } },
        },
        tooltip: {
          backgroundColor: "rgba(17,24,39,0.95)",
          padding: 12,
          cornerRadius: 8,
          callbacks: {
            label: (ctx) => ` ${ctx.dataset.label}: $${ctx.raw.toFixed(2)}`,
          },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 12, font: { size: 10 } } },
        y: {
          grid: { color: "rgba(148,163,184,0.06)" },
          ticks: { font: { size: 10 }, callback: (v) => "$" + v.toLocaleString() },
        },
      },
    },
  });
}

function renderReturnsChart(data) {
  if (returnsChart) returnsChart.destroy();

  const ctx = document.getElementById("returns-chart").getContext("2d");

  returnsChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: data.dates,
      datasets: [
        {
          label: `${data.symbol1.symbol} Return`,
          data: data.symbol1.daily_return.map(v => v * 100),
          borderColor: "#06b6d4",
          backgroundColor: "rgba(6,182,212,0.08)",
          fill: true,
          tension: 0.3,
          pointRadius: 0,
          borderWidth: 1.5,
        },
        {
          label: `${data.symbol2.symbol} Return`,
          data: data.symbol2.daily_return.map(v => v * 100),
          borderColor: "#f59e0b",
          backgroundColor: "rgba(245,158,11,0.08)",
          fill: true,
          tension: 0.3,
          pointRadius: 0,
          borderWidth: 1.5,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          position: "bottom",
          labels: { usePointStyle: true, padding: 20, font: { size: 11, weight: "600" } },
        },
        tooltip: {
          backgroundColor: "rgba(17,24,39,0.95)",
          padding: 12,
          cornerRadius: 8,
          callbacks: {
            label: (ctx) => ` ${ctx.dataset.label}: ${ctx.raw.toFixed(3)}%`,
          },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 12, font: { size: 10 } } },
        y: {
          grid: { color: "rgba(148,163,184,0.06)" },
          ticks: { font: { size: 10 }, callback: (v) => v.toFixed(1) + "%" },
        },
      },
    },
  });
}

function closeCompare() {
  document.getElementById("compare-view").style.display = "none";
  if (activeSymbol) {
    selectStock(activeSymbol);
  } else {
    document.getElementById("empty-state").style.display = "flex";
  }
}

// ─── Refresh Data ────────────────────────────────────────────
async function refreshData() {
  showLoading();
  try {
    await fetch(`${API}/refresh`, { method: "POST" });
    showToast("Data refreshed from Yahoo Finance!", "🔄");
    if (activeSymbol) await selectStock(activeSymbol);
    else hideLoading();
  } catch (e) {
    hideLoading();
    showToast("Refresh failed: " + e.message, "❌");
  }
}
