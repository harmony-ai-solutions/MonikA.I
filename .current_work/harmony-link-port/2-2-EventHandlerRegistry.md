# Phase 2-2: Event Handler Registry

## Objective

Create a registry pattern for handling incoming Harmony Link events. This decouples event reception from event processing, allowing each module (TTS, STT, emotion, etc.) to register for specific event types.

## Detailed Implementation Steps

### 2.2 Event Handler Registry

The registry is used by the WebSocket client to dispatch events to the appropriate handlers. Each handler registers for specific event types.

```python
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
```

### Integration with WebSocket Client

The `HarmonyLinkClient` from Phase 2-1 should use the registry as its dispatch mechanism. Update the client's `_receive_loop` to use the registry:

```python
# In hl_client.py, modify __init__ to accept registry:
def __init__(self, config, event_registry=None):
    # ... existing init ...
    self._registry = event_registry

# In _receive_loop, replace direct handler dispatch:
# OLD:
#   for handler in self._handlers:
#       handler(event)
# NEW:
if self._registry:
    self._registry.dispatch(event)
else:
    # Fallback to direct handlers
    for handler in self._handlers:
        handler(event)
```

### Event Type to Handler Mapping (Reference)

This shows which bridge modules will register for which events:

| Event Type | Direction | Handler Module | Phase |
|------------|-----------|---------------|-------|
| `AI_SPEECH` | HL → Bridge | `tts_handler.py` | 7 |
| `AI_UTTERANCE` | HL → Bridge | `translator.py` | 4 |
| `AI_EXPRESSION_UPDATE` | HL → Bridge | `emotion_mapper.py` | 5 |
| `AI_STATUS` | HL → Bridge | `translator.py` | 4 |
| `STT_OUTPUT_TEXT` | HL → Bridge | `stt_handler.py` | 8 |
| `STT_SPEECH_STARTED` | HL → Bridge | `stt_handler.py` | 8 |
| `STT_SPEECH_STOPPED` | HL → Bridge | `stt_handler.py` | 8 |
| `STT_FETCH_MICROPHONE` | HL → Bridge | `stt_handler.py` | 8 |
| `CONNECTION_PING` | HL → Bridge | handled internally by client | 2 |
| `CONNECTION_PONG` | HL → Bridge | handled internally by client | 2 |
| `ENTITY_DECISION_REQUEST` | HL → Bridge | `translator.py` | 4 |
| `FETCH_CONFIGURED_ENTITIES` | Bridge → HL | `bridge.py` (capability detection) | 1 |
| `RAG_SYNC_ACTIONS` | Bridge → HL | `action_classifier.py` (startup sync) | 6 |
| `RAG_MATCH_ACTIONS` | Bridge → HL → Bridge | `action_classifier.py` (per-message) | 6 |

> **Note**: `RAG_SYNC_ACTIONS` and `RAG_MATCH_ACTIONS` are sent by the bridge to HL. The bridge does not register handlers for these events — it sends them and awaits responses. HL needs to handle these events internally and route them to the RAG module. See Phase 6-1 for payload formats and HL prerequisites.

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `harmony_bridge/event_registry.py` | Create | Event handler registry |
| `harmony_bridge/hl_client.py` | Modify | Accept and use registry for dispatch |

## Codebase Mapping Documents Consulted

- VNGE plugin `harmony_modules/common.py` — `HarmonyClientModuleBase` pattern with `handle_event()` dispatch
- VNGE plugin `harmony_modules/connector.py` — `ConnectorEventHandler.handle_event()` broadcasting to registered handlers

## Progress Checklist

- [ ] Create `event_registry.py` with typed handler registration
- [ ] Update `hl_client.py` to accept and use the registry
- [ ] Verify: Registry dispatches events to correct handlers
- [ ] Verify: Registry handles errors in individual handlers gracefully
