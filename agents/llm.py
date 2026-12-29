# Talk to the LLM (free Groq API) safely.
# Every call is logged. If a call fails or gives a bad answer we try a second model,
# and if that fails too we return None, so the agent uses its own fixed text instead.
import re
import time

import requests

import common
import config

URL = "https://api.groq.com/openai/v1/chat/completions"
MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def numbers_in(text):
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)}


def check_numbers(answer, prompt):
    """An LLM can invent numbers. Every number in the answer must also be in our prompt."""
    known = numbers_in(prompt)
    known |= {float(round(n)) for n in known}
    invented = numbers_in(answer) - known
    if invented:
        raise ValueError(f"the answer has numbers we did not give: {sorted(invented)}")


def _ask(model, prompt, as_json):
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_completion_tokens": 3000,
        "reasoning_effort": "low",
    }
    if as_json:
        body["response_format"] = {"type": "json_object"}
    reply = requests.post(URL, json=body, timeout=40,
                          headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"})
    if reply.status_code != 200:
        raise RuntimeError(f"Groq answered with status {reply.status_code}: {reply.text[:300]}")
    return reply.json()["choices"][0]["message"]["content"] or ""


def call_llm(agent, prompt, check, as_json=False):
    """check(text) returns the cleaned answer, or raises an error if the answer is bad.
    Returns (answer or None, call log rows, failure log rows)."""
    if not config.GROQ_API_KEY:
        return None, [], [common.failure(agent, "llm", "GROQ_API_KEY is not set")]

    calls, failures = [], []
    for model in MODELS:
        text, answer, error = "", None, ""
        start = time.time()
        try:
            text = _ask(model, prompt, as_json)
            answer = check(text)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
        calls.append({
            "call_id": common.new_id(), "time": common.now(), "agent": agent, "model": model,
            "prompt": prompt, "response": text,
            "latency_ms": float(round((time.time() - start) * 1000)),
            "status": "failed" if error else "success", "error": error[:1000],
        })
        if not error:
            return answer, calls, failures
        failures.append(common.failure(agent, "llm", f"{model}: {error}"))
    return None, calls, failures
