# Every dashboard page must open without errors, before and after the agents have run.
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py")
PAGES = ["page_forecast", "page_agents", "page_monitoring", "page_models", "page_data"]


@pytest.mark.parametrize("only_features", [True, False])
@pytest.mark.parametrize("page", PAGES)
def test_page_opens(backfilled, tmp_path, page, only_features):
    source = Path(APP).read_text(encoding="utf8").split("st.navigation([")[0]
    source = source.replace("Path(__file__).resolve().parents[1]", f"Path({str(Path(APP).parents[1])!r})")
    if only_features:   # a brand-new project: every other table is missing
        source = source.replace("return store.read_table(name)\n", "return pd.DataFrame()\n")
    result = AppTest.from_string(source + f"\n{page}()\n", default_timeout=30).run()
    assert not result.exception
    assert result.title


def test_web_export(backfilled):
    import json
    import sys
    sys.path.append(str(Path(APP).parent))
    import export_web
    text = json.dumps(export_web.build(), allow_nan=False)   # NaN would break the website
    assert len(text) < 1_000_000
    assert len(json.loads(text)["past"]["temperature"]["y"]) == 25
