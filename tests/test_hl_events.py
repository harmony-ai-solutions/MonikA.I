"""Tests for Harmony Link event model."""
from harmony_bridge.hl_events import HarmonyLinkEvent, EVENT_STATE_NEW, EVENT_TYPE_AI_SPEECH, EVENT_STATE_SUCCESS

def test_event_serialization():
    """Event serializes to JSON correctly."""
    event = HarmonyLinkEvent(
        event_id="test-123",
        event_type=EVENT_TYPE_AI_SPEECH,
        status=EVENT_STATE_NEW,
        payload={"content": "Hello!"}
    )
    json_str = event.to_json()
    assert '"event_id": "test-123"' in json_str
    assert '"event_type": "AI_SPEECH"' in json_str

def test_event_deserialization():
    """Event deserializes from JSON correctly."""
    json_str = '{"event_id": "test-456", "event_type": "AI_SPEECH", "status": "SUCCESS", "payload": {"content": "Hi!"}}'
    event = HarmonyLinkEvent.from_json(json_str)
    assert event.event_id == "test-456"
    assert event.event_type == "AI_SPEECH"
    assert event.status == "SUCCESS"
    assert event.payload["content"] == "Hi!"

def test_roundtrip():
    """Event survives serialization roundtrip."""
    original = HarmonyLinkEvent("id1", "TEST_TYPE", "NEW", {"key": "value"})
    json_str = original.to_json()
    restored = HarmonyLinkEvent.from_json(json_str)
    assert restored.event_id == original.event_id
    assert restored.event_type == original.event_type
    assert restored.payload == original.payload

def test_event_repr():
    """Event has useful repr."""
    event = HarmonyLinkEvent("id", EVENT_TYPE_AI_SPEECH, EVENT_STATE_SUCCESS)
    assert "AI_SPEECH" in repr(event)
    assert "SUCCESS" in repr(event)

def test_default_payload():
    """Event defaults to empty dict payload."""
    event = HarmonyLinkEvent("id", "TYPE")
    assert event.payload == {}
    assert event.status == EVENT_STATE_NEW
