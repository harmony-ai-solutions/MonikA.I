"""
Harmony Link Event Types and Models.
Mirrors the constants from harmony-link-private/events/events.go
"""
import json

# Event States
EVENT_STATE_SUCCESS = "SUCCESS"
EVENT_STATE_ERROR = "ERROR"
EVENT_STATE_NEW = "NEW"
EVENT_STATE_PENDING = "PENDING"

# Init Event Types
EVENT_TYPE_INIT_ENTITY = "INIT_ENTITY"
EVENT_TYPE_ENVIRONMENT_LOADED = "ENVIRONMENT_LOADED"
EVENT_TYPE_FETCH_CONFIGURED_ENTITIES = "FETCH_CONFIGURED_ENTITIES"

# Backend Event Types
EVENT_TYPE_AI_STATUS = "AI_STATUS"
EVENT_TYPE_AI_UTTERANCE = "AI_UTTERANCE"
EVENT_TYPE_AI_SPEECH = "AI_SPEECH"
EVENT_TYPE_AI_ACTION = "AI_ACTION"
EVENT_TYPE_AI_EXPRESSION_UPDATE = "AI_EXPRESSION_UPDATE"

# Utterance Event Types
EVENT_TYPE_ENTITY_UTTERANCE = "ENTITY_UTTERANCE"
EVENT_TYPE_USER_UTTERANCE = "USER_UTTERANCE"

# STT Event Types
EVENT_TYPE_STT_INPUT_AUDIO = "STT_INPUT_AUDIO"
EVENT_TYPE_STT_OUTPUT_TEXT = "STT_OUTPUT_TEXT"
EVENT_TYPE_STT_START_LISTEN = "STT_START_LISTEN"
EVENT_TYPE_STT_STOP_LISTEN = "STT_STOP_LISTEN"
EVENT_TYPE_STT_FETCH_MICROPHONE = "STT_FETCH_MICROPHONE"
EVENT_TYPE_STT_FETCH_MICROPHONE_RESULT = "STT_FETCH_MICROPHONE_RESULT"

# TTS Event Types
EVENT_TYPE_TTS_GENERATE_SPEECH = "TTS_GENERATE_SPEECH"
EVENT_TYPE_TTS_PLAYBACK_DONE = "TTS_PLAYBACK_DONE"

# Connection Keepalive
EVENT_TYPE_CONNECTION_PING = "CONNECTION_PING"
EVENT_TYPE_CONNECTION_PONG = "CONNECTION_PONG"

# RAG Event Types
EVENT_TYPE_RAG_SYNC_ACTIONS = "RAG_SYNC_ACTIONS"
EVENT_TYPE_RAG_MATCH_ACTIONS = "RAG_MATCH_ACTIONS"

# Utterance Types
UTTERANCE_VERBAL = "UTTERANCE_VERBAL"
UTTERANCE_NONVERBAL = "UTTERANCE_NONVERBAL"
UTTERANCE_COMBINED = "UTTERANCE_COMBINED"


class HarmonyLinkEvent:
    """Represents a Harmony Link event."""
    
    def __init__(self, event_id, event_type, status=EVENT_STATE_NEW, payload=None):
        self.event_id = event_id
        self.event_type = event_type
        self.status = status
        self.payload = payload or {}
    
    def to_json(self):
        """Serialize event to JSON string."""
        return json.dumps({
            "event_id": self.event_id,
            "event_type": self.event_type,
            "status": self.status,
            "payload": self.payload,
        })
    
    @classmethod
    def from_json(cls, json_str):
        """Deserialize event from JSON string."""
        data = json.loads(json_str)
        return cls(
            event_id=data.get("event_id", ""),
            event_type=data.get("event_type", ""),
            status=data.get("status", EVENT_STATE_NEW),
            payload=data.get("payload", {}),
        )
    
    def __repr__(self):
        return f"HarmonyLinkEvent(type={self.event_type}, status={self.status})"
