# Phase 4: Protocol Translation

## Objective

Implement the bidirectional protocol translator that converts between MonikA.I's raw TCP text protocol and Harmony Link's JSON WebSocket events. This is the core "glue" that makes the bridge work.

## Translation Mapping

### RenPy → Harmony Link (User Input)

| TCP Message | Harmony Link Event | Notes |
|-------------|-------------------|-------|
| `"chatbot/m"` then `"<text>/g<step>"` | `ENTITY_UTTERANCE` with `type=UTTERANCE_VERBAL` | User text message |
| `"begin_record/g<step>"` | Triggers STT pipeline (Phase 8) | Voice input |
| `"QUIT/g<step>"` | No event sent, just end conversation | Graceful exit |

### Harmony Link → RenPy (AI Response)

| Harmony Link Event | TCP Response | Notes |
|--------------------|-------------|-------|
| `AI_SPEECH` with status `SUCCESS` | `"<text>\|\|<emotion>&&&.../g<action>"` | Main AI response |
| `AI_UTTERANCE` with status `SUCCESS` | Same as AI_SPEECH | Alternative response format |
| `AI_EXPRESSION_UPDATE` | Used for emotion mapping (Phase 5) | Expression update |
| `STT_OUTPUT_TEXT` | Text forwarded to conversation pipeline | STT result |

## Detailed Implementation Steps

### 4.1 Protocol Translator

Create `harmony_bridge/translator.py`:

```python
"""
Protocol Translator between MonikA.I TCP and Harmony Link WebSocket events.
Converts raw TCP text protocol ↔ JSON HarmonyLinkEvent format.
"""
import asyncio
import logging
import re
import uuid
from typing import Optional

from harmony_bridge.hl_events import (
    HarmonyLinkEvent,
    EVENT_STATE_NEW,
    EVENT_STATE_SUCCESS,
    EVENT_TYPE_ENTITY_UTTERANCE,
    EVENT_TYPE_AI_SPEECH,
    EVENT_TYPE_AI_UTTERANCE,
    EVENT_TYPE_AI_EXPRESSION_UPDATE,
    EVENT_TYPE_AI_STATUS,
    EVENT_TYPE_USER_UTTERANCE,
    UTTERANCE_VERBAL,
)
from harmony_bridge.emotion_mapper import EmotionMapper
from harmony_bridge.action_classifier import ActionClassifier

logger = logging.getLogger(__name__)


class ProtocolTranslator:
    """
    Translates between TCP protocol and Harmony Link events.
    
    TCP → HL: User text from RenPy becomes ENTITY_UTTERANCE events
    HL → TCP: AI_SPEECH/AI_UTTERANCE events become formatted TCP responses
    """
    
    def __init__(self, config, hl_client, tcp_server, event_registry):
        self.config = config
        self.hl_client = hl_client
        self.tcp_server = tcp_server
        self.event_registry = event_registry
        
        # Initialize sub-translators
        self.emotion_mapper = EmotionMapper(config)
        self.action_classifier = ActionClassifier(config)
        
        # Pending response tracking
        self._pending_responses = {}  # client_id -> asyncio.Future
        
        # Register for Harmony Link events
        self.event_registry.register(EVENT_TYPE_AI_SPEECH, self._on_ai_speech)
        self.event_registry.register(EVENT_TYPE_AI_UTTERANCE, self._on_ai_utterance)
        self.event_registry.register(EVENT_TYPE_AI_EXPRESSION_UPDATE, self._on_expression_update)
        self.event_registry.register(EVENT_TYPE_AI_STATUS, self._on_ai_status)
    
    async def handle_renpy_message(self, message: dict) -> Optional[str]:
        """
        Handle a parsed message from the RenPy TCP client.
        
        Args:
            message: Parsed message dict from TCPServer
                {
                    'type': 'text' | 'voice' | 'quit',
                    'text': str,
                    'step': int,
                    'client': client_id,
                }
        
        Returns:
            Response string to send back to RenPy, or None if async.
        """
        msg_type = message["type"]
        client_id = message["client"]
        step = message["step"]
        
        if msg_type == "quit":
            logger.info("User requested quit")
            # Send QUIT as user utterance to let AI respond
            await self._send_user_utterance("I need to go now. Goodbye!", client_id, step)
            # Wait for AI response
            return await self._wait_for_response(client_id, timeout=30)
        
        elif msg_type == "text":
            user_text = message["text"]
            logger.info("User text message (step %d): %s", step, user_text[:100])
            
            # Send to Harmony Link as ENTITY_UTTERANCE
            await self._send_user_utterance(user_text, client_id, step)
            
            # Wait for AI response
            return await self._wait_for_response(client_id, timeout=120)
        
        elif msg_type == "voice":
            # STT handled in Phase 8
            logger.info("Voice input requested (step %d)", step)
            return None  # STT handler will take over
        
        return None
    
    async def _send_user_utterance(self, text: str, client_id, step: int):
        """Send user text as ENTITY_UTTERANCE to Harmony Link."""
        event = HarmonyLinkEvent(
            event_id=str(uuid.uuid4()),
            event_type=EVENT_TYPE_USER_UTTERANCE,
            status=EVENT_STATE_NEW,
            payload={
                "entity_id": self.config.harmony_link.get("user_entity_id", "user"),
                "type": UTTERANCE_VERBAL,
                "content": text,
                "message_id": f"msg_{step}",
            }
        )
        await self.hl_client.send_event(event)
        logger.debug("Sent USER_UTTERANCE: %s", text[:100])
    
    async def _wait_for_response(self, client_id, timeout=120):
        """
        Wait for AI response from Harmony Link.
        Creates a Future that gets resolved when AI_SPEECH/AI_UTTERANCE arrives.
        """
        loop = asyncio.get_event_loop()
        future = loop.create_future()
        self._pending_responses[client_id] = future
        
        try:
            response = await asyncio.wait_for(future, timeout=timeout)
            return response
        except asyncio.TimeoutError:
            logger.error("Timeout waiting for AI response")
            return "server_error"
        finally:
            self._pending_responses.pop(client_id, None)
    
    def _resolve_pending(self, client_id, response):
        """Resolve a pending response future."""
        future = self._pending_responses.get(client_id)
        if future and not future.done():
            future.set_result(response)
    
    # --- Harmony Link Event Handlers ---
    
    def _on_ai_speech(self, event: HarmonyLinkEvent):
        """Handle AI_SPEECH event from Harmony Link."""
        if event.status != EVENT_STATE_SUCCESS:
            return
        
        payload = event.payload
        content = payload.get("content", "")
        
        if not content:
            logger.warning("AI_SPEECH with empty content")
            return
        
        logger.info("AI_SPEECH received: %s", content[:100])
        
        # Get emotion from expression update or use default
        emotion = self.emotion_mapper.get_current_emotion()
        
        # Classify action
        action = self.action_classifier.classify(content)
        
        # Format for RenPy TCP protocol
        formatted = self._format_for_renpy(content, emotion, action)
        
        # Resolve the pending response for the first connected client
        # (MonikA.I only has one client at a time)
        for client_id in list(self._pending_responses.keys()):
            self._resolve_pending(client_id, formatted)
    
    def _on_ai_utterance(self, event: HarmonyLinkEvent):
        """Handle AI_UTTERANCE event (same processing as AI_SPEECH)."""
        self._on_ai_speech(event)
    
    def _on_expression_update(self, event: HarmonyLinkEvent):
        """Handle AI_EXPRESSION_UPDATE — update current emotion state."""
        if event.status != EVENT_STATE_SUCCESS:
            return
        payload = event.payload
        emotional_state = payload.get("emotional_state", "neutral")
        self.emotion_mapper.update_from_harmony_link(emotional_state)
        logger.debug("Expression update: %s", emotional_state)
    
    def _on_ai_status(self, event: HarmonyLinkEvent):
        """Handle AI_STATUS — may contain emotion state."""
        if event.status != EVENT_STATE_SUCCESS:
            return
        # AI_STATUS can contain mood/emotion information
        payload = event.payload
        if isinstance(payload, dict):
            mood = payload.get("mood", "")
            if mood:
                self.emotion_mapper.update_from_harmony_link(mood)
    
    def _format_for_renpy(self, text: str, emotion: str, action: str) -> str:
        """
        Format AI response for the RenPy TCP protocol.
        
        Output format: "sentence1|||emotion1&&&sentence2|||emotion2/gaction"
        
        This matches the format produced by main.py lines 504-516:
        - Split text into sentence chunks
        - Append emotion to each chunk with ||| separator
        - Join chunks with &&&
        - Append action with /g separator
        """
        # Split text into sentence chunks (matching main.py split_text_like_renpy)
        chunks = self._split_text_into_chunks(text)
        
        # Build the payload with emotions
        analyzed_chunks = []
        for chunk in chunks:
            if not chunk.strip():
                continue
            # Each chunk gets the current emotion
            # (In the original, each chunk was individually classified)
            analyzed_chunks.append(f"{chunk}|||{emotion}")
        
        # Join with &&& and append action
        payload = "&&&".join(analyzed_chunks)
        return f"{payload}/g{action}"
    
    @staticmethod
    def _split_text_into_chunks(text: str) -> list:
        """
        Split text into chunks matching the original split_text_like_renpy logic.
        See main.py lines 183-213.
        """
        final_chunks = []
        paragraphs = [p.strip() for p in text.split('\n') if p.strip()]
        
        for paragraph in paragraphs:
            sentences = re.split(r'(?<=[.!?])\s+', paragraph)
            for sentence in sentences:
                sentence = sentence.strip()
                if not sentence:
                    continue
                if len(sentence) <= 180:
                    final_chunks.append(sentence)
                else:
                    # Sentence too long, split it
                    words = sentence.split(' ')
                    temp_chunk = ""
                    for word in words:
                        if len(temp_chunk) + len(word) + 1 > 180:
                            final_chunks.append(temp_chunk.strip())
                            temp_chunk = word
                        else:
                            if temp_chunk:
                                temp_chunk += " " + word
                            else:
                                temp_chunk = word
                    if temp_chunk.strip():
                        final_chunks.append(temp_chunk.strip())
        
        return final_chunks
```

### 4.2 Bridge Orchestrator

Create `harmony_bridge/bridge.py` — the main orchestrator that wires everything together:

```python
"""
Bridge Orchestrator - Wires together all bridge components.
"""
import asyncio
import logging

from harmony_bridge.config import BridgeConfig
from harmony_bridge.event_registry import EventHandlerRegistry
from harmony_bridge.hl_client import HarmonyLinkClient
from harmony_bridge.tcp_server import TCPServer
from harmony_bridge.translator import ProtocolTranslator

logger = logging.getLogger(__name__)


class HarmonyBridge:
    """Main orchestrator for the Harmony Link bridge."""
    
    def __init__(self, config: BridgeConfig):
        self.config = config
        
        # Create event registry
        self.registry = EventHandlerRegistry()
        
        # Create Harmony Link client
        self.hl_client = HarmonyLinkClient(config, event_registry=self.registry)
        
        # Create TCP server (callback will be set after translator)
        self.tcp_server = TCPServer(config, on_message_callback=None)
        
        # Create translator (wires HL client ↔ TCP server)
        self.translator = ProtocolTranslator(
            config, self.hl_client, self.tcp_server, self.registry
        )
        
        # Wire TCP server callback to translator
        self.tcp_server._on_message = self.translator.handle_renpy_message
    
    async def start(self):
        """Start all bridge components."""
        logger.info("Starting Harmony Link Bridge...")
        
        # Start Harmony Link client
        await self.hl_client.start()
        
        # Start TCP server
        await self.tcp_server.start()
        
        logger.info("Bridge is running. Waiting for RenPy connection...")
    
    async def stop(self):
        """Stop all bridge components."""
        logger.info("Stopping Harmony Link Bridge...")
        await self.tcp_server.stop()
        await self.hl_client.stop()
```

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `harmony_bridge/translator.py` | Create | Bidirectional protocol translation |
| `harmony_bridge/bridge.py` | Create | Main orchestrator wiring all components |

## Codebase Mapping Documents Consulted

- [`main.py:504-516`](../../main.py:504) — Original emotion processing and payload formatting
- [`main.py:183-213`](../../main.py:183) — `split_text_like_renpy()` text chunking
- [`main.py:340-357`](../../main.py:340) — `send_answer()` action classification and response format
- [`monikai_chat.rpy:554-602`](../../game/Submods/AI_submod/monikai_chat.rpy:554) — RenPy-side parsing of response: `&&&` chunks, `|||` emotion, `/g` action
- Harmony Link [`events.go:136`](harmony-link-private/events/events.go:136) — Utterance structure with `content`, `type`, `audio_file`

## Progress Checklist

- [ ] Implement `ProtocolTranslator` with TCP → HL event conversion
- [ ] Implement `ENTITY_UTTERANCE` sending for user text
- [ ] Implement `AI_SPEECH`/`AI_UTTERANCE` receiving and TCP response formatting
- [ ] Implement `_format_for_renpy()` matching exact original format
- [ ] Implement `_split_text_into_chunks()` matching original logic
- [ ] Implement pending response tracking with asyncio Futures
- [ ] Implement `HarmonyBridge` orchestrator
- [ ] Wire TCP server callback through translator
- [ ] Test: End-to-end message flow from RenPy through Harmony Link and back
