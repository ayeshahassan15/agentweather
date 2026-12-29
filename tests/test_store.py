from types import SimpleNamespace

import store


class Job:
    """A writing job that gives the listed results one after the other."""
    def __init__(self, *results):
        self.results, self.starts = list(results), []

    def get_executions(self):
        return [SimpleNamespace(final_status=self.results[0], args="-op x")]

    def run(self, args, await_termination):
        self.starts.append(args)
        self.results.pop(0)


def test_failed_jobs_are_started_again(monkeypatch):
    monkeypatch.setattr(store.time, "sleep", lambda s: None)
    good, once, never = Job("SUCCEEDED"), Job("FAILED", "SUCCEEDED"), Job("FAILED", "FAILED", "FAILED")
    monkeypatch.setattr(store, "_jobs", {"good": good, "once": once, "never": never})
    assert store.wait_for_jobs() == ["never"]
    assert (good.starts, once.starts, never.starts) == ([], ["-op x"], ["-op x"] * 2)
