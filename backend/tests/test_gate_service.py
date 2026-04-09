import asyncio
import sys
from types import SimpleNamespace
from datetime import datetime, timezone

from app.services import gate_service
from app.services.gate_service import _apply_initial_status, _round_up_to_slot


def test_apply_initial_status_variants():
    now = datetime(2026, 4, 3, 10, 30, tzinfo=timezone.utc)

    checked_in = _apply_initial_status("checked_in", now)
    loaded = _apply_initial_status("loaded", now)
    checked_out = _apply_initial_status("checked_out", now)
    cancelled = _apply_initial_status("cancelled", now)
    issued = _apply_initial_status("issued", now)

    assert checked_in[0] == now and checked_in[1] is None
    assert loaded[0] == now and loaded[1] == now
    assert checked_out[0] == now and checked_out[1] == now and checked_out[2] == now
    assert cancelled[3] == now
    assert issued == (None, None, None, None)


def test_round_up_to_slot_alignment():
    dt = datetime(2026, 4, 3, 10, 7, 12, tzinfo=timezone.utc)
    rounded = _round_up_to_slot(dt)

    assert rounded.tzinfo == timezone.utc
    assert rounded >= dt.replace(second=0, microsecond=0)
    assert rounded.second == 0
    assert rounded.microsecond == 0


def test_gate_queue_summary_query_qualifies_gate_pass_columns(monkeypatch):
    class FakeResult:
        def __init__(self, row):
            self._row = row

        def fetchone(self):
            return self._row

    class FakeSession:
        def __init__(self):
            self.queries = []

        async def execute(self, query, params=None):
            self.queries.append((str(query), params))
            if len(self.queries) == 1:
                return FakeResult((0, 0, 0, 0, 0, 0, 0.0, 0, 0.0))
            return FakeResult(None)

    class FakeSessionContext:
        def __init__(self, session):
            self._session = session

        async def __aenter__(self):
            return self._session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    fake_session = FakeSession()

    def fake_async_session():
        return FakeSessionContext(fake_session)

    monkeypatch.setitem(sys.modules, "app.core.database", SimpleNamespace(async_session=fake_async_session))
    asyncio.run(gate_service.get_gate_queue_summary(gate_id="GATE-01"))

    summary_query, params = fake_session.queries[0]
    assert params == {"gate_id": "GATE-01"}
    assert "WHERE gp.status = 'issued'" in summary_query
    assert "WHERE gp.status = 'checked_in'" in summary_query
    assert "WHERE gp.status = 'loaded'" in summary_query
    assert "WHERE gp.status = 'checked_out'" in summary_query
    assert "WHERE gp.status = 'cancelled'" in summary_query
    assert "WHERE gp.status IN ('issued', 'checked_in', 'loaded')" in summary_query
    assert "WHERE gp.checked_out_at >= NOW() - INTERVAL '8 hours'" in summary_query
    assert "WHEN gp.slot_id IS NOT NULL" in summary_query
    assert "AND gp.gate_id = :gate_id" in summary_query


def test_gate_queue_summary_without_gate_id_avoids_nullable_bind(monkeypatch):
    class FakeResult:
        def __init__(self, row):
            self._row = row

        def fetchone(self):
            return self._row

    class FakeSession:
        def __init__(self):
            self.queries = []

        async def execute(self, query, params=None):
            self.queries.append((str(query), params))
            if len(self.queries) == 1:
                return FakeResult((0, 0, 0, 0, 0, 0, 0.0, 0, 0.0))
            return FakeResult(None)

    class FakeSessionContext:
        def __init__(self, session):
            self._session = session

        async def __aenter__(self):
            return self._session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    fake_session = FakeSession()

    def fake_async_session():
        return FakeSessionContext(fake_session)

    monkeypatch.setitem(sys.modules, "app.core.database", SimpleNamespace(async_session=fake_async_session))
    asyncio.run(gate_service.get_gate_queue_summary())

    summary_query, summary_params = fake_session.queries[0]
    next_slot_query, next_slot_params = fake_session.queries[1]
    assert summary_params == {}
    assert next_slot_params == {}
    assert ":gate_id IS NULL" not in next_slot_query
    assert "gate_id = :gate_id" not in next_slot_query
