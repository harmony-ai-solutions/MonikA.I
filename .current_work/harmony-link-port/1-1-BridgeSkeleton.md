# Phase 1: Project Setup & Bridge Skeleton

## Objective

Create the project directory structure, configuration system, main entry point, and logging infrastructure for the Harmony Link bridge process. This phase establishes the foundation that all subsequent phases build upon.

## Detailed Implementation Steps

### 1.1 Create Directory Structure

Create the following directory structure inside the MonikA.I repo:

```
harmony_bridge/
├── __init__.py
├── __main__.py          # Entry point: python -m harmony_bridge
├── config.py            # Configuration loading and validation
├── logging.py           # Logging setup
├── hl_client.py         # Harmony Link WebSocket client (Phase 2)
├── hl_events.py         # Harmony Link event type constants and models
├── hl_http_client.py    # HTTP fallback client (Phase 2)
├── tcp_server.py        # TCP server for RenPy (Phase 3)
├── translator.py        # Protocol translation (Phase 4)
├── emotion_mapper.py    # Ekman8 → 24-emotion mapping (Phase 5)
├── action_classifier.py # Action classification (Phase 6)
├── tts_handler.py       # TTS integration (Phase 7)
├── stt_handler.py       # STT integration (Phase 8)
├── bridge.py            # Main bridge orchestrator
config/
├── harmony_bridge.yaml  # Bridge configuration file
```

### 1.2 Configuration System

Create `harmony_bridge/config.py` with YAML-based configuration loading.

**Configuration file** `config/harmony_bridge.yaml`:

```yaml
# Harmony Link Bridge Configuration
harmony_link:
  # WebSocket endpoint for Harmony Link Event Server
  ws_endpoint: "ws://127.0.0.1:28080"
  # HTTP fallback endpoint
  http_endpoint: "http://127.0.0.1:28080"
  # Connection mode: "websocket" or "http"
  connection_mode: "websocket"
  # Entity ID configured in Harmony Link for Monika
  entity_id: "monika"
  # User entity ID
  user_entity_id: "user"
  # WebSocket receive buffer size
  ws_buffer_size: 8192000
  # Reconnection settings
  reconnect_attempts: 5
  reconnect_delay_seconds: 2

tcp_server:
  # TCP server settings (must match RenPy submod expectations)
  host: "127.0.0.1"
  port: 12346
  buffer_size: 8096
  # Maximum concurrent RenPy clients (typically 1)
  max_clients: 1

tts:
  # Enable TTS via Harmony Link
  enabled: true
  # Audio output directory for received TTS files
  audio_output_dir: "harmony_tts_cache"
  # TTS output type: "file" or "binary"
  output_type: "file"

stt:
  # Enable STT via Harmony Link
  enabled: true
  # Microphone settings
  sample_rate: 16000
  channels: 1
  bit_depth: 16

emotion:
  # Enable emotion mapping from Harmony Link Ekman8 to MonikA.I 24-emotion
  enabled: true

action:
  # Enable action classification
  enabled: true
  # Classification mode:
  #   "auto"  - Try RAG first, fall back to regex (default, recommended)
  #   "rag"   - Use Harmony Link RAG only, return normal_chat if unavailable
  #   "regex" - Use local regex patterns only, never contact RAG
  mode: "auto"
  # Path to actions config (reuse existing)
  actions_file: "actions.yml"
  # RAG-specific settings (only used when mode is "auto" or "rag")
  rag:
    # Timeout in seconds for RAG requests (sync and match)
    timeout: 5.0
    # Minimum similarity score (0.0-1.0) to accept a RAG match
    # Higher = stricter matching, Lower = more permissive
    # HL movement module uses ExecutionThreshold for the same purpose
    confidence_threshold: 0.5
    # Whether to re-sync actions to RAG on WebSocket reconnection
    resync_on_reconnect: true

logging:
  # Log level: DEBUG, INFO, WARNING, ERROR
  level: "INFO"
  # Log to file
  file: "harmony_bridge.log"
  # Console output
  console: true

startup:
  # Launch DDLC automatically
  launch_game: true
  # Game executable path (relative or absolute)
  game_path: ""
  # Show startup GUI config (set false for headless)
  show_config_gui: false
```

**Config loader** (`harmony_bridge/config.py`):

```python
"""
Harmony Link Bridge Configuration Loader
Loads and validates configuration from YAML file.
"""
import os
import yaml
import logging

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "config",
    "harmony_bridge.yaml"
)

class BridgeConfig:
    """Configuration container for the Harmony Link bridge."""
    
    def __init__(self, config_path=None):
        self.config_path = config_path or DEFAULT_CONFIG_PATH
        self._raw = {}
        self.load()
    
    def load(self):
        """Load configuration from YAML file."""
        if not os.path.exists(self.config_path):
            logger.warning(
                "Config file not found at %s. Using defaults.",
                self.config_path
            )
            self._set_defaults()
            return
        
        with open(self.config_path, "r") as f:
            self._raw = yaml.safe_load(f) or {}
        
        logger.info("Loaded configuration from %s", self.config_path)
    
    def _set_defaults(self):
        """Set default configuration values."""
        self._raw = {
            "harmony_link": {
                "ws_endpoint": "ws://127.0.0.1:28080",
                "http_endpoint": "http://127.0.0.1:28080",
                "connection_mode": "websocket",
                "entity_id": "monika",
                "user_entity_id": "user",
                "ws_buffer_size": 8192000,
                "reconnect_attempts": 5,
                "reconnect_delay_seconds": 2,
            },
            "tcp_server": {
                "host": "127.0.0.1",
                "port": 12346,
                "buffer_size": 8096,
                "max_clients": 1,
            },
            "tts": {"enabled": True, "audio_output_dir": "harmony_tts_cache"},
            "stt": {"enabled": True, "sample_rate": 16000},
            "emotion": {"enabled": True},
            "action": {
                "enabled": True,
                "mode": "auto",
                "actions_file": "actions.yml",
                "rag": {
                    "timeout": 5.0,
                    "confidence_threshold": 0.5,
                    "resync_on_reconnect": True,
                },
            },
            "logging": {"level": "INFO", "console": True},
            "startup": {"launch_game": True, "show_config_gui": False},
        }
    
    @property
    def harmony_link(self):
        return self._raw.get("harmony_link", {})
    
    @property
    def tcp_server(self):
        return self._raw.get("tcp_server", {})
    
    @property
    def tts(self):
        return self._raw.get("tts", {})
    
    @property
    def stt(self):
        return self._raw.get("stt", {})
    
    @property
    def emotion(self):
        return self._raw.get("emotion", {})
    
    @property
    def action(self):
        return self._raw.get("action", {})
    
    @property
    def logging_config(self):
        return self._raw.get("logging", {})
    
    @property
    def startup(self):
        return self._raw.get("startup", {})
```

### 1.3 Logging Setup

Create `harmony_bridge/logging.py`:

```python
"""
Logging configuration for Harmony Link Bridge.
"""
import logging
import sys

def setup_logging(config):
    """Configure logging based on bridge config."""
    log_config = config.logging_config
    level = getattr(logging, log_config.get("level", "INFO").upper(), logging.INFO)
    
    handlers = []
    
    # Console handler
    if log_config.get("console", True):
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(
            logging.Formatter("[%(asctime)s] %(name)s %(levelname)s: %(message)s")
        )
        handlers.append(console_handler)
    
    # File handler
    log_file = log_config.get("file")
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(name)-20s | %(levelname)-8s | %(message)s"
            )
        )
        handlers.append(file_handler)
    
    # Configure root logger
    root_logger = logging.getLogger("harmony_bridge")
    root_logger.setLevel(level)
    for handler in handlers:
        root_logger.addHandler(handler)
    
    return root_logger
```

### 1.4 Harmony Link Event Constants

Create `harmony_bridge/hl_events.py` with all event type constants and the event model class:

```python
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
```

### 1.5 Main Entry Point

Create `harmony_bridge/__main__.py`:

```python
"""
Harmony Link Bridge - Main Entry Point
Run with: python -m harmony_bridge
"""
import asyncio
import logging
import signal
import sys

from harmony_bridge.config import BridgeConfig
from harmony_bridge.logging import setup_logging

logger = logging.getLogger(__name__)


async def main():
    """Main entry point for the Harmony Link bridge."""
    # Load configuration
    config = BridgeConfig()
    
    # Setup logging
    setup_logging(config)
    logger.info("Harmony Link Bridge starting...")
    
    # TODO: Initialize components (subsequent phases)
    # - Harmony Link WebSocket client
    # - TCP server
    # - Protocol translator
    # - Emotion mapper
    # - Action classifier
    # - TTS handler
    # - STT handler
    
    logger.info("Bridge skeleton ready. Waiting for implementation phases.")
    
    # Keep running until interrupted
    try:
        await asyncio.Event().wait()
    except asyncio.CancelledError:
        logger.info("Bridge shutting down...")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBridge stopped by user.")
        sys.exit(0)
```

Create `harmony_bridge/__init__.py`:

```python
"""Harmony Link Bridge - Connects MonikA.I to Harmony Link ecosystem."""
__version__ = "0.1.0"
```

### 1.6 Requirements File

Create `requirements-harmony-bridge.txt`:

```
# Harmony Link Bridge Dependencies
websockets>=12.0
pyyaml>=6.0
```

### 1.7 Launch Script

Create `run_harmony_bridge.bat` for Windows:

```bat
@echo off
echo Starting Harmony Link Bridge...
python -m harmony_bridge %*
```

Create `run_harmony_bridge.sh` for Linux/Mac:

```bash
#!/bin/bash
echo "Starting Harmony Link Bridge..."
python3 -m harmony_bridge "$@"
```

## Files to Create

| File | Purpose |
|------|---------|
| `harmony_bridge/__init__.py` | Package init with version |
| `harmony_bridge/__main__.py` | Main entry point |
| `harmony_bridge/config.py` | Configuration loader |
| `harmony_bridge/logging.py` | Logging setup |
| `harmony_bridge/hl_events.py` | Event types and models |
| `harmony_bridge/bridge.py` | Bridge orchestrator (stub) |
| `harmony_bridge/hl_client.py` | WebSocket client (stub) |
| `harmony_bridge/tcp_server.py` | TCP server (stub) |
| `harmony_bridge/translator.py` | Protocol translator (stub) |
| `harmony_bridge/emotion_mapper.py` | Emotion mapper (stub) |
| `harmony_bridge/action_classifier.py` | Action classifier (stub) |
| `harmony_bridge/tts_handler.py` | TTS handler (stub) |
| `harmony_bridge/stt_handler.py` | STT handler (stub) |
| `config/harmony_bridge.yaml` | Default configuration |
| `requirements-harmony-bridge.txt` | Python dependencies |
| `run_harmony_bridge.bat` | Windows launch script |
| `run_harmony_bridge.sh` | Linux/Mac launch script |

## Codebase Mapping Documents Consulted

- VNGE plugin `harmony_modules/common.py` — Event type constants pattern
- VNGE plugin `harmony.ini` — Configuration structure pattern
- Harmony Link `config-sample.json` — Port and endpoint defaults

## Progress Checklist

- [ ] Create `harmony_bridge/` package directory with all stub files
- [ ] Implement `config.py` with YAML loading and defaults
- [ ] Implement `logging.py` with console and file handlers
- [ ] Implement `hl_events.py` with all event type constants and model
- [ ] Implement `__main__.py` entry point
- [ ] Create `config/harmony_bridge.yaml` default configuration
- [ ] Create `requirements-harmony-bridge.txt`
- [ ] Create launch scripts
- [ ] Verify: `python -m harmony_bridge` starts without errors
