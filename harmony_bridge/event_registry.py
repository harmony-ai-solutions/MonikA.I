"""
Event Handler Registry for Harmony Link Bridge.
Provides a centralized dispatch mechanism for incoming events.
"""
import logging
from collections import defaultdict
from typing import Callable, Dict, List

from harmony_bridge.hl_events import HarmonyLinkEvent

logger = logging.getLogger(__name__)


class EventHandlerRegistry:
    """Registry that dispatches Harmony Link events to registered handlers."""
    
    def __init__(self):
        # Map of event_type -> list of handler callbacks
        self._handlers: Dict[str, List[Callable]] = defaultdict(list)
        # Handlers that receive ALL events
        self._global_handlers: List[Callable] = []
    
    def register(self, event_type: str, handler: Callable):
        """
        Register a handler for a specific event type.
        
        Args:
            event_type: The Harmony Link event type string (e.g. 'AI_SPEECH')
            handler: Callback function that receives HarmonyLinkEvent
        """
        if handler not in self._handlers[event_type]:
            self._handlers[event_type].append(handler)
            logger.debug("Registered handler for %s: %s", event_type, handler.__name__)
    
    def register_global(self, handler: Callable):
        """Register a handler that receives ALL events."""
        if handler not in self._global_handlers:
            self._global_handlers.append(handler)
    
    def unregister(self, event_type: str, handler: Callable):
        """Unregister a handler for a specific event type."""
        if handler in self._handlers[event_type]:
            self._handlers[event_type].remove(handler)
    
    def dispatch(self, event: HarmonyLinkEvent):
        """
        Dispatch an event to all registered handlers.
        Called by the WebSocket client when an event is received.
        """
        # Dispatch to type-specific handlers
        handlers = self._handlers.get(event.event_type, [])
        for handler in handlers:
            try:
                handler(event)
            except Exception as e:
                logger.error(
                    "Error in handler %s for event %s: %s",
                    handler.__name__, event.event_type, e
                )
        
        # Dispatch to global handlers
        for handler in self._global_handlers:
            try:
                handler(event)
            except Exception as e:
                logger.error(
                    "Error in global handler %s: %s",
                    handler.__name__, e
                )
    
    @property
    def handler_count(self) -> int:
        """Total number of registered handlers."""
        count = len(self._global_handlers)
        for handlers in self._handlers.values():
            count += len(handlers)
        return count
