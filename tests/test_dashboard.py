# Every dashboard page must open without errors, before and after the agents have run.
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "dashboard" / "app.py"
PAGES = ["page_forecast", "page_agents", "page_monitoring", "page_models", "page_data", "page_how"]
sys.path.append(str(APP.parent))


@pytest.mark.parametrize("only_features", [True, False])
@pytest.mark.parametrize("page", PAGES)
def test_page_opens(backfilled, monkeypatch, page, only_features):
    import export_web
    if only_features:   # a brand-new project: every other table is missing
        import pandas as pd
        real = export_web.read_table
        monkeypatch.setattr(export_web, "read_table",
                            lambda name, required=False: real(name) if required else pd.DataFrame())
    data = json.loads(json.dumps(export_web.build()))
    monkeypatch.setattr(requests, "get", lambda *a, **k: SimpleNamespace(json=lambda: data, raise_for_status=lambda: None))
    source = APP.read_text(encoding="utf8").split("st.navigation([")[0].replace("__file__", repr(str(APP)))
    source = source.replace("@st.cache_data(ttl=10 * 60", "@st.cache_data(ttl=0.001")
    result = AppTest.from_string(source + f"\n{page}()\n", default_timeout=30).run()
    assert not result.exception and not result.error
    assert any("<h1>" in part.proto.body for part in result.get("html"))   # the banner


def test_web_export(backfilled):
    import export_web
    text = json.dumps(export_web.build(), allow_nan=False)   # NaN would break the website
    assert len(text) < 1_000_000
    assert len(json.loads(text)["past"]["temperature"]["y"]) == 25


def test_wind_eda():
    import export_web
    import pandas as pd
    wind = export_web.wind_eda(pd.DataFrame({"wind_direction": [350, 10, 45, 225], "wind_speed": [1.0, 3, 5, 7], "month": [1, 1, 1, 2]}))
    assert wind["share"]["y"] == [50, 25, 0, 0, 0, 25, 0, 0] and wind["speed"]["y"][0] == 2   # 350 and 10 are both north
    assert wind["month"]["x"] == [1, 2] and wind["month"]["z"][5] == [0, 100]
