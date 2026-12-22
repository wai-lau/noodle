"""Ask noodle's route: slow model calls never hold up the rest of the app.

The model call is blocking. On asyncio's shared thread pool, as many slow asks
as it has threads stalled every other `to_thread` in the process.
"""
import asyncio
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from noodle_helpers import make_poll  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))
anthropic = pytest.importorskip("anthropic")
from noodle import ask, config, llm, routes, store  # noqa: E402


class Req:
    """What the route reads of a request."""
    client = None

    def __init__(self, body: dict, ip: str = "203.0.113.1"):
        self.raw = json.dumps(body).encode()
        self.headers = {"content-length": str(len(self.raw)), "x-real-ip": ip}

    async def stream(self):
        yield self.raw


def test_slow_asks_leave_the_shared_threads_free(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    ask._hits.clear()
    release, running, most, lock = threading.Event(), [0], [0], threading.Lock()

    def slow(_system, _user):
        with lock:
            running[0] += 1
            most[0] = max(most[0], running[0])
        release.wait(10)
        with lock:
            running[0] -= 1
        return {"reading": "x", "rules": []}
    monkeypatch.setattr(llm, "call", slow)
    slug = make_poll(store, "t", "2026-10-01", "2026-10-10")
    body = {"text": "fridays", "dates": ["2026-10-02"]}

    async def go():
        loop = asyncio.get_running_loop()
        threads = 6   # what a 2-CPU box gives the shared pool
        loop.set_default_executor(ThreadPoolExecutor(threads))
        asks = [asyncio.create_task(routes.noodle_ask(slug, Req(body))) for _ in range(threads)]
        await asyncio.sleep(0.2)
        start = time.perf_counter()
        try:
            await asyncio.wait_for(asyncio.to_thread(int), 2)
            waited = time.perf_counter() - start
        finally:
            release.set()
        return waited, await asyncio.gather(*asks)
    waited, answers = asyncio.run(go())
    assert waited < 1
    assert [a["reading"] for a in answers] == ["x"] * 6, "a queued ask is answered, not dropped"
    assert most[0] == config.ASK_THREADS


def test_the_model_client_gives_up_before_the_proxy_does(monkeypatch):
    made = {}

    class Stop(Exception):
        pass

    def fake(**kw):
        made.update(kw)
        raise Stop
    monkeypatch.setattr(llm, "_client", None)
    monkeypatch.setattr(llm.anthropic, "Anthropic", fake)
    with pytest.raises(Stop):
        llm.call("s", "u")
    assert made == {"timeout": config.ASK_TIMEOUT_S, "max_retries": config.ASK_RETRIES}
    assert config.ASK_TIMEOUT_S * (1 + config.ASK_RETRIES) < 60
