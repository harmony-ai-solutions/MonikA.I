"""Tests for protocol translation."""
from unittest.mock import MagicMock

from harmony_bridge.config import BridgeConfig
from harmony_bridge.event_registry import EventHandlerRegistry
from harmony_bridge.translator import ProtocolTranslator


def setup_translator():
    """Create a ProtocolTranslator instance with mocked HL/tcp dependencies."""
    config = BridgeConfig(config_path="/nonexistent")
    registry = EventHandlerRegistry()
    return ProtocolTranslator(
        config=config,
        hl_client=MagicMock(spec=object),
        tcp_server=MagicMock(spec=object),
        event_registry=registry,
    )


def test_split_text_into_chunks():
    """Text splitting matches original split_text_like_renpy."""
    translator = setup_translator()
    text = "Hello there! How are you today? I'm doing great."
    chunks = ProtocolTranslator._split_text_into_chunks(text)
    assert len(chunks) == 3
    assert chunks[0] == "Hello there!"
    assert chunks[1] == "How are you today?"
    assert chunks[2] == "I'm doing great."


def test_split_long_text():
    """Long text is split into <=180 char chunks."""
    setup_translator()
    long_text = "This is a very long sentence that should exceed the one hundred eighty character limit because we need to make sure that the text splitting algorithm works correctly for longer messages that would otherwise be too long for the RenPy display system."
    chunks = ProtocolTranslator._split_text_into_chunks(long_text)
    for chunk in chunks:
        assert len(chunk) <= 180, f"Chunk too long: {len(chunk)} chars"


def test_format_for_renpy():
    """Response formatting matches original protocol."""
    translator = setup_translator()
    formatted = translator._format_for_renpy(
        "Hello! How are you?", "happy", "normal_chat"
    )
    assert "|||" in formatted
    assert "/gnormal_chat" in formatted
    assert "happy" in formatted


def test_format_for_renpy_multichunk():
    """Multi-chunk response formatting."""
    translator = setup_translator()
    formatted = translator._format_for_renpy(
        "Hello! How are you?", "happy", "normal_chat"
    )
    parts = formatted.split("/g")
    assert len(parts) == 2
    chunks = parts[0].split("&&&")
    assert len(chunks) == 2
    for chunk in chunks:
        assert "|||happy" in chunk


def test_split_multiline():
    """Multiline text splits by paragraph then sentence."""
    setup_translator()
    text = "First paragraph. With two sentences.\nSecond paragraph here."
    chunks = ProtocolTranslator._split_text_into_chunks(text)
    assert len(chunks) >= 2
