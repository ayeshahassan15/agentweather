# Alert Agent: fixed rules decide IF there is a hazard. The LLM only helps with the wording.
import json

import common
import pandas as pd

from llm import call_llm, check_numbers
from rules import ADVICE, LEVELS, find_hazards
from store import save_table

AGENT = "alert"
AUDIENCES = ["general_public", "sensitive_groups", "outdoor_workers"]


def is_new(hazard, alerts):
    """Skip a hazard if we already warned about it for the same day, at the same level or worse."""
    if alerts.empty:
        return True
    same = alerts[(alerts["metric"] == hazard["metric"]) & (alerts["side"] == hazard["side"])
                  & (alerts["starts_at"].dt.date == hazard["starts_at"].date())]
    return not any(LEVELS.index(old) >= LEVELS.index(hazard["level"]) for old in same["level"])


def describe(hazard):
    """The facts of one hazard in plain words, written by us and not by the LLM."""
    name, unit = common.METRICS[hazard["metric"]]
    title = ADVICE[hazard["metric"], hazard["side"]][0]
    word = "up to" if hazard["side"] == "high" else "down to"
    start, end = common.clock(hazard["starts_at"]), common.clock(hazard["ends_at"])
    when = f"around {start}" if hazard["starts_at"] == hazard["ends_at"] else f"from {start} to {end}"
    day = hazard["starts_at"].strftime("%A")
    peak = f"{hazard['peak_value']:.{1 if hazard['metric'] == 'precipitation' else 0}f}"
    return f"{title}: {name} {word} {peak}{unit} on {day}, {when}."


def write_with_llm(hazards):
    facts = [{"id": i, "level": h["level"], "facts": describe(h),
              "advice": dict(zip(AUDIENCES, ADVICE[h["metric"], h["side"]][1:]))}
             for i, h in enumerate(hazards)]
    prompt = (
        "You write short public weather alerts for Karachi, Pakistan.\n"
        "For each alert below, write one message for each audience: " + ", ".join(AUDIENCES) + ".\n"
        "Rules: simple English, at most 2 sentences and 280 characters per message. Start with the hazard "
        "and its time. Use only the facts and advice given. Do not add any other numbers.\n"
        'Answer only with JSON: {"alerts": [{"id": 0, "general_public": "...", '
        '"sensitive_groups": "...", "outdoor_workers": "..."}]}\n\n'
        "ALERTS:\n" + json.dumps(facts, ensure_ascii=False, indent=1)
    )

    def check(text):
        by_id = {a["id"]: a for a in json.loads(text)["alerts"]}
        messages = []
        for i in range(len(hazards)):
            message = {a: str(by_id[i][a]).strip() for a in AUDIENCES}
            for words in message.values():
                if not 20 <= len(words) <= 400:
                    raise ValueError("a message is empty, too short or too long")
                check_numbers(words, prompt)
            messages.append(message)
        return messages

    return call_llm(AGENT, prompt, check, as_json=True)


def run(state):
    alerts = state["alerts"]
    hazards = find_hazards(state["forecasts"])
    new = [h for h in hazards if is_new(h, alerts)]
    decisions = [common.decision(AGENT, f"{len(hazards)} hazards found, {len(new)} are new",
                                 ", ".join(f"{h['metric']} {h['level']}" for h in hazards))]
    if not new:
        return {"new_alerts": pd.DataFrame(), "active_hazards": hazards, "decisions": decisions}

    messages, calls, failures = write_with_llm(new)
    source = "llm"
    if messages is None:
        # Fallback: our own fixed sentences
        source = "template"
        messages = [{a: f"{describe(h)} {advice}"
                     for a, advice in zip(AUDIENCES, ADVICE[h["metric"], h["side"]][1:])} for h in new]
        decisions.append(common.decision(AGENT, "used the fixed alert text", "the LLM was not usable"))

    created = common.now()
    table = pd.DataFrame([{
        "alert_id": f"{h['metric']}-{h['side']}-{h['level']}-{h['starts_at']:%Y%m%d}",
        "created_at": created, **h, **m, "source": source,
    } for h, m in zip(new, messages)])
    save_table("alerts", table)
    return {"new_alerts": table, "active_hazards": hazards, "decisions": decisions,
            "calls": calls, "failures": failures}
