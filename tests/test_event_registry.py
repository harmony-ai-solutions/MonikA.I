"""Tests for event handler registry."""
from harmony_bridge.event_registry import EventHandlerRegistry
from harmony_bridge.hl_events import HarmonyLinkEvent

def test_register_and_dispatch():
    """Registered handler receives events."""
    registry = EventHandlerRegistry()
    received = []
    registry.register("TEST_EVENT", lambda e: received.append(e))
    
    event = HarmonyLinkEvent("id", "TEST_EVENT", "NEW", {"key": "value"})
    registry.dispatch(event)
    
    assert len(received) == 1
    assert received[0].event_id == "id"

def test_no_handler_for_event():
    """Unregistered event type doesn't crash."""
    registry = EventHandlerRegistry()
    event = HarmonyLinkEvent("id", "UNREGISTERED", "NEW")
    registry.dispatch(event)  # Should not raise

def test_global_handler():
    """Global handler receives all events."""
    registry = EventHandlerRegistry()
    received = []
    registry.register_global(lambda e: received.append(e))
    
    registry.dispatch(HarmonyLinkEvent("1", "TYPE_A"))
    registry.dispatch(HarmonyLinkEvent("2", "TYPE_B"))
    
    assert len(received) == 2

def test_handler_error_isolation():
    """Error in one handler doesn't affect others."""
    registry = EventHandlerRegistry()
    results = []
    
    def bad_handler(e):
        raise ValueError("test error")
    
    def good_handler(e):
        results.append(e.event_id)
    
    registry.register("TEST", bad_handler)
    registry.register("TEST", good_handler)
    
    registry.dispatch(HarmonyLinkEvent("test_id", "TEST"))
    assert "test_id" in results

def test_unregister():
    """Unregistered handler stops receiving events."""
    registry = EventHandlerRegistry()
    received = []
    handler = lambda e: received.append(e)
    
    registry.register("TEST", handler)
    registry.dispatch(HarmonyLinkEvent("1", "TEST"))
    assert len(received) == 1
    
    registry.unregister("TEST", handler)
    registry.dispatch(HarmonyLinkEvent("2", "TEST"))
    assert len(received) == 1  # Still 1, not 2

def test_handler_count():
    """handler_count is accurate."""
    registry = EventHandlerRegistry()
    assert registry.handler_count == 0
    
    registry.register("A", lambda e: None)
    registry.register("A", lambda e: None)
    registry.register("B", lambda e: None)
    registry.register_global(lambda e: None)
    
    assert registry.handler_count == 4
