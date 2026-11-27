"""Build Plotly.js-compatible analytics payloads from greenhouse emissions data."""
from __future__ import annotations

import math
from typing import Any

import pandas as pd

NO_DATA_MESSAGE = "No data is available for the selected filters. Adjust the filters and try again."


def _filtered_data(
    frame: pd.DataFrame,
    regions: list[str],
    industries: list[str],
    gas_types: list[str] | None = None,
    *,
    fixed_gas: str | None = None,
) -> pd.DataFrame:
    filtered = frame[
        frame["Region"].isin(regions)
        & frame["Industry"].isin(industries)
    ]
    if fixed_gas:
        filtered = filtered[filtered["Gas Type"] == fixed_gas]
    elif gas_types is not None:
        filtered = filtered[filtered["Gas Type"].isin(gas_types)]
    return filtered.copy()


def _unit_label(frame: pd.DataFrame) -> str:
    """Return the dataset's declared measurement unit for chart labels."""
    if "Unit" in frame.columns:
        units = [str(value).strip() for value in frame["Unit"].dropna().unique().tolist() if str(value).strip()]
        if units:
            return units[0]
    return "Emissions units"


def _summary(frame: pd.DataFrame) -> dict[str, Any]:
    if frame.empty:
        return {"total_emissions": 0, "regions": 0, "industries": 0, "year_range": "—", "unit": _unit_label(frame)}
    first_year = int(frame["Year"].min())
    last_year = int(frame["Year"].max())
    return {
        "total_emissions": float(frame["Total"].sum()),
        "regions": int(frame["Region"].nunique()),
        "industries": int(frame["Industry"].nunique()),
        "year_range": str(first_year) if first_year == last_year else f"{first_year}–{last_year}",
        "unit": _unit_label(frame),
    }


def _chart(chart_id: str, title: str, chart_type: str, traces: list[dict], *, height: int = 360, note: str = "") -> dict:
    return {
        "id": chart_id,
        "title": title,
        "type": chart_type,
        "height": height,
        "note": note,
        "data": traces,
    }


def _grouped_traces(frame: pd.DataFrame, group_column: str, *, stack: bool = False) -> list[dict]:
    grouped = frame.groupby(["Year", group_column], as_index=False)["Total"].sum()
    unit = _unit_label(frame)
    traces = []
    for name, group in grouped.groupby(group_column, sort=True):
        traces.append({
            "type": "scatter",
            "mode": "lines" if stack else "lines+markers",
            "name": str(name),
            "x": group["Year"].astype(int).tolist(),
            "y": group["Total"].astype(float).tolist(),
            "stackgroup": "emissions" if stack else None,
            "line": {"width": 2},
            "hovertemplate": f"%{{x}}<br>%{{fullData.name}}: %{{y:,.3s}} {unit}<extra></extra>",
        })
    for trace in traces:
        if trace.get("stackgroup") is None:
            trace.pop("stackgroup", None)
    return traces


def _percent_change(frame: pd.DataFrame, group_column: str) -> tuple[pd.DataFrame, int | None, int | None]:
    if frame.empty:
        return pd.DataFrame(columns=[group_column, "pct_change", "latest_total"]), None, None
    years = sorted(frame["Year"].unique().tolist())
    if len(years) < 2:
        return pd.DataFrame(columns=[group_column, "pct_change", "latest_total"]), int(years[0]), int(years[-1])
    first_year, last_year = int(years[0]), int(years[-1])
    pivot = frame.pivot_table(index=group_column, columns="Year", values="Total", aggfunc="sum")
    if first_year not in pivot.columns or last_year not in pivot.columns:
        return pd.DataFrame(columns=[group_column, "pct_change", "latest_total"]), first_year, last_year
    result = pivot[[first_year, last_year]].dropna().reset_index()
    result = result[result[first_year] != 0].copy()
    if result.empty:
        return pd.DataFrame(columns=[group_column, "pct_change", "latest_total"]), first_year, last_year
    result["pct_change"] = (result[last_year] - result[first_year]) / result[first_year] * 100
    result["latest_total"] = result[last_year]
    result = result.replace([float("inf"), float("-inf")], pd.NA).dropna(subset=["pct_change", "latest_total"])
    return result[[group_column, "pct_change", "latest_total"]], first_year, last_year


def planet_heater(frame: pd.DataFrame, regions: list[str], industries: list[str], gas_types: list[str]) -> dict:
    filtered = _filtered_data(frame, regions, industries, gas_types)
    charts = []
    if not filtered.empty:
        unit = _unit_label(filtered)
        by_region = filtered.groupby("Region", as_index=False)["Total"].sum().sort_values("Total")
        by_industry = filtered.groupby("Industry", as_index=False)["Total"].sum().sort_values("Total")
        charts.append(_chart("region-total", "Emissions by country / region", "bar", [{
            "type": "bar", "orientation": "h", "x": by_region["Total"].astype(float).tolist(),
            "y": by_region["Region"].tolist(), "marker": {"color": "#2f8764"},
            "hovertemplate": f"%{{y}}<br>%{{x:,.3s}} {unit}<extra></extra>",
        }], note="Total emissions across the selected years and filters."))
        charts.append(_chart("industry-total", "Emissions by industry", "bar", [{
            "type": "bar", "orientation": "h", "x": by_industry["Total"].astype(float).tolist(),
            "y": by_industry["Industry"].tolist(), "marker": {"color": "#a4b95d"},
            "hovertemplate": f"%{{y}}<br>%{{x:,.3s}} {unit}<extra></extra>",
        }], note="Total emissions across the selected years and filters."))

        flow = filtered.groupby(["Region", "Industry"], as_index=False)["Total"].sum()
        nodes = list(dict.fromkeys(flow["Region"].tolist() + flow["Industry"].tolist()))
        node_index = {name: index for index, name in enumerate(nodes)}
        charts.append(_chart("region-industry-flow", "Emissions flow: country / region to industry", "sankey", [{
            "type": "sankey", "orientation": "h",
            "node": {"pad": 18, "thickness": 18, "line": {"color": "#d5ded6", "width": 0.7}, "label": nodes,
                     "color": ["#2f8764" if name in set(flow["Region"]) else "#a4b95d" for name in nodes]},
            "link": {"source": [node_index[x] for x in flow["Region"]],
                     "target": [node_index[x] for x in flow["Industry"]],
                     "value": flow["Total"].astype(float).tolist(),
                     "hovertemplate": f"%{{source.label}} → %{{target.label}}<br>%{{value:,.3s}} {unit}<extra></extra>"},
        }], height=430, note="Flow width represents the selected emissions total."))

        region_traces = _grouped_traces(filtered, "Region")
        industry_traces = _grouped_traces(filtered, "Industry")
        charts.append(_chart("region-trend", "Emissions trend by country / region", "line", region_traces,
                             note="Annual emissions over the selected period."))
        charts.append(_chart("industry-trend", "Emissions trend by industry", "line", industry_traces,
                             note="Annual emissions over the selected period."))

    return {
        "summary": _summary(filtered),
        "charts": charts,
        "message": "" if charts else NO_DATA_MESSAGE,
    }


def carbon_chronicles(frame: pd.DataFrame, regions: list[str], industries: list[str]) -> dict:
    filtered = _filtered_data(frame, regions, industries, fixed_gas="Carbon dioxide")
    charts = []
    period_label = ""
    if not filtered.empty:
        unit = _unit_label(filtered)
        by_industry = filtered.groupby(["Year", "Industry"], as_index=False)["Total"].sum()
        by_region = filtered.groupby(["Year", "Region"], as_index=False)["Total"].sum()
        charts.append(_chart("co2-industry-area", "CO₂ emissions by industry", "area",
                             _grouped_traces(filtered, "Industry", stack=True),
                             note="Stacked annual CO₂ emissions for the selected industries."))
        charts.append(_chart("co2-region-area", "CO₂ emissions by country / region", "area",
                             _grouped_traces(filtered, "Region", stack=True),
                             note="Stacked annual CO₂ emissions for the selected countries and regional aggregates."))

        industry_change, first_year, last_year = _percent_change(filtered, "Industry")
        region_change, _, _ = _percent_change(filtered, "Region")
        if first_year is not None and last_year is not None:
            period_label = f"{first_year}–{last_year}"
        if not industry_change.empty:
            values = industry_change["latest_total"].astype(float).tolist()
            max_value = max(values) if values else 0
            size_ref = 2 * max_value / (54 ** 2) if max_value > 0 else 1
            charts.append(_chart("industry-change-bubble", f"Industry emissions and rate of change ({period_label})", "bubble", [{
                "type": "scatter", "mode": "markers+text",
                "x": industry_change["pct_change"].astype(float).tolist(),
                "y": values, "text": industry_change["Industry"].tolist(), "textposition": "top center",
                "name": "Industry", "marker": {"size": values, "sizemode": "area", "sizeref": size_ref,
                                                     "sizemin": 8, "color": "#2f8764", "opacity": 0.78,
                                                     "line": {"width": 1, "color": "#ffffff"}},
                "hovertemplate": f"%{{text}}<br>Change: %{{x:.1f}}%<br>Latest emissions: %{{y:,.3s}} {unit}<extra></extra>",
            }], note="Bubble size represents the latest year's CO₂ emissions."))
        if not region_change.empty:
            values = region_change["latest_total"].astype(float).tolist()
            max_value = max(values) if values else 0
            size_ref = 2 * max_value / (54 ** 2) if max_value > 0 else 1
            charts.append(_chart("region-change-bubble", f"Country / region emissions and rate of change ({period_label})", "bubble", [{
                "type": "scatter", "mode": "markers+text",
                "x": region_change["pct_change"].astype(float).tolist(),
                "y": values, "text": region_change["Region"].tolist(), "textposition": "top center",
                "name": "Region", "marker": {"size": values, "sizemode": "area", "sizeref": size_ref,
                                                   "sizemin": 8, "color": "#b0bd65", "opacity": 0.82,
                                                   "line": {"width": 1, "color": "#ffffff"}},
                "hovertemplate": f"%{{text}}<br>Change: %{{x:.1f}}%<br>Latest emissions: %{{y:,.3s}} {unit}<extra></extra>",
            }], note="Bubble size represents the latest year's CO₂ emissions."))

    return {
        "summary": _summary(filtered),
        "charts": charts,
        "message": "" if charts else NO_DATA_MESSAGE,
    }


def greener_faster(frame: pd.DataFrame, regions: list[str], industries: list[str], gas_type: str) -> dict:
    filtered = _filtered_data(frame, regions, industries, [gas_type] if gas_type else [])
    charts = []
    period = None
    if not filtered.empty:
        region_change, first_year, last_year = _percent_change(filtered, "Region")
        industry_change, _, _ = _percent_change(filtered, "Industry")
        if first_year is not None and last_year is not None:
            period = f"{first_year}–{last_year}"
        if not region_change.empty:
            charts.append(_chart("region-rate-change", f"Country / region change in emissions ({period})", "bar", [{
                "type": "bar", "orientation": "h", "x": region_change["pct_change"].astype(float).tolist(),
                "y": region_change["Region"].tolist(), "marker": {"color": region_change["pct_change"].astype(float).tolist(),
                    "colorscale": [[0, "#2f8764"], [0.5, "#d4c77a"], [1, "#bf785e"]], "cmid": 0,
                    "colorbar": {"title": "% change"}},
                "hovertemplate": "%{y}<br>%{x:.1f}%<extra></extra>",
            }], note="Negative values indicate a reduction from the first to the latest year."))
        if not industry_change.empty:
            charts.append(_chart("industry-rate-change", f"Industry change in emissions ({period})", "bar", [{
                "type": "bar", "orientation": "h", "x": industry_change["pct_change"].astype(float).tolist(),
                "y": industry_change["Industry"].tolist(), "marker": {"color": industry_change["pct_change"].astype(float).tolist(),
                    "colorscale": [[0, "#2f8764"], [0.5, "#d4c77a"], [1, "#bf785e"]], "cmid": 0,
                    "colorbar": {"title": "% change"}},
                "hovertemplate": "%{y}<br>%{x:.1f}%<extra></extra>",
            }], note="Negative values indicate a reduction from the first to the latest year."))

        if first_year is not None and last_year is not None and first_year != last_year:
            aggregate = filtered.groupby(["Industry", "Region", "Year"], as_index=False)["Total"].sum()
            pivot = aggregate.pivot_table(index=["Industry", "Region"], columns="Year", values="Total", aggfunc="sum")
            if first_year in pivot.columns and last_year in pivot.columns:
                comparison = pivot[[first_year, last_year]].dropna().copy()
                comparison = comparison[comparison[first_year] != 0]
                comparison["pct_change"] = (comparison[last_year] - comparison[first_year]) / comparison[first_year] * 100
                matrix = comparison["pct_change"].unstack("Region")
                if not matrix.empty:
                    clean_z = matrix.astype(object).where(pd.notna(matrix), None).values.tolist()
                    charts.append(_chart("industry-region-heatmap", f"Change by industry and country / region ({period})", "heatmap", [{
                        "type": "heatmap", "x": matrix.columns.tolist(), "y": matrix.index.tolist(),
                        "z": clean_z, "colorscale": [[0, "#267451"], [0.5, "#f1e9c8"], [1, "#bc7258"]],
                        "zmid": 0, "colorbar": {"title": "% change"},
                        "hovertemplate": "Industry: %{y}<br>Country / region: %{x}<br>Change: %{z:.1f}%<extra></extra>",
                    }], height=max(390, 34 * len(matrix.index) + 140),
                        note="Compare percentage change for each industry-region pair. Negative values indicate reductions."))

    return {
        "summary": _summary(filtered),
        "charts": charts,
        "message": "" if charts else NO_DATA_MESSAGE,
    }


def insight_context(frame: pd.DataFrame, page: str, regions: list[str], industries: list[str], gas_types: list[str]) -> dict:
    if page == "carbon-chronicles":
        filtered = _filtered_data(frame, regions, industries, fixed_gas="Carbon dioxide")
        gas_label = "Carbon dioxide"
    else:
        filtered = _filtered_data(frame, regions, industries, gas_types)
        gas_label = ", ".join(gas_types)
    if filtered.empty:
        raise ValueError(NO_DATA_MESSAGE)

    summary = _summary(filtered)
    latest_year = int(filtered["Year"].max())
    latest = filtered[filtered["Year"] == latest_year]
    top_regions = latest.groupby("Region")["Total"].sum().nlargest(5).round(2).to_dict()
    top_industries = latest.groupby("Industry")["Total"].sum().nlargest(5).round(2).to_dict()
    return {
        "page": page,
        "gas_types": gas_label,
        "selected_countries_and_regions": regions,
        "selected_industries": industries,
        "summary": summary,
        "latest_year": latest_year,
        "top_countries_and_regions_latest_year": top_regions,
        "top_industries_latest_year": top_industries,
    }
