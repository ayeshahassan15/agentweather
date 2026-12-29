# Run all four agents once. GitHub Actions does this every hour, after the feature pipeline.
import sys

from graph import build
from store import wait_for_jobs

if __name__ == "__main__":
    state = build().invoke({})
    print("\nForecasts for the next 24 hours:", len(state["forecasts"]))
    print("New alerts:", len(state["new_alerts"]))
    if state.get("report"):
        print("\n" + state["report"])

    wait_for_jobs()   # the web dashboard is built next and needs these tables

    # A crashed agent should turn the GitHub run red, so we notice it
    if any(f["kind"] == "agent" for f in state["failures"]):
        sys.exit("At least one agent crashed. See agent_failure_log.")
