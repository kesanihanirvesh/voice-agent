"""
Tests for MemoryManager and MemoryStore.
"""

import pytest
from agent_orchestrator.memory_manager import MemoryManager, MemoryStore
from shared.models import MessageRole


@pytest.fixture
def manager():
    return MemoryManager(window_size=5)


def test_create_store(manager):
    store = manager.get_or_create("CA_001")
    assert isinstance(store, MemoryStore)
    assert store.call_sid == "CA_001"


def test_get_returns_same_instance(manager):
    s1 = manager.get_or_create("CA_002")
    s2 = manager.get_or_create("CA_002")
    assert s1 is s2


def test_add_and_retrieve_messages(manager):
    store = manager.get_or_create("CA_003")
    store.add_message(MessageRole.USER, "Hello")
    store.add_message(MessageRole.ASSISTANT, "Hi there!")
    msgs = store.get_messages()
    assert len(msgs) == 2
    assert msgs[0].role == MessageRole.USER
    assert msgs[1].content == "Hi there!"


def test_window_trim(manager):
    """Messages beyond window_size should be trimmed (oldest removed)."""
    store = manager.get_or_create("CA_004")
    for i in range(8):
        store.add_message(MessageRole.USER, f"message {i}")
    assert store.message_count == 5  # window_size=5


def test_context_storage(manager):
    store = manager.get_or_create("CA_005")
    store.set_context("caller_name", "Alice")
    assert store.get_context("caller_name") == "Alice"
    assert store.get_context("missing_key", "default") == "default"


def test_remove_store(manager):
    manager.get_or_create("CA_006")
    manager.remove("CA_006")
    assert manager.get("CA_006") is None
