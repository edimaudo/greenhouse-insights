(() => {
  "use strict";

  const page = document.body.dataset.page;
  const dashboardPages = new Set(["planet-heater", "carbon-chronicles", "greener-faster"]);
  const state = { regions: [], industries: [], gas_types: [], gas_type: "" };
  let metadata = null;
  let measurementUnit = "Emissions units";
  let activeRequest = 0;

  const byId = (id) => document.getElementById(id);

  function setDatasetIndicator(ready, label) {
    const indicator = byId("dataset-indicator");
    if (!indicator) return;
    indicator.classList.toggle("ready", Boolean(ready));
    indicator.innerHTML = `<span class="indicator-dot"></span><span>${escapeHtml(label)}</span>`;
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[character]);
  }

  function showDatasetNotice(message) {
    const notice = byId("dataset-notice");
    if (!notice) return;
    byId("dataset-notice-message").textContent = message || "Place data.csv in the project root to populate the dashboard.";
    notice.hidden = false;
  }

  function hideDatasetNotice() {
    const notice = byId("dataset-notice");
    if (notice) notice.hidden = true;
  }

  function updateOverviewStats(dataset) {
    const panel = byId("overview-stats");
    if (!panel || !dataset?.ready) return;
    byId("overview-years").textContent = dataset.year_min === dataset.year_max
      ? String(dataset.year_min) : `${dataset.year_min}–${dataset.year_max}`;
    byId("overview-regions").textContent = dataset.regions.toLocaleString();
    byId("overview-industries").textContent = dataset.industries.toLocaleString();
    byId("overview-rows").textContent = dataset.rows.toLocaleString();
    panel.hidden = false;
  }

  async function loadMetadata() {
    try {
      const response = await fetch("/api/metadata", { headers: { Accept: "application/json" } });
      const payload = await response.json();
      if (!response.ok || !payload.ready) {
        const message = payload.message || "The dataset could not be loaded.";
        setDatasetIndicator(false, "Dataset unavailable");
        showDatasetNotice(message);
        return null;
      }
      metadata = payload.filters;
      setDatasetIndicator(true, `${payload.dataset.rows.toLocaleString()} observations`);
      hideDatasetNotice();
      updateOverviewStats(payload.dataset);
      return metadata;
    } catch (error) {
      setDatasetIndicator(false, "Connection unavailable");
      showDatasetNotice("The application could not reach its data service. Check that the FastAPI server is running and try refreshing the page.");
      return null;
    }
  }

  function filterSummary(values, allValues) {
    if (!values.length) return "None selected";
    if (values.length === allValues.length) return "All selected";
    if (values.length === 1) return values[0];
    return `${values.length} selected`;
  }

  function makeMultiFilter(label, key, values, selectedValues) {
    const details = document.createElement("details");
    details.className = "filter-control";
    details.dataset.filterKey = key;

    const summary = document.createElement("summary");
    const labelNode = document.createElement("span");
    labelNode.textContent = label;
    const summaryValue = document.createElement("span");
    summaryValue.className = "filter-summary";
    summaryValue.textContent = filterSummary(selectedValues, values);
    summary.append(labelNode, summaryValue);
    details.append(summary);

    const menu = document.createElement("div");
    menu.className = "filter-menu";
    values.forEach((value) => {
      const option = document.createElement("label");
      option.className = "filter-option";
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = value;
      input.checked = selectedValues.includes(value);
      input.addEventListener("change", () => {
        state[key] = Array.from(menu.querySelectorAll("input:checked"), (item) => item.value);
        summaryValue.textContent = filterSummary(state[key], values);
        renderAnalytics();
      });
      const text = document.createElement("span");
      text.textContent = value;
      option.append(input, text);
      menu.append(option);
    });
    details.append(menu);
    details.addEventListener("toggle", () => {
      if (details.open) {
        document.querySelectorAll(".filter-control[open]").forEach((item) => {
          if (item !== details) item.open = false;
        });
      }
    });
    return details;
  }

  function makeSingleFilter(label, key, values, selectedValue) {
    const wrapper = document.createElement("div");
    wrapper.className = "filter-select-wrap";
    const labelNode = document.createElement("label");
    labelNode.textContent = label;
    labelNode.htmlFor = `filter-${key}`;
    const select = document.createElement("select");
    select.id = `filter-${key}`;
    values.forEach((value) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      option.selected = value === selectedValue;
      select.append(option);
    });
    select.addEventListener("change", () => {
      state[key] = select.value;
      renderAnalytics();
    });
    wrapper.append(labelNode, select);
    return wrapper;
  }

  function setupFilters() {
    const container = byId("filter-controls");
    if (!container || !metadata) return;
    container.replaceChildren();
    state.regions = [...metadata.defaults.regions];
    state.industries = [...(page === "carbon-chronicles" ? metadata.defaults.carbon_industries : metadata.defaults.industries)];
    state.gas_types = [...metadata.defaults.gas_types];
    state.gas_type = metadata.defaults.gas_types[0] || metadata.gas_types[0] || "";

    container.append(makeMultiFilter("Country / region", "regions", metadata.regions, state.regions));
    container.append(makeMultiFilter("Industries", "industries", metadata.industries, state.industries));
    if (page === "planet-heater") {
      container.append(makeMultiFilter("Gas types", "gas_types", metadata.gas_types, state.gas_types));
    } else if (page === "greener-faster") {
      container.append(makeSingleFilter("Gas type", "gas_type", metadata.gas_types, state.gas_type));
    }

    const reset = byId("reset-filters");
    if (reset) {
      reset.addEventListener("click", () => {
        setupFilters();
        renderAnalytics();
      });
    }
  }

  function formatNumber(value) {
    if (!Number.isFinite(Number(value))) return "—";
    const absolute = Math.abs(Number(value));
    if (absolute >= 1e12) return `${(value / 1e12).toFixed(2)}T`;
    if (absolute >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
    if (absolute >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
    if (absolute >= 1e3) return `${(value / 1e3).toFixed(2)}K`;
    return Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 });
  }

  function updateMetrics(summary) {
    if (!summary) return;
    measurementUnit = summary.unit || metadata?.measurement_unit || "Emissions units";
    byId("metric-total").textContent = formatNumber(summary.total_emissions);
    const totalMetricFoot = byId("metric-total").closest(".metric-card")?.querySelector(".metric-foot");
    if (totalMetricFoot) totalMetricFoot.textContent = `${measurementUnit} · selected view`;
    byId("metric-regions").textContent = Number(summary.regions || 0).toLocaleString();
    byId("metric-industries").textContent = Number(summary.industries || 0).toLocaleString();
    byId("metric-years").textContent = summary.year_range || "—";
  }

  const chartTag = (type) => ({
    bar: "COMPARISON", line: "TREND", area: "TREND", sankey: "FLOW", bubble: "COMPARISON", heatmap: "HEATMAP"
  }[type] || "ANALYSIS");

  function chartLayout(chart) {
    const isHeatmap = chart.type === "heatmap";
    const isSankey = chart.type === "sankey";
    const isBar = chart.type === "bar";
    const layout = {
      autosize: true,
      height: chart.height || 350,
      margin: { l: isBar ? 125 : 54, r: 23, t: 18, b: 48 },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: { family: "Inter, sans-serif", size: 10, color: "#718278" },
      hoverlabel: { bgcolor: "#173d32", bordercolor: "#173d32", font: { color: "#ffffff", size: 10 } },
      showlegend: chart.data.length > 1 && !isHeatmap && !isSankey,
      legend: { orientation: "h", y: -0.24, x: 0, font: { size: 9 }, itemwidth: 30 },
      xaxis: { gridcolor: "#edf1ec", zerolinecolor: "#d9e2da", linecolor: "#e5ebe4", tickfont: { size: 9 }, automargin: true },
      yaxis: { gridcolor: "#edf1ec", zerolinecolor: "#d9e2da", linecolor: "#e5ebe4", tickfont: { size: 9 }, automargin: true },
    };
    if (isBar) {
      layout.xaxis.title = { text: `Emissions (${measurementUnit})`, font: { size: 9 } };
      layout.yaxis.gridcolor = "rgba(0,0,0,0)";
      layout.margin.l = 145;
    }
    if (chart.type === "line" || chart.type === "area") {
      layout.xaxis.title = { text: "Year", font: { size: 9 } };
      layout.yaxis.title = { text: measurementUnit, font: { size: 9 } };
    }
    if (chart.type === "bubble") {
      layout.xaxis.title = { text: "Rate of change (%)", font: { size: 9 } };
      layout.yaxis.title = { text: `Latest emissions (${measurementUnit})`, font: { size: 9 } };
      layout.showlegend = false;
    }
    if (isHeatmap) {
      layout.margin = { l: 155, r: 65, t: 10, b: 65 };
      layout.xaxis = { ...layout.xaxis, side: "bottom", tickangle: -25 };
      layout.yaxis = { ...layout.yaxis, autorange: "reversed" };
    }
    if (isSankey) {
      layout.margin = { l: 10, r: 10, t: 10, b: 8 };
      layout.font.size = 10;
    }
    return layout;
  }

  function renderCharts(charts, message) {
    const container = byId("chart-grid");
    if (!container) return;
    container.replaceChildren();
    if (!charts || !charts.length) {
      const empty = document.createElement("div");
      empty.className = "chart-empty chart-card wide";
      empty.textContent = message || "No charts are available for these filters.";
      container.append(empty);
      return;
    }
    charts.forEach((chart) => {
      const card = document.createElement("article");
      card.className = `chart-card${chart.type === "sankey" || chart.type === "heatmap" ? " wide" : ""}`;
      const heading = document.createElement("div");
      heading.className = "chart-card-heading";
      const copy = document.createElement("div");
      const title = document.createElement("h2");
      title.textContent = chart.title;
      const note = document.createElement("p");
      note.textContent = chart.note || "";
      copy.append(title, note);
      const tag = document.createElement("span");
      tag.className = "chart-tag";
      tag.textContent = chartTag(chart.type);
      heading.append(copy, tag);
      const canvas = document.createElement("div");
      canvas.className = "chart-canvas";
      canvas.id = `plot-${chart.id}`;
      card.append(heading, canvas);
      container.append(card);
      if (window.Plotly) {
        const config = { responsive: true, displaylogo: false, displayModeBar: "hover", modeBarButtonsToRemove: ["lasso2d", "select2d"] };
        Plotly.newPlot(canvas, chart.data, chartLayout(chart), config);
      } else {
        canvas.classList.add("chart-empty");
        canvas.textContent = "Plotly.js could not be loaded. Check your internet connection and refresh.";
      }
    });
  }

  async function renderAnalytics() {
    if (!dashboardPages.has(page) || !metadata) return;
    const requestId = ++activeRequest;
    const container = byId("chart-grid");
    container.innerHTML = '<div class="chart-loading"><span class="loading-ring"></span><span>Updating the analysis…</span></div>';
    const payload = {
      regions: state.regions,
      industries: state.industries,
      gas_types: state.gas_types,
      gas_type: state.gas_type,
    };
    try {
      const response = await fetch(`/api/analytics/${page}`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (requestId !== activeRequest) return;
      if (!response.ok) throw new Error(result.detail || "The analysis could not be loaded.");
      updateMetrics(result.summary);
      renderCharts(result.charts, result.message);
    } catch (error) {
      if (requestId !== activeRequest) return;
      renderCharts([], error.message || "The analysis could not be loaded.");
    }
  }

  function setupMobileNavigation() {
    const button = byId("mobile-menu-button");
    const sidebar = byId("sidebar");
    if (!button || !sidebar) return;
    button.addEventListener("click", () => {
      const open = sidebar.classList.toggle("open");
      button.setAttribute("aria-expanded", String(open));
    });
    document.addEventListener("click", (event) => {
      if (!sidebar.classList.contains("open")) return;
      if (sidebar.contains(event.target) || button.contains(event.target)) return;
      sidebar.classList.remove("open");
      button.setAttribute("aria-expanded", "false");
    });
  }

  function setupPolicyAssistant() {
    const button = byId("generate-insights");
    const resultNode = byId("insight-result");
    if (!button || !resultNode) return;
    button.addEventListener("click", async () => {
      button.disabled = true;
      button.textContent = "Generating recommendations…";
      resultNode.hidden = false;
      resultNode.classList.remove("insight-error");
      resultNode.textContent = "Reviewing the selected emissions data…";
      const payload = {
        page,
        regions: state.regions,
        industries: state.industries,
        gas_types: state.gas_types,
        gas_type: state.gas_type,
      };
      try {
        const response = await fetch("/api/insights", {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Recommendations could not be generated.");
        resultNode.textContent = data.text;
      } catch (error) {
        resultNode.classList.add("insight-error");
        resultNode.textContent = error.message || "Recommendations could not be generated.";
      } finally {
        button.disabled = false;
        button.innerHTML = 'Generate recommendations <span aria-hidden="true">→</span>';
      }
    });
  }

  async function init() {
    setupMobileNavigation();
    const loaded = await loadMetadata();
    if (!loaded) return;
    if (dashboardPages.has(page)) {
      setupFilters();
      setupPolicyAssistant();
      await renderAnalytics();
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
