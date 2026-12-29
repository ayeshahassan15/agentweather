# AgentWeather: project report

> **Draft.** Parts marked **[TO FILL]** need results from the running system. Do not submit before they are filled.

## 1. Goal

Forecast AQI, temperature, precipitation (amount and probability), humidity, UV index and wind (speed and
direction) for Karachi, 24 hours ahead, with a fully automatic system and an agent layer on top.

## 2. Data sources

| Source | Used for |
|---|---|
| Open-Meteo weather | Main values: temperature, humidity, rain, rain probability, wind, UV |
| Open-Meteo air quality | US AQI, PM2.5, PM10, NO₂, O₃, SO₂, CO |
| OpenWeather (free plan) | Second source, kept as separate `ow_` columns |

- **AQICN was replaced.** The brief suggests it, but it had no working Karachi station: the last update was in
  March 2025, and a search by coordinates returned Ahmedabad.
- **Fusion rule: source priority.** Open-Meteo is the main value. We first averaged both sources, but OpenWeather
  has no free weather history, so past rows and live rows would have been built differently (train/serve skew).
- **Limitation:** Open-Meteo values are model estimates for the area, not readings from one station.
- **Backfill:** 8,760 hourly rows, 27 Nov 2025 to 26 Nov 2026, through the same feature code as live data.

## 3. Missing values

- Gaps up to 3 hours are filled: straight line for smooth values, last value for wind direction and rain.
- Longer gaps stay empty. Those hours are not stored, and are fetched again in later runs.
- `n_imputed` counts the filled values in each row.
- In the backfilled year, the main columns had no missing values. OpenWeather pollution missed 480 hours (5.5%).
  The `ow_` columns are stored but not used for training.
- If OpenWeather is down, the pipeline continues without it.

## 4. EDA findings

- Temperature, humidity, UV and wind speed repeat strongly every day.
- AQI is worst in December and January, and cleanest in August and September.
- Rain is 0 mm in almost all hours, which makes it the hardest metric.
- Correlation with the value 24 hours later: UV 0.98, temperature 0.97, humidity 0.84, wind speed 0.71, AQI 0.70,
  rain probability 0.19, rain 0.01. So the naive baseline is hard to beat for UV and temperature.

## 5. Models

| Family | Model | Notes |
|---|---|---|
| Baseline | Naive | The value from 24 hours before |
| Statistical | SARIMAX (1,0,1)(1,0,0,24) | Fitted on the last 2,000 hours; not used for wind direction |
| Classical ML | Ridge, Random Forest | All features |
| Deep learning | LSTM (PyTorch) | Reads the last 24 hours, one network for all metrics, early stopping |

- **Split by time:** the newest 720 hours are for validation, with a 24-hour gap before them so that no training
  target falls inside the validation period.
- **Wind direction** is a circle (359° is next to 1°), so models predict its sine and cosine, and errors use the
  shortest angle.
- **Choice:** the lowest validation RMSE wins for each metric. The naive baseline can win too.
- **Champion vs challenger:** the model in use is scored again on the *same* validation hours as the new models.
  It is replaced only if a new one is better.

Validation results at the end of November 2026 (R²):

| Metric | Best model | Result |
|---|---|---|
| AQI | LSTM | R² 0.526 (naive 0.20) |
| Temperature | Ridge | R² 0.910, RMSE 1.191 °C (naive 0.907, 1.211 °C) |
| Rain probability | SARIMAX | R² 0.230 |
| Wind speed | LSTM | R² 0.122 |
| UV index | Naive | best of all |
| Humidity, wind direction | Ridge | wind direction error about 30° |

**[TO FILL]** Final table with RMSE, MAE and R² of every model (dashboard, Models page).

**Limitations:** there is only one year of data, so each season appears once. The LSTM uses the validation period for
early stopping, so its score can be slightly too good.

## 6. Agents

One LangGraph graph with four agent nodes. Between runs, the state lives in the Forecast Ledger and the logs.

| Agent | What it does | If something fails |
|---|---|---|
| Forecast | Loads the best model per metric, writes 24 hours of forecasts to the ledger | Uses the naive forecast |
| Alert | Fixed rules find hazards; the LLM writes three messages (public, sensitive groups, outdoor workers) | Second LLM, then fixed text |
| Weather Report | Writes a news-style report daily and after a new alert | Second LLM, then a plain report |
| Drift | Checks data drift and model drift, opens a GitHub issue, starts training | Logs the failure |

- **The LLM never decides if there is a hazard.** It only writes words.
- **Invented numbers are blocked.** If an LLM answer has a number that is not in our prompt, it counts as a failed call.
- **Alert limits:** US EPA groups for AQI, WHO groups for UV, Beaufort scale for wind. The temperature and humidity
  limits are our own choice for Karachi.
- **Data drift:** Kolmogorov-Smirnov distance between the last 7 days and the *same season* in the training data. With
  the whole year, every winter week would look like drift. The threshold is learned from normal past weeks.
- **Model drift:** recent forecast error divided by the validation error. Above 1.5 is drift.

### Agent performance

**[TO FILL]** after at least one week of running:

| Question | Result |
|---|---|
| Alerts written, and how many came true (hazard really happened) | |
| Hazards that happened without an alert | |
| Drift events, and what training did about them | |
| LLM calls: total, failed, typical time | |
| Reports and alerts that used the fixed text | |

## 7. Issues and fixes

| Problem | Fix |
|---|---|
| AQICN has no working Karachi station | Open-Meteo air quality |
| OpenWeather error 401 | The key was not active yet |
| "delta library is not installed" | `pip install deltalake` (`hops-deltalake` does not build on Windows) |
| "RPC listener disconnected" when writing from Windows | `stream=True`: a job inside Hopsworks writes the data |
| Hopsworks refused the upload: whole numbers instead of decimals | Types are matched to the stored table before each upload |
| Past and live rows were built differently | Open-Meteo is the main source everywhere |
| Hourly job could overwrite good rows with incomplete 24h averages | Only new hours with a full 24-hour history are stored |
| LSTM overfitted after epoch 2 | Early stopping, best weights kept |
| SARIMAX limits taken from the training data hurt temperature (RMSE 1.405) | Only physical limits (RMSE 1.301) |
| Two older Groq models were shut down in August 2026 | `openai/gpt-oss-120b`, with `openai/gpt-oss-20b` as backup |
| **[TO FILL]** problems found while running live | |

## 8. Links

- Repository: https://github.com/ayeshahassan15/agentweather
- Dashboard: **[TO FILL]**
