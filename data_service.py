"""CSV loading and validation for Greenhouse Insights."""
from __future__ import annotations

import math
import os
from pathlib import Path
from threading import RLock

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
REQUIRED_COLUMNS = ("Year", "Region", "Gas Type", "Industry", "Total")
LOCATION_SOURCE_COLUMNS = ("Country", "Region")
_CACHE_LOCK = RLock()
_CACHED_PATH: str | None = None
_CACHED_MTIME: int | None = None
_CACHED_DATA: pd.DataFrame | None = None


class DataFileError(RuntimeError):
    """Raised when the configured dataset is missing or cannot be used."""


def get_data_path() -> Path:
    configured = os.getenv("DATA_FILE", "data.csv")
    path = Path(configured).expanduser()
    return path if path.is_absolute() else BASE_DIR / path


def load_data(*, force_reload: bool = False) -> pd.DataFrame:
    """Read the configured CSV, normalize Country to Region, and cache it.

    Original metadata columns (for example ISO codes, Source, Unit and Scale)
    are retained. The analytics layer uses Region as its canonical location
    field so both older Region-based files and the current Country-based IMF
    export are accepted.
    """
    global _CACHED_PATH, _CACHED_MTIME, _CACHED_DATA

    path = get_data_path()
    if not path.is_file():
        raise DataFileError(
            "The dataset file was not found. Place data.csv in the project root "
            "or set DATA_FILE to its location."
        )

    try:
        mtime = path.stat().st_mtime_ns
    except OSError as exc:
        raise DataFileError(
            "The dataset file could not be accessed. Check the file path and permissions."
        ) from exc

    with _CACHE_LOCK:
        if (
            not force_reload
            and _CACHED_DATA is not None
            and _CACHED_PATH == str(path)
            and _CACHED_MTIME == mtime
        ):
            return _CACHED_DATA.copy()

        try:
            frame = pd.read_csv(path, encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError, pd.errors.ParserError) as exc:
            raise DataFileError(
                "The dataset could not be read as a valid CSV. Check its encoding, delimiter and file contents."
            ) from exc

        frame.columns = [str(column).strip() for column in frame.columns]

        if "Region" not in frame.columns and "Country" in frame.columns:
            frame["Region"] = frame["Country"]

        missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
        if missing:
            expected_location = "Country or Region"
            missing_display = [expected_location if column == "Region" else column for column in missing]
            expected = "Year, Country (or Region), Gas Type, Industry and Total"
            raise DataFileError(
                f"The CSV is missing required column(s): {', '.join(missing_display)}. "
                f"Expected columns: {expected}."
            )
        if frame.empty:
            raise DataFileError("The CSV file contains headers but no data rows.")

        frame["Year"] = pd.to_numeric(frame["Year"], errors="coerce")
        frame["Total"] = pd.to_numeric(frame["Total"], errors="coerce")
        for column in ("Region", "Gas Type", "Industry"):
            frame[column] = frame[column].astype("string").str.strip()

        if "Unit" not in frame.columns:
            frame["Unit"] = ""
        frame["Unit"] = frame["Unit"].astype("string").fillna("").str.strip()

        frame = frame.dropna(subset=list(REQUIRED_COLUMNS))
        frame = frame[frame["Year"].map(math.isfinite) & frame["Total"].map(math.isfinite)]
        frame = frame[frame["Year"] % 1 == 0]
        frame = frame[
            (frame["Region"] != "")
            & (frame["Gas Type"] != "")
            & (frame["Industry"] != "")
        ]
        if frame.empty:
            raise DataFileError(
                "The CSV has no usable rows after validating Year, Country (or Region), "
                "Gas Type, Industry and Total."
            )

        units = sorted(value for value in frame["Unit"].dropna().unique().tolist() if value)
        if len(units) > 1:
            raise DataFileError(
                "The CSV contains multiple measurement units in the Unit column. "
                "Provide one consistent unit per dataset so emissions are not added across incompatible measures."
            )

        frame["Year"] = frame["Year"].astype(int)
        frame["Total"] = frame["Total"].astype(float)
        _CACHED_PATH = str(path)
        _CACHED_MTIME = mtime
        _CACHED_DATA = frame.reset_index(drop=True)
        return _CACHED_DATA.copy()


def get_dataset_status() -> dict:
    """Return a safe status object for the browser without exposing stack traces."""
    try:
        frame = load_data()
    except DataFileError as exc:
        return {"ready": False, "message": str(exc)}

    unit_values = [value for value in frame["Unit"].dropna().unique().tolist() if value]
    return {
        "ready": True,
        "rows": int(len(frame)),
        "year_min": int(frame["Year"].min()),
        "year_max": int(frame["Year"].max()),
        "regions": int(frame["Region"].nunique()),
        "industries": int(frame["Industry"].nunique()),
        "measurement_unit": unit_values[0] if unit_values else "Emissions units",
    }


def get_filter_metadata() -> dict:
    frame = load_data()
    regions = sorted(frame["Region"].dropna().unique().tolist())
    industries = sorted(frame["Industry"].dropna().unique().tolist())
    gas_types = sorted(frame["Gas Type"].dropna().unique().tolist())

    preferred_regions = ["Europe", "Latin America and the Caribbean", "Northern America"]
    preferred_industries = ["Agriculture, Forestry and Fishing", "Construction"]
    preferred_carbon_industries = preferred_industries + ["Transportation and Storage"]

    def preferred_or_first(preferred: list[str], available: list[str], limit: int = 3) -> list[str]:
        matches = [value for value in preferred if value in available]
        return matches or available[:limit]

    return {
        "regions": regions,
        "industries": industries,
        "gas_types": gas_types,
        "measurement_unit": get_dataset_status().get("measurement_unit", "Emissions units"),
        "defaults": {
            "regions": preferred_or_first(preferred_regions, regions),
            "industries": preferred_or_first(preferred_industries, industries),
            "carbon_industries": preferred_or_first(preferred_carbon_industries, industries),
            "gas_types": ["Carbon dioxide"] if "Carbon dioxide" in gas_types else gas_types[:1],
        },
    }
