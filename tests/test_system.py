# The whole system, in the order it runs in real life, on made-up data.
import json

import numpy as np
import pandas as pd
import pytest

from conftest import NOW, made_up_weather
from store import read_table

HOUR = pd.Timedelta(hours=1)


def good_llm(prompt):
    if "ALERTS:" in prompt:
        facts = json.loads(prompt.split("ALERTS:\n")[1])
        words = "A hazard is expected in the city, please take care today."
        return json.dumps({"alerts": [{"id": f["id"], "general_public": words, "sensitive_groups": words,
                                       "outdoor_workers": words} for f in facts]})
    return "Calm day ahead\n\n" + "The weather in Karachi stays pleasant for everyone today. " * 8


def lying_llm(prompt):
    return good_llm(prompt).replace("Karachi", "Karachi at 777 degrees").replace("hazard", "hazard of 777")


def broken_llm(prompt):
    raise TimeoutError("no answer")


def test_hourly_pipeline(backfilled):
    import run_feature_pipeline as pipeline
    from features import add_features
    from fuse import fuse_sources
    from impute import impute
    from backfill import build_raw_history

    before = read_table("weather_features")
    hole = NOW - 30 * HOUR
    backfilled.holes = {"us_aqi": [hole]}
    pipeline.run()
    backfilled.holes = {}
    after = read_table("weather_features").sort_values("time").reset_index(drop=True)

    # every hour up to now is there once, and the old rows did not change
    assert after["time"].max() == NOW
    assert (after["time"].diff().dropna() == HOUR).all()
    pd.testing.assert_frame_equal(after.iloc[:len(before)], before.sort_values("time").reset_index(drop=True))

    # the new rows are the same as if we had computed everything in one go
    raw = build_raw_history(f"{NOW - pd.Timedelta(days=12):%Y-%m-%d}", f"{NOW:%Y-%m-%d}")
    truth = add_features(impute(fuse_sources(raw))).set_index("time")
    mine = after.set_index("time")
    check = mine.index[(mine.index > before["time"].max()) & (mine.index < hole)]
    for column in ("temperature", "us_aqi_avg_24h", "humidity_change_3h", "pm2_5_avg_3h"):
        np.testing.assert_allclose(mine.loc[check, column], truth.loc[check, column])
    assert mine.loc[hole, "n_imputed"] == 1

    # targets: known for every hour up to 24 hours ago
    targets = read_table("weather_targets")
    assert targets["time"].max() == NOW - 24 * HOUR
    row = targets.set_index("time").loc[NOW - 40 * HOUR]
    assert row["target_temperature"] == pytest.approx(made_up_weather([NOW - 16 * HOUR])["temperature_2m"].iloc[0])

    # a second run in the same hour adds nothing, also when OpenWeather is down
    backfilled.openweather_down = True
    pipeline.run()
    backfilled.openweather_down = False
    assert len(read_table("weather_features")) == len(after)


def test_openweather_can_fail(web):
    from fuse import get_raw_table
    web.openweather_down = True
    raw = get_raw_table()
    web.openweather_down = False
    assert raw["ow_temperature"].isna().all() and raw["temperature_2m"].notna().all()


def test_openmeteo_is_asked_again(web, monkeypatch):
    import fetch_data
    waits = []
    monkeypatch.setattr(fetch_data.time, "sleep", waits.append)
    web.busy = 2
    assert len(fetch_data.fetch_openmeteo_weather()) == 48 and waits == [20, 60]
    web.busy = 3
    with pytest.raises(Exception):
        fetch_data.fetch_openmeteo_weather()
    web.busy = 0


def test_aqicn(web, monkeypatch):
    import aqicn
    assert aqicn.fetch_aqicn(NOW).empty   # no token
    monkeypatch.setattr(aqicn.config, "AQICN_TOKEN", "x")
    web.aqicn = {"A471613": (160, 1), "A401143": ("-", 0)}   # one works, one has no value, one is not reachable
    rows = aqicn.fetch_aqicn(NOW)
    assert list(rows["station_id"]) == ["A471613"] and rows["aqi"].iloc[0] == 160 and rows["time"].iloc[0] == NOW - HOUR
    web.aqicn = {"A471613": (160, 30)}   # too old
    assert aqicn.fetch_aqicn(NOW).empty


def test_score_of_a_direction():
    from evaluate import score
    truth = np.array([359.0, 1.0, 90.0, 180.0])
    assert score(truth, truth, True)["R2"] == pytest.approx(1)
    near = score(truth, (truth + 2) % 360, True)   # 359 and 1 are neighbours
    assert near["RMSE"] == pytest.approx(2) and near["R2"] > 0.99


def test_training(backfilled):
    import train
    from registry import get_registry, load_current
    train.run()

    scores = read_table("model_scores")
    assert set(scores["model"]) == {"naive", "ridge", "random_forest", "lstm", "sarimax"}
    assert scores.groupby("metric")["is_winner"].sum().eq(1).all() and scores["metric"].nunique() == 8

    # a loaded model gives the same RMSE as during training
    from data import load_data, time_split
    df = load_data()
    tr, val = time_split(df)
    for metric in scores["metric"].unique():
        bundle, version = load_current(get_registry(), metric)
        assert version == 1
        again, _ = train.current_model_rmse(get_registry(), metric, df, tr, val)
        assert again == pytest.approx(bundle["rmse"], rel=1e-5)

    assert read_table("model_explanations")["metric"].nunique() == 8


def test_every_model_type_can_forecast(backfilled):
    """In real life any model can win, so each one must work again after saving."""
    from candidates import all_candidates
    from data import load_data, load_features, time_split
    from predict import predict
    df = load_data()
    train_rows, val = time_split(df)
    results = all_candidates(df, train_rows, val)
    history = load_features()
    for metric in ("us_aqi", "wind_direction"):
        for name, entry in results[metric].items():
            again = predict(entry, metric, df, val["time"], train_end=train_rows["time"].max())
            np.testing.assert_allclose(again, entry["pred"], rtol=1e-4, err_msg=f"{metric} {name}")
            assert len(predict(entry, metric, history, history["time"].iloc[-1:])) == 1


def run_graph():
    from graph import build
    return build().invoke({})


def test_agents(backfilled, monkeypatch):
    import alert_agent
    import report_agent
    monkeypatch.setattr(report_agent, "DAILY_HOUR", 0)

    # 1) first run, everything works
    backfilled.llm = good_llm
    state = run_graph()
    assert not state["failures"]
    ledger = read_table("forecast_ledger")
    assert len(ledger) == 8 * 24
    assert ledger["target_time"].min() == NOW + HOUR and ledger["target_time"].max() == NOW + 24 * HOUR
    assert set(ledger["model_name"]) <= {"naive", "ridge", "random_forest", "lstm", "sarimax"}
    assert read_table("weather_reports")["source"].tolist() == ["llm"]
    calls = len(read_table("agent_call_log"))

    # 2) the next run in the same hour does no work twice
    state = run_graph()
    assert len(read_table("forecast_ledger")) == 8 * 24
    assert len(state["new_alerts"]) == 0 and len(read_table("agent_call_log")) == calls

    # 3) an LLM that invents numbers or is down: both models are tried, then the fixed text is used
    for llm in (lying_llm, broken_llm):
        backfilled.llm = llm
        monkeypatch.setattr(alert_agent, "is_new", lambda h, a: True)
        monkeypatch.setattr(alert_agent, "find_hazards", lambda f: [{
            "metric": "uv_index", "side": "high", "level": "warning", "starts_at": NOW + HOUR,
            "ends_at": NOW + 3 * HOUR, "peak_value": 9.0, "threshold": 8.0}])
        state = run_graph()
        assert [c["status"] for c in state["calls"]] == ["failed"] * 4
        assert state["new_alerts"]["source"].tolist() == ["template"]
        assert "777" not in state["report"] and "UV index up to 9" in state["report"]
    assert (read_table("agent_failure_log")["kind"] == "llm").sum() == 8


def test_agent_crash_is_logged(backfilled, monkeypatch):
    import alert_agent
    monkeypatch.setattr(alert_agent, "find_hazards", lambda f: 1 / 0)
    backfilled.llm = good_llm
    state = run_graph()
    assert [f["kind"] for f in state["failures"]] == ["agent"]
    assert any(d["agent"] == "drift" for d in state["decisions"])   # the others still ran


def test_forecast_fallback(backfilled, monkeypatch):
    import forecast_agent
    from data import load_features
    monkeypatch.setattr(forecast_agent, "load_current", lambda mr, m: (None, None))
    monkeypatch.setattr(forecast_agent, "save_table", lambda *a: None)
    result = forecast_agent.run({"history": load_features(), "ledger": pd.DataFrame()})
    assert set(result["ledger"]["model_name"]) == {"naive_fallback"} and len(result["failures"]) == 8

    # when the models work again, the fallback forecasts are replaced
    monkeypatch.undo()
    monkeypatch.setattr(forecast_agent, "save_table", lambda *a: None)
    fixed = forecast_agent.run({"history": load_features(), "ledger": result["ledger"]})["ledger"]
    assert len(fixed) == 8 * 24 and "naive_fallback" not in set(fixed["model_name"])


def test_rules():
    from rules import find_hazards
    times = pd.date_range(NOW, periods=4, freq="h")
    table = pd.concat([
        pd.DataFrame({"metric": "us_aqi", "target_time": times, "forecast": [90, 120, 160, 99]}),
        pd.DataFrame({"metric": "temperature", "target_time": times, "forecast": [20, 7, 4, 9]}),
        pd.DataFrame({"metric": "humidity", "target_time": times, "forecast": [50.0] * 4})])
    aqi, cold = find_hazards(table)
    assert (aqi["level"], aqi["peak_value"], aqi["starts_at"], aqi["ends_at"]) == ("warning", 160, times[1], times[2])
    assert (cold["side"], cold["level"], cold["peak_value"]) == ("low", "warning", 4)


def test_drift(backfilled, monkeypatch):
    import drift_agent
    from data import load_features
    history = load_features()
    times = history["time"].iloc[-100:]
    truth = history.set_index("time")["temperature"]
    ledger = pd.DataFrame({"metric": "temperature", "target_time": times, "validation_rmse": 1.0,
                           "forecast": truth.loc[times].to_numpy() + 1.0})
    state = {"history": history, "ledger": ledger, "drift_log": pd.DataFrame()}
    saved = []
    monkeypatch.setattr(drift_agent, "save_table", lambda name, t: saved.append(t))

    drift_agent.run(state)                      # normal: errors are as usual
    normal = saved[-1].set_index("event_id")
    row = normal[normal["drift_type"] == "model"].iloc[0]
    assert row["score"] == pytest.approx(1.0) and row["drift_detected"] == 0

    monkeypatch.setenv("GITHUB_TOKEN", "x")
    monkeypatch.setenv("GITHUB_REPOSITORY", "me/repo")
    broken = history.copy()                     # sensor breaks: live humidity is suddenly tiny
    broken.loc[broken.index[-168:], "humidity"] = 3.0
    state.update(history=broken, ledger=ledger.assign(forecast=ledger["forecast"] + 4), drift_log=saved[-1])
    drift_agent.run(state)
    found = saved[-1][saved[-1]["drift_detected"] == 1]
    assert {("humidity", "data"), ("temperature", "model")} <= set(zip(found["metric"], found["drift_type"]))
    assert (found["action"] == "team alerted, training requested").all()
    urls = [u for _, u, _ in backfilled.github_calls]
    assert "me/repo/actions/workflows/train.yml/dispatches" in urls and "me/repo/issues" in urls

    monkeypatch.setattr(drift_agent, "_github", lambda method, path, **k: urls.append(path) or
                        type("Reply", (), {"json": lambda self: [{"title": "Drift detected", "number": 7}]})())
    drift_agent.alert_team(found.to_dict("records"))   # an issue is already open: comment on it
    assert urls[-1] == "issues/7/comments"

    count = len(saved)                          # same drift one hour later: no second alarm
    state["drift_log"] = pd.concat([saved[-2], saved[-1]]).drop_duplicates("event_id", keep="last")
    drift_agent.run(state)
    assert len(saved) == count + 1 and saved[-1].empty


def test_check_hopsworks(backfilled, capsys):
    import check_hopsworks
    check_hopsworks.run()
    text = capsys.readouterr().out
    assert "weather_features" in text and "0 double keys" in text


def test_performance():
    from performance import alert_quality
    times = pd.date_range("2026-01-01", periods=48, freq="h")
    history = pd.DataFrame({"time": times, "humidity": 50.0, "us_aqi": 60.0})
    history.loc[10:12, "humidity"] = 12.0    # day 1: dry air, and we warned
    history.loc[34:36, "us_aqi"] = 160.0     # day 2: bad air, and we did not warn
    alerts = pd.DataFrame([
        {"metric": "humidity", "side": "low", "starts_at": times[9], "ends_at": times[11]},
        {"metric": "humidity", "side": "low", "starts_at": times[30], "ends_at": times[33]}])   # a false alarm
    right, wrong, missed = alert_quality(alerts, history, times[0])
    assert (len(right), len(wrong)) == (1, 1)
    assert missed == ["us_aqi high on 2026-01-02"]
