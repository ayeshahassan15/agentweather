# AgentWeather: project report

> Results are from the live system up to 1 January 2027, 6 PM (Karachi time). It has been running since 29 December.

## 1. Goal

Forecast AQI, temperature, precipitation (amount and probability), humidity, UV index and wind (speed and
direction) for Karachi, 24 hours ahead, with a fully automatic system and an agent layer on top.

## 2. Data sources

| Source | Used for |
|---|---|
| Open-Meteo weather | Main values: temperature, humidity, rain, rain probability, wind, UV |
| Open-Meteo air quality | US AQI, PM2.5, PM10, NO₂, O₃, SO₂, CO |
| OpenWeather (free plan) | Second source, kept as separate `ow_` columns |

- **AQICN is an extra source, not the main one.** Its US Consulate station in Karachi stopped in March 2025, and a search by
  coordinates returned Ahmedabad. AQICN also lists newer sensors in Karachi (Saddar Town, University of Karachi, Keamari),
  but its free API has no history, so models cannot learn from them. So Open-Meteo is the main source of air quality.
  The hourly job stores the measured values of these sensors in their own table, `aqicn_observations`
  (`feature_pipeline/aqicn.py`), so that we can compare them with the estimates.
- **First comparison, 1 January 2027, 6 PM:** the sensors measured an AQI of 142 (University of Karachi) and 160 (Keamari).
  Open-Meteo estimated 82 for the same hour. Saddar Town gave no answer. This is one hour and two sensors, and the two
  sources may average over different times, but it shows that our AQI values, and so our AQI alerts, can be too low for
  some parts of the city.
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
- Wind comes from the west (34% of the hours) and south-west (29%) most of the time, and this is also the fastest wind
  (3.3 to 3.6 m/s on average). In December and January it turns, and north-east is the most common then
  (36% and 48%).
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

First live training run, 29 December 2026 (validation: the 30 days up to 28 December). RMSE of every model:

| Metric | Naive | Ridge | Random Forest | SARIMAX | LSTM | Winner (MAE, R²) |
|---|---|---|---|---|---|---|
| AQI | 25.97 | **18.36** | 20.73 | 23.45 | 19.70 | Ridge (13.95, 0.529) |
| Temperature (°C) | **1.560** | 1.594 | 1.565 | 1.767 | 2.235 | Naive (1.164, 0.870) |
| Rain (mm) | 0.022 | 0.019 | 0.044 | **0.017** | 0.023 | SARIMAX (0.008, -0.07) |
| Chance of rain (%) | 6.30 | **4.57** | 5.26 | 5.01 | 4.59 | Ridge (1.36, -0.04) |
| Humidity (%) | 15.40 | **14.61** | 15.65 | 15.43 | 15.71 | Ridge (11.58, 0.566) |
| UV index | **0.152** | 0.156 | 0.172 | 0.164 | 0.512 | Naive (0.036, 0.992) |
| Wind speed (m/s) | 0.932 | 0.843 | 0.770 | 0.810 | **0.768** | LSTM (0.594, 0.077) |
| Wind direction (°) | 63.3 | 60.4 | 58.0 | not used | **57.0** | LSTM (41.9, no R²) |

- The winners changed between November and December. This is why training runs every day.
- An R² near 0 for rain means the model is no better than always saying the average. December was almost dry, so
  there was nearly nothing to learn from or to test on.
- An angle has no normal R² (359° and 1° are neighbours). Since 1 January 2027 we calculate R² for wind direction on its
  sine and cosine together. The tables here are from before that, so they show "no R²".

Latest training run, 31 December 2026, 06:56. RMSE of every model:

| Metric | Naive | Ridge | Random Forest | SARIMAX | LSTM | Winner (MAE, R²) |
|---|---|---|---|---|---|---|
| AQI | 25.88 | **18.61** | 21.35 | 23.43 | 19.05 | Ridge (14.34, 0.562) |
| Temperature (°C) | 1.589 | 1.622 | **1.588** | 1.792 | 2.132 | Random Forest (1.169, 0.867) |
| Rain (mm) | 0.022 | 0.019 | 0.044 | **0.017** | 0.019 | SARIMAX (0.007, -0.05) |
| Chance of rain (%) | 6.30 | 4.59 | 5.46 | 5.04 | **4.57** | LSTM (1.52, -0.04) |
| Humidity (%) | 15.43 | **14.43** | 15.57 | 15.27 | 15.46 | Ridge (11.25, 0.581) |
| UV index | **0.171** | 0.172 | 0.187 | 0.175 | 0.508 | Naive (0.043, 0.990) |
| Wind speed (m/s) | 0.967 | 0.929 | 0.880 | **0.872** | 0.878 | SARIMAX (0.680, 0.081) |
| Wind direction (°) | 63.3 | 60.2 | **57.2** | not used | 61.7 | Random Forest (42.9, no R²) |

The winner of a run is not always the model in use. For wind speed and wind direction, the LSTM models from earlier runs
stayed in use, because they were still better on the same validation hours.

### What drives the forecasts (SHAP)

Training explains the winning model of each metric with SHAP. If the naive baseline or SARIMAX wins, it explains the best
model that uses features. Strongest features on 30 December 2026:

| Metric | Explained model | Strongest features |
|---|---|---|
| AQI | Ridge | PM2.5 now, humidity of the last 24 hours, AQI of the last 3 hours |
| Temperature | Random Forest | Temperature now. Everything else is much weaker |
| Humidity | Ridge | Temperature of the last 24 hours, humidity now, AQI now |
| UV index | Ridge | UV index now |
| Wind speed | LSTM | Month, wind speed now, carbon monoxide |
| Wind direction | Random Forest | Wind direction now, temperature of the last 24 hours |

SHAP shows what a model uses, not what causes the weather. In Ridge, features that move together share their importance.

**Limitations:** there is only one year of data, so each season appears once. The LSTM uses the validation period for
early stopping, so its score can be slightly too good.

## 6. Agents

One LangGraph graph with four agent nodes. Between runs, the state lives in the Forecast Ledger and the logs.

| Agent | What it does | If something fails |
|---|---|---|
| Forecast | Loads the best model per metric, writes 24 hours of forecasts to the ledger | Uses the naive forecast |
| Alert | Fixed rules find hazards; the LLM writes three messages (public, sensitive groups, outdoor workers) | Second LLM, then fixed text |
| Weather Report | Writes a news-style report daily and after a new alert | Second LLM, then a plain report |
| Drift | Checks data drift and model drift, alerts the team with a GitHub issue or comment, starts training | Logs the failure |

- **The LLM never decides if there is a hazard.** It only writes words.
- **Invented numbers are blocked.** If an LLM answer has a number that is not in our prompt, it counts as a failed call.
- **Alert limits:** US EPA groups for AQI, WHO groups for UV, Beaufort scale for wind. The temperature and humidity
  limits are our own choice for Karachi.
- **Data drift:** Kolmogorov-Smirnov distance between the last 7 days and the *same season* in the training data. With
  the whole year, every winter week would look like drift. The threshold is learned from normal past weeks.
- **Model drift:** recent forecast error divided by the validation error. Above 1.5 is drift.

### Agent performance

First live run, 29 December 2026: both LLM calls worked (typical time 0.5 s), one alert was written (very dry air,
14% humidity), and the Drift Agent found data drift in humidity (0.58, threshold 0.40) and temperature (just above
0.35). It opened a GitHub issue and started an extra training run by itself. That run kept all current models,
because no new model was better.

Live results from 30 December, 12 AM, to 1 January, 6 PM (67 finished forecasts per metric). Naive is the value from
24 hours before, on the same hours:

| Metric | Live RMSE | Naive RMSE | Validation RMSE |
|---|---|---|---|
| AQI | **14.31** | 16.32 | 18.43 |
| Temperature (°C) | **1.73** | 1.90 | 1.57 |
| Rain (mm) | 0.002 | **0.000** | 0.017 |
| Chance of rain (%) | 1.40 | **0.37** | 4.54 |
| Humidity (%) | 9.54 | **5.48** | 14.54 |
| UV index | 0.38 | 0.38 | 0.15 |
| Wind speed (m/s) | 1.65 | **1.57** | 0.79 |
| Wind direction (°) | 13.2 | **10.4** | 57.0 |

| Question | Result |
|---|---|
| Alerts written, and how many came true (hazard really happened) | 2 written. The dry air alert for 30 December came true (14% measured). The AQI alert for 1 January, 6 PM (forecast 102, limit 101) did not |
| Hazards that happened without an alert | 2: very dry air on 31 December and on 1 January. The humidity forecast was too high, so the rule was not reached |
| Drift events, and what training did about them | 11: data drift in humidity and temperature on all four daily checks, and in wind speed once, and model drift in wind speed twice (2.4, limit 1.5). The four daily checks each started a training run. New models replaced the old ones only when they were better |
| LLM calls: total, failed, typical time | 6 calls, 0 failed, 0.5 s |
| Reports and alerts that used the fixed text | None |

- **The models beat the naive forecast for AQI and temperature, but not for the others yet.** These days were dry and very
  alike, and then "the same as yesterday" is hard to beat. Over the 30 validation days the models were better for most metrics.
- **Less than three days are a short test.** The numbers show that the system works, but not yet how good it is over a season.
- **Humidity is the most important one to improve:** both missed hazards were dry air.
- **Wind speed** has about twice its validation error, and the Drift Agent found this by itself.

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
| Two of six writing jobs failed inside Hopsworks when many ran at once | Failed jobs are started again automatically, up to two times |
| The LLM gave a wrong time for the lowest humidity | Our facts now include the time of both the lowest and the highest value |
| OpenWeather history did not answer in time for the December gap | The pipeline continued with Open-Meteo, as planned |
| GitHub started only one hourly run in the first night (scheduled runs can be late or dropped) | The schedule now asks three times per hour, and extra runs stop at once. Missed hours are always filled by the next run |
| GitHub starts scheduled hourly runs late or skips them | Each run also fills the missed hours. A timer workflow starts the next run about every hour |
| The dashboard waited forever when the Hopsworks key was missing | It now reads one public data file and needs no key |
| One page showed an alert as active, another as finished | Both pages now use the present Karachi time |
| Three hourly runs failed on 31 December and 1 January: twice a Hopsworks writing job failed, once its Kafka service did not answer | Saving is now tried up to three times, and failed jobs are started again. The next runs filled the missing hours by themselves |
| Two hourly runs failed on 1 January: Open-Meteo answered too slowly, then refused requests for a while (error 429) | The next run filled the three missing hours by itself. Now each run also asks up to three times |

## 8. Links

- Repository: https://github.com/ayeshahassan15/agentweather
- Dashboard: https://agentweather1.streamlit.app
- Website: https://agentweather.vercel.app
