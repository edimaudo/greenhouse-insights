import pytest
from fastapi.testclient import TestClient

import app

client = TestClient(app.app)


def test_application_pages_render():
    for path in ["/", "/planet-heater", "/carbon-chronicles", "/greener-faster"]:
        response = client.get(path)
        assert response.status_code == 200
        assert "Greenhouse Insights" in response.text


def test_unknown_page_returns_custom_404():
    response = client.get("/page-that-does-not-exist")
    assert response.status_code == 404
    assert "This path has" in response.text
    assert "gone off course" in response.text


def test_unknown_api_route_returns_json_404():
    response = client.get("/api/no-such-endpoint")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not found."}


def test_country_export_schema_flows_through_metadata_and_analytics(tmp_path, monkeypatch):
    import pandas as pd

    path = tmp_path / "data.csv"
    pd.DataFrame(
        [
            {"Country": "Advanced Economies", "Year": 2010, "Gas Type": "Carbon dioxide", "Industry": "Agriculture, Forestry and Fishing", "Total": 195.425545, "Unit": "Million metric tons of CO2 equivalent", "ISO3": "AETMP"},
            {"Country": "Advanced Economies", "Year": 2011, "Gas Type": "Carbon dioxide", "Industry": "Agriculture, Forestry and Fishing", "Total": 192.968154, "Unit": "Million metric tons of CO2 equivalent", "ISO3": "AETMP"},
        ]
    ).to_csv(path, index=False)
    monkeypatch.setenv("DATA_FILE", str(path))

    metadata_response = client.get("/api/metadata")
    assert metadata_response.status_code == 200
    metadata = metadata_response.json()
    assert metadata["ready"] is True
    assert metadata["filters"]["regions"] == ["Advanced Economies"]
    assert metadata["dataset"]["measurement_unit"] == "Million metric tons of CO2 equivalent"

    analytics_response = client.post(
        "/api/analytics/planet-heater",
        json={
            "regions": ["Advanced Economies"],
            "industries": ["Agriculture, Forestry and Fishing"],
            "gas_types": ["Carbon dioxide"],
        },
    )
    assert analytics_response.status_code == 200
    result = analytics_response.json()
    assert result["summary"]["total_emissions"] == pytest.approx(388.393699)
    assert result["summary"]["unit"] == "Million metric tons of CO2 equivalent"
