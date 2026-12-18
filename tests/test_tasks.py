"""Offline tests for `fluxer.ext.tasks` loops."""

from __future__ import annotations

import asyncio
import logging

import pytest

from fluxer.ext import tasks


async def _finish(loop: tasks.Loop) -> None:
    task = loop.get_task()
    assert task is not None
    await asyncio.wait([task])


@pytest.mark.asyncio
async def test_instance_access_returns_the_same_bound_loop() -> None:
    class Worker:
        def __init__(self) -> None:
            self.calls = 0

        @tasks.loop(seconds=0)
        async def tick(self) -> None:
            self.calls += 1
            await asyncio.sleep(0)

    worker = Worker()
    assert worker.tick is worker.tick
    assert Worker.tick is not worker.tick

    worker.tick.start()
    await asyncio.sleep(0.01)
    assert worker.tick.is_running()
    worker.tick.cancel()
    await _finish(worker.tick)
    assert not worker.tick.is_running()
    assert worker.calls > 0


@pytest.mark.asyncio
async def test_restart_while_running_starts_a_fresh_run() -> None:
    runs: list[int] = []

    @tasks.loop(seconds=0)
    async def ticker() -> None:
        runs.append(ticker.current_loop)
        await asyncio.sleep(0)

    first = ticker.start()
    await asyncio.sleep(0.01)
    ticker.restart()
    await asyncio.sleep(0.01)
    second = ticker.get_task()

    assert first.cancelled()
    assert second is not first and ticker.is_running()
    ticker.cancel()
    await _finish(ticker)


@pytest.mark.asyncio
async def test_count_loop_runs_again_after_restart_and_resets_state() -> None:
    calls = 0

    @tasks.loop(seconds=0, count=3)
    async def three() -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ValueError("first run fails")

    @three.error
    async def on_error(exc: Exception) -> None:
        pass

    three.start()
    await _finish(three)
    assert calls == 3 and three.failed()

    three.restart()  # not running: starts straight away
    await _finish(three)
    assert calls == 6 and not three.failed()
    assert three.current_loop == 3


@pytest.mark.asyncio
async def test_unhandled_errors_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    @tasks.loop(seconds=0, count=1)
    async def broken() -> None:
        raise RuntimeError("boom")

    with caplog.at_level(logging.ERROR, logger="fluxer.ext.tasks"):
        broken.start()
        await _finish(broken)

    assert broken.failed()
    assert any("broken" in record.getMessage() for record in caplog.records)


def test_validation() -> None:
    async def work() -> None:
        pass

    def not_async() -> None:
        pass

    with pytest.raises(ValueError):
        tasks.loop(count=0)(work)
    with pytest.raises(ValueError):
        tasks.loop(seconds=-1)(work)

    ok = tasks.loop(seconds=1)(work)
    with pytest.raises(ValueError):
        ok.change_interval(minutes=-1)
    for register in (ok.before_loop, ok.after_loop, ok.error):
        with pytest.raises(TypeError):
            register(not_async)  # type: ignore[arg-type]
