"""
Protocol Translator between MonikA.I TCP and Harmony Link WebSocket events.
Converts raw TCP text protocol <-> JSON HarmonyLinkEvent format.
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
    
    TCP -> HL: User text from RenPy becomes ENTITY_UTTERANCE events
    HL -> TCP: AI_SPEECH/AI_UTTERANCE events become formatted TCP responses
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
            await self._send_user_utterance("I need to go now. Goodbye!", client_id, step)
            return await self._wait_for_response(client_id, timeout=30)
        
        elif msg_type == "text":
            user_text = message["text"]
            logger.info("User text message (step %d): %s", step, user_text[:100])
            
            # Send to Harmony Link as USER_UTTERANCE
            await self._send_user_utterance(user_text, client_id, step)
            
            # Wait for AI response
            return await self._wait_for_response(client_id, timeout=120)
        
        elif msg_type == "voice":
            # STT handled in Phase 8 via stt_handler
            logger.info("Voice input requested (step %d)", step)
            return None  # STT handler will take over
        
        return None
    
    async def _send_user_utterance(self, text: str, client_id, step: int):
        """Send user text as USER_UTTERANCE to Harmony Link."""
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
        if isinstance(payload, dict):
            content = payload.get("content", "")
        else:
            return
        
        if not content:
            logger.warning("AI_SPEECH with empty content")
            return
        
        logger.info("AI_SPEECH received: %s", content[:100])
        
        # Get emotion from expression update or use default
        emotion = self.emotion_mapper.get_current_emotion()
        
        # Classify action (synchronous regex fallback since we're in a sync handler)
        action = self.action_classifier.classify_sync(content)
        
        # Format for RenPy TCP protocol
        formatted = self._format_for_renpy(content, emotion, action)
        
        # Resolve the pending response for the first connected client
        # (max_clients=1 so there should only be one pending client)
        pending_client_ids = list(self._pending_responses.keys())
        if pending_client_ids:
            self._resolve_pending(pending_client_ids[0], formatted)
    
    def _on_ai_utterance(self, event: HarmonyLinkEvent):
        """Handle AI_UTTERANCE event (same processing as AI_SPEECH)."""
        self._on_ai_speech(event)
    
    def _on_expression_update(self, event: HarmonyLinkEvent):
        """Handle AI_EXPRESSION_UPDATE -- update current emotion state."""
        if event.status != EVENT_STATE_SUCCESS:
            return
        payload = event.payload
        if not isinstance(payload, dict):
            return
        
        emotional_state = payload.get("emotional_state", "neutral")
        
        # Enhanced fields from Plutchik protocol (Phase 5.2)
        intensity = payload.get("dominant_intensity", None)
        intensity_map = payload.get("emotion_intensities", None)
        active_dyads = payload.get("active_dyads", None)
        
        self.emotion_mapper.update_from_harmony_link(
            emotional_state=emotional_state,
            intensity=intensity,
            intensity_map=intensity_map,
            active_dyads=active_dyads,
        )
        logger.debug("Expression update: %s", emotional_state)
    
    def _on_ai_status(self, event: HarmonyLinkEvent):
        """Handle AI_STATUS -- may contain emotion state."""
        if event.status != EVENT_STATE_SUCCESS:
            return
        payload = event.payload
        if isinstance(payload, dict):
            mood = payload.get("mood", "")
            if mood:
                self.emotion_mapper.update_from_harmony_link(mood)
    
    def _format_for_renpy(self, text: str, emotion: str, action: str) -> str:
        """
        Format AI response for the RenPy TCP protocol.
        
        Output format: "sentence1|||emotion1&&&sentence2|||emotion2/gaction"
        """
        chunks = ProtocolTranslator._split_text_into_chunks(text)
        
        analyzed_chunks = []
        for chunk in chunks:
            if not chunk.strip():
                continue
            analyzed_chunks.append(f"{chunk}|||{emotion}")
        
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
