import pandas as pd
import pytest

import analytics


@pytest.fixture
def emissions():
    return pd.DataFrame(
        [
            {"Year": 2018, "Region": "Europe", "Gas Type": "Carbon dioxide", "Industry": "Manufacturing", "Total": 100.0, "Unit": "Million metric tons of CO2 equivalent"},
            {"Year": 2022, "Region": "Europe", "Gas Type": "Carbon dioxide", "Industry": "Manufacturing", "Total": 80.0, "Unit": "Million metric tons of CO2 equivalent"},
            {"Year": 2018, "Region": "Europe", "Gas Type": "Carbon dioxide", "Industry": "Transport", "Total": 50.0, "Unit": "Million metric tons of CO2 equivalent"},
            {"Year": 2022, "Region": "Europe", "Gas Type": "Carbon dioxide", "Industry": "Transport", "Total": 60.0, "Unit": "Million metric tons of CO2 equivalent"},
            {"Year": 2018, "Region": "Asia", "Gas Type": "Methane", "Industry": "Manufacturing", "Total": 30.0, "Unit": "Million metric tons of CO2 equivalent"},
            {"Year": 2022, "Region": "Asia", "Gas Type": "Methane", "Industry": "Manufacturing", "Total": 15.0, "Unit": "Million metric tons of CO2 equivalent"},
        ]
    )


def test_planet_heater_builds_regional_industry_and_trend_charts(emissions):
    result = analytics.planet_heater(
        emissions,
        ["Europe"],
        ["Manufacturing", "Transport"],
        ["Carbon dioxide"],
    )
    chart_ids = {chart["id"] for chart in result["charts"]}
    assert {"region-total", "industry-total", "region-industry-flow", "region-trend", "industry-trend"} <= chart_ids
    assert result["summary"]["regions"] == 1
    assert result["summary"]["total_emissions"] == 290.0
    assert result["summary"]["unit"] == "Million metric tons of CO2 equivalent"
    assert "Million metric tons of CO2 equivalent" in result["charts"][0]["data"][0]["hovertemplate"]


def test_carbon_chronicles_uses_carbon_dioxide_only(emissions):
    result = analytics.carbon_chronicles(emissions, ["Europe", "Asia"], ["Manufacturing", "Transport"])
    chart_ids = {chart["id"] for chart in result["charts"]}
    assert "co2-industry-area" in chart_ids
    assert "industry-change-bubble" in chart_ids
    assert result["summary"]["regions"] == 1


def test_greener_faster_builds_percentage_comparisons_and_heatmap(emissions):
    result = analytics.greener_faster(
        emissions,
        ["Europe"],
        ["Manufacturing", "Transport"],
        "Carbon dioxide",
    )
    chart_ids = {chart["id"] for chart in result["charts"]}
    assert {"region-rate-change", "industry-rate-change", "industry-region-heatmap"} <= chart_ids


def test_zero_base_values_do_not_create_infinite_percentage_changes():
    frame = pd.DataFrame(
        [
            {"Year": 2018, "Region": "Europe", "Gas Type": "Carbon dioxide", "Industry": "Industry A", "Total": 0.0},
            {"Year": 2022, "Region": "Europe", "Gas Type": "Carbon dioxide", "Industry": "Industry A", "Total": 50.0},
        ]
    )
    change, first_year, last_year = analytics._percent_change(frame, "Region")
    assert first_year == 2018 and last_year == 2022
    assert change.empty


def test_empty_filter_returns_no_charts(emissions):
    result = analytics.planet_heater(emissions, [], [], [])
    assert result["charts"] == []
    assert result["message"]
