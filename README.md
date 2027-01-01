# AgentWeather ⛅

24-hour forecasts of air quality and weather for **Karachi**, made by an automatic machine learning
system with four AI agents. Built for the 10Pearls SHINE internship (Cohort 10, Data Sciences).

**Dashboard:** https://agentweather1.streamlit.app · **Website:** https://agentweather.vercel.app · **Report:** [REPORT.md](REPORT.md)

It forecasts six metrics: AQI, temperature, precipitation (mm and chance of rain), humidity,
UV index, and wind (speed and direction).

## How it works

```mermaid
flowchart LR
    A[Open-Meteo<br>OpenWeather] -->|every hour| B[Feature pipeline]
    B --> C[(Hopsworks<br>Feature Store)]
    C -->|every day| D[Training:<br>5 models compete]
    D --> E[(Hopsworks<br>Model Registry)]
    C --> F
    E --> F
    subgraph F [LangGraph, every hour]
        direction LR
        G[Forecast] --> H[Alert] --> I[Weather Report] --> J[Drift]
    end
    F -->|forecasts and logs| C
    J -->|drift found| D
    C -->|one data file every hour| K[Streamlit dashboard]
    C -->|the same file| L[Website on Vercel]
```

| Folder | What is inside |
|---|---|
| `feature_pipeline/` | Fetch, fuse, fill gaps, build features, backfill, targets, `store.py` (all table reads and writes) |
| `training_pipeline/` | Naive, Ridge, Random Forest, SARIMAX, LSTM, scoring, SHAP, Model Registry |
| `agents/` | Forecast, Alert, Weather Report and Drift agents in one LangGraph graph (`graph.py`) |
| `dashboard/` | Streamlit app, and `export_web.py`, which writes the data file for the website |
| `web/` | Light website version of the dashboard, hosted on Vercel. It reads one public data file and needs no keys. `room.js` draws the first page (the map of Karachi), `plan.js` is "Plan my day" (it searches the forecast for the hours that fit your limits), `touch.js` is the light under the mouse, `wind.js` is the moving wind, `motion.js` gives the other pages the movements of the first page (`follow.js` does this in Streamlit), and `look.css` gives the look of the other pages. Both dashboards use them. The map is made from OpenStreetMap data (Overture Maps, ODbL licence) |
| `notebooks/` | EDA |
| `tests/` | Tests of the whole system on made-up data, with no internet or keys needed |
| `.github/workflows/` | `hourly.yml` (features and agents), `timer.yml` (starts the hourly run on time), `train.yml` (daily, and when drift is found), `check.yml` (shows what is stored in Hopsworks and how well the agents work) |

## Run it yourself (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create a file named `.env` (never commit it):

```
HOPSWORKS_API_KEY=...
OPENWEATHER_API_KEY=...
GROQ_API_KEY=...
AQICN_TOKEN=...          # not needed: adds the measured AQI of the AQICN stations in Karachi
```

```powershell
python feature_pipeline\run_feature_pipeline.py   # new data and features
python training_pipeline\train.py                 # train, compare, register
python agents\run_agents.py                       # the four agents
streamlit run dashboard\app.py                    # dashboard
python -m pytest tests                            # tests (about 3 minutes)
```

On GitHub, the same keys are saved under **Settings → Secrets and variables → Actions**.
The dashboards need no keys: they read one public data file that the hourly job writes.

## Tables in the Feature Store

`raw_observations`, `aqicn_observations` (only with an AQICN token), `weather_features`, `weather_targets`, `forecast_ledger`, `alerts`, `weather_reports`,
`drift_log`, `agent_call_log`, `agent_failure_log`, `agent_decision_log`, `model_scores`, `model_explanations`

## Data

Weather and air quality: [Open-Meteo](https://open-meteo.com) and [OpenWeather](https://openweathermap.org). Measured AQI of single stations:
[World Air Quality Index Project](https://aqicn.org). Map: OpenStreetMap contributors, Overture Maps.
