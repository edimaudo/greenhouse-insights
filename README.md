# Greenhouse Insights

Greenhouse Insights is a FastAPI conversion of the original Streamlit application. The browser interface uses HTML, CSS, vanilla JavaScript and Plotly.js. Python and pandas load and aggregate the dataset on the server.

## Requirements

- Python 3.10 or later
- `data.csv` in the project root (or configure `DATA_FILE`)
- A Gemini API key only when using the Policy Assistant

## Dataset setup

Place `data.csv` beside `app.py`. The application accepts the current IMF export schema, including these fields:

| Field | How it is used |
|---|---|
| `Year` | Reporting year; numeric integer values are required |
| `Country` | Geographic label, including countries and aggregate groups such as Advanced Economies; normalized internally to the dashboard location field |
| `Region` | Accepted as an alternative to `Country` for older files |
| `Gas Type` | Greenhouse gas category |
| `Industry` | Industry or activity label |
| `Total` | Numeric emissions value |
| `Unit` | Optional measurement unit displayed in metric cards, chart axes and hover labels |
| `Scale` | Preserved as source metadata |
| `ISO2`, `ISO3`, `Indicator`, `Source`, `CTS Code`, `CTS Name`, `CTS Full Descriptor`, `Seasonal Adjustment`, `ObjectId2` | Retained as source metadata; not required for the core dashboards |

The minimum required fields are `Year`, `Country` (or `Region`), `Gas Type`, `Industry` and `Total`. The application retains additional CSV columns rather than discarding them. It reads UTF-8 CSV files, including UTF-8 files with a byte-order mark. A single measurement unit is required when the `Unit` column is populated, to prevent totals from being added across incompatible measures. When `Unit` is absent or blank, the dashboard labels the values as `Emissions units`.

For your sample, the displayed unit will be **Million metric tons of CO2 equivalent**. Values in `Total` are used as supplied; the application does not multiply or convert them. The `Country` field is used for the dashboard's Country / region filter, so aggregate entries such as `Advanced Economies` are selectable alongside country-level entries.

The dataset is not bundled in this package because the full `data.csv` has not been supplied yet. The schema has been aligned to the sample provided. Until the full file is placed in the project root, the app shows a clear dataset setup message instead of fabricated charts.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## Policy Assistant configuration

The dashboards and visualizations work without an API key. To enable Gemini-powered recommendations:

1. Copy `.env.example` to `.env`.
2. Set `GEMINI_API_KEY` to your API key.
3. Optionally set `GEMINI_MODEL` to a model available to your Google AI account.
4. Restart the application.

The API key stays on the server and is never sent to the browser. The assistant receives the selected filters and a compact summary of matching data, not the complete CSV.

## Application sections

- **Overview:** introduction, source information and dataset summary.
- **Planet Heater:** emissions by country / region and industry, country-region-to-industry Sankey flow, and annual trends.
- **Carbon Chronicles:** stacked CO2 trends and bubble comparisons of latest emissions against percentage change.
- **Greener, Faster:** percentage-change comparisons and an industry-by-country / region heatmap.
- **Policy Assistant:** three recommendations generated from the current filters when Gemini is configured.

## Routes and API

| Route | Purpose |
|---|---|
| `/` | Overview |
| `/planet-heater` | Country / region and industry emissions analysis |
| `/carbon-chronicles` | CO2 analysis |
| `/greener-faster` | Emissions progress comparisons |
| `/api/metadata` | Dataset status and filter options |
| `POST /api/analytics/{page}` | Filtered chart data for Plotly.js |
| `POST /api/insights` | Gemini recommendations |
| `/health` | Application health and dataset readiness |
| `/api/docs` | FastAPI API documentation |

Unknown browser routes return a custom branded 404 page with HTTP status 404. Unknown API routes return JSON 404 responses.

## Tests

Install pytest and run:

```bash
pip install pytest httpx
pytest
```

## Deployment

Run the application with an ASGI server such as Uvicorn. Configure `DATA_FILE` to point to the deployed CSV location and add `GEMINI_API_KEY` as a server-side environment variable if the Policy Assistant is required. The app does not require a database or persistent application storage.
