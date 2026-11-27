import pandas as pd
import pytest

import data_service


def test_load_data_accepts_country_schema_and_preserves_metadata(tmp_path, monkeypatch):
    path = tmp_path / "data.csv"
    pd.DataFrame(
        [
            {
                "ObjectId2": 1, "Country": " Advanced Economies ", "ISO2": "NA", "ISO3": "AETMP",
                "Year": "2020", "Gas Type": "Carbon dioxide", "Industry": "Manufacturing",
                "Total": "195.425545", "Unit": "Million metric tons of CO2 equivalent", "Source": "IMF source",
            },
            {
                "ObjectId2": 2, "Country": "Canada", "ISO2": "CA", "ISO3": "CAN",
                "Year": "not a year", "Gas Type": "Methane", "Industry": "Mining",
                "Total": "5", "Unit": "Million metric tons of CO2 equivalent", "Source": "IMF source",
            },
        ]
    ).to_csv(path, index=False)
    monkeypatch.setenv("DATA_FILE", str(path))

    frame = data_service.load_data(force_reload=True)

    assert "Country" in frame.columns
    assert "Source" in frame.columns
    assert frame.iloc[0]["Region"] == "Advanced Economies"
    assert frame.iloc[0]["Year"] == 2020
    assert frame.iloc[0]["Total"] == 195.425545
    assert frame.iloc[0]["Unit"] == "Million metric tons of CO2 equivalent"
    assert len(frame) == 1


def test_load_data_still_accepts_legacy_region_schema(tmp_path, monkeypatch):
    path = tmp_path / "data.csv"
    pd.DataFrame(
        [{"Year": 2020, "Region": "Europe", "Gas Type": "Carbon dioxide", "Industry": "Manufacturing", "Total": 12.5}]
    ).to_csv(path, index=False)
    monkeypatch.setenv("DATA_FILE", str(path))

    frame = data_service.load_data(force_reload=True)

    assert frame.iloc[0]["Region"] == "Europe"
    assert frame.iloc[0]["Unit"] == ""


def test_load_data_reports_missing_required_columns(tmp_path, monkeypatch):
    path = tmp_path / "data.csv"
    pd.DataFrame([{"Year": 2020, "Country": "Europe"}]).to_csv(path, index=False)
    monkeypatch.setenv("DATA_FILE", str(path))
    with pytest.raises(data_service.DataFileError, match="missing required column"):
        data_service.load_data(force_reload=True)


def test_load_data_rejects_mixed_measurement_units(tmp_path, monkeypatch):
    path = tmp_path / "data.csv"
    rows = [
        {"Year": 2020, "Country": "Europe", "Gas Type": "Carbon dioxide", "Industry": "Manufacturing", "Total": 12, "Unit": "Million metric tons"},
        {"Year": 2021, "Country": "Europe", "Gas Type": "Methane", "Industry": "Manufacturing", "Total": 15, "Unit": "Kilograms"},
    ]
    pd.DataFrame(rows).to_csv(path, index=False)
    monkeypatch.setenv("DATA_FILE", str(path))
    with pytest.raises(data_service.DataFileError, match="multiple measurement units"):
        data_service.load_data(force_reload=True)


def test_load_data_reports_missing_file(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_FILE", str(tmp_path / "missing.csv"))
    with pytest.raises(data_service.DataFileError, match="not found"):
        data_service.load_data(force_reload=True)
