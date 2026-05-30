"""
Tests for CallManager session lifecycle.
"""

import pytest
from voice_gateway.call_manager import CallManager
from shared.models import CallStatus, MessageRole


@pytest.fixture
def manager():
    return CallManager()


@pytest.mark.asyncio
async def test_create_session(manager):
    session = await manager.create_session("CA_111", caller_number="+1111111111")
    assert session.call_sid == "CA_111"
    assert session.status == CallStatus.IN_PROGRESS


@pytest.mark.asyncio
async def test_create_duplicate_session_returns_existing(manager):
    s1 = await manager.create_session("CA_222")
    s2 = await manager.create_session("CA_222")
    assert s1 is s2


@pytest.mark.asyncio
async def test_get_session(manager):
    await manager.create_session("CA_333")
    session = await manager.get_session("CA_333")
    assert session is not None
    assert session.call_sid == "CA_333"


@pytest.mark.asyncio
async def test_get_missing_session(manager):
    result = await manager.get_session("CA_NOTEXIST")
    assert result is None


@pytest.mark.asyncio
async def test_update_status(manager):
    await manager.create_session("CA_444")
    await manager.update_status("CA_444", CallStatus.COMPLETED)
    session = await manager.get_session("CA_444")
    assert session.status == CallStatus.COMPLETED


@pytest.mark.asyncio
async def test_add_and_get_messages(manager):
    await manager.create_session("CA_555")
    await manager.add_message("CA_555", MessageRole.USER, "Hello")
    await manager.add_message("CA_555", MessageRole.ASSISTANT, "Hi!")
    history = await manager.get_history("CA_555")
    assert len(history) == 2


@pytest.mark.asyncio
async def test_active_count(manager):
    await manager.create_session("CA_666")
    await manager.create_session("CA_777")
    assert manager.active_count == 2
    await manager.end_session("CA_666")
    assert manager.active_count == 1
