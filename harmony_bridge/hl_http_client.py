"""
Harmony Link HTTP Fallback Client
Uses HTTP POST for event delivery when WebSocket is not available.
Modeled after the VNGE plugin's HTTP fallback pattern.
"""
import json
import logging
import urllib.request
import uuid

from harmony_bridge.hl_events import (
    HarmonyLinkEvent,
    EVENT_STATE_NEW,
    EVENT_TYPE_INIT_ENTITY,
)

logger = logging.getLogger(__name__)


class HarmonyLinkHTTPClient:
    """HTTP-based client for Harmony Link Event Server."""
    
    def __init__(self, config, listen_port=28099):
        self.http_endpoint = config.harmony_link.get(
            "http_endpoint", "http://127.0.0.1:28080"
        )
        self.entity_id = config.harmony_link.get("entity_id", "monika")
        self.user_entity_id = config.harmony_link.get("user_entity_id", "user")
        self.listen_port = listen_port
        self.session_id = ""
        self._handlers = []
    
    def register_handler(self, handler):
        if handler not in self._handlers:
            self._handlers.append(handler)
    
    def send_event(self, event):
        """Send event via HTTP POST. Response events come to our HTTP listener."""
        try:
            data = event.to_json().encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "Harmony-Result-Port": str(self.listen_port),
            }
            if self.session_id:
                headers["Harmony-Session-Id"] = self.session_id
            
            req = urllib.request.Request(
                self.http_endpoint,
                data=data,
                headers=headers,
                method="POST"
            )
            
            with urllib.request.urlopen(req, timeout=30) as response:
                # Update session ID from response
                new_session = response.headers.get("Harmony-Session-Id", "")
                if new_session:
                    self.session_id = new_session
                
                response_data = response.read().decode("utf-8")
                if response_data:
                    response_event = HarmonyLinkEvent.from_json(response_data)
                    for handler in self._handlers:
                        handler(response_event)
                
                return True
                
        except Exception as e:
            logger.error("HTTP event send failed: %s", e)
            return False
    
    def send_init_entity(self):
        """Send INIT_ENTITY via HTTP."""
        init_event = HarmonyLinkEvent(
            event_id=str(uuid.uuid4()),
            event_type=EVENT_TYPE_INIT_ENTITY,
            status=EVENT_STATE_NEW,
            payload={
                "entity_id": self.entity_id,
                "participant_ids": [self.entity_id, self.user_entity_id],
            }
        )
        return self.send_event(init_event)
