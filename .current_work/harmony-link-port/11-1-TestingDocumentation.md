# Phase 11: Testing & Documentation

## Objective

Create integration tests for the bridge components and write user-facing documentation including a setup guide, changelog, and updated README.

## Detailed Implementation Steps

### 11.1 Test Structure

Create test files in a `tests/` directory:

```
tests/
├── __init__.py
├── test_config.py              # Config loading and validation
├── test_hl_events.py           # Event serialization/deserialization
├── test_emotion_mapper.py      # Ekman8 → 24-emotion mapping
├── test_action_classifier.py   # Action regex classification
├── test_protocol_translation.py # TCP ↔ HL event translation
├── test_tcp_server.py          # TCP server protocol handling
├── test_event_registry.py      # Event dispatch registry
└── test_integration.py         # End-to-end integration test
```

### 11.2 Unit Tests

**`tests/test_config.py`**:
```python
"""Tests for configuration loading."""
import os
import pytest
from harmony_bridge.config import BridgeConfig

def test_default_config():
    """Config loads with sensible defaults."""
    config = BridgeConfig(config_path="/nonexistent")
    assert config.harmony_link.get("ws_endpoint") == "ws://127.0.0.1:28080"
    assert config.tcp_server.get("port") == 12346
    assert config.tcp_server.get("host") == "127.0.0.1"

def test_yaml_config(tmp_path):
    """Config loads from YAML file."""
    config_file = tmp_path / "test_config.yaml"
    config_file.write_text("""
harmony_link:
  ws_endpoint: "ws://localhost:9999"
  entity_id: "test_monika"
tcp_server:
  port: 12345
""")
    config = BridgeConfig(config_path=str(config_file))
    assert config.harmony_link.get("ws_endpoint") == "ws://localhost:9999"
    assert config.harmony_link.get("entity_id") == "test_monika"
    assert config.tcp_server.get("port") == 12345
```

**`tests/test_hl_events.py`**:
```python
"""Tests for Harmony Link event model."""
from harmony_bridge.hl_events import HarmonyLinkEvent, EVENT_STATE_NEW, EVENT_TYPE_AI_SPEECH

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
    assert event.payload["content"] == "Hi!"

def test_roundtrip():
    """Event survives serialization roundtrip."""
    original = HarmonyLinkEvent("id1", "TEST_TYPE", "NEW", {"key": "value"})
    json_str = original.to_json()
    restored = HarmonyLinkEvent.from_json(json_str)
    assert restored.event_id == original.event_id
    assert restored.event_type == original.event_type
    assert restored.payload == original.payload
```

**`tests/test_emotion_mapper.py`**:
```python
"""Tests for emotion mapping."""
from harmony_bridge.config import BridgeConfig
from harmony_bridge.emotion_mapper import EmotionMapper

def setup_mapper():
    config = BridgeConfig(config_path="/nonexistent")
    return EmotionMapper(config)

def test_ekman8_maps_to_valid_emotion():
    """Each Ekman8 emotion maps to a valid MonikA.I emotion."""
    mapper = setup_mapper()
    valid_emotions = {
        "triumphant", "smug", "teasing", "outraged", "annoyed", "pouty",
        "ecstatic", "happy", "passionate", "flirtatious", "affectionate",
        "revolted", "disgusted", "displeased", "terrified", "afraid",
        "anxious", "devastated", "saddened", "disappointed", "shocked",
        "surprised", "startled", "neutral"
    }
    for ekman8 in ["neutral", "happy", "sad", "angry", "afraid", "surprised", "disgusted", "annoyed"]:
        mapper.update_from_harmony_link(ekman8)
        emotion = mapper.get_current_emotion()
        assert emotion in valid_emotions, f"Ekman8 '{ekman8}' mapped to invalid emotion '{emotion}'"

def test_unknown_emotion_falls_to_neutral():
    """Unknown emotions fall back to neutral."""
    mapper = setup_mapper()
    mapper.update_from_harmony_link("completely_unknown_emotion")
    assert mapper.get_current_emotion() == "neutral"

def test_happy_variety():
    """Happy emotion produces variety over multiple calls."""
    mapper = setup_mapper()
    results = set()
    for _ in range(100):
        mapper.update_from_harmony_link("happy")
        results.add(mapper.get_current_emotion())
    # Should have at least 2 different emotions from 100 calls
    assert len(results) >= 2, f"Expected variety, got: {results}"
```

**`tests/test_action_classifier.py`**:
```python
"""Tests for action classification."""
from harmony_bridge.config import BridgeConfig
from harmony_bridge.action_classifier import ActionClassifier

def setup_classifier():
    config = BridgeConfig(config_path="/nonexistent")
    return ActionClassifier(config)

def test_greetings():
    clf = setup_classifier()
    assert clf.classify("Hello Monika!") == "greetings"
    assert clf.classify("Hi there") == "greetings"

def test_goodbye():
    clf = setup_classifier()
    assert clf.classify("Goodbye my love") == "goodbye"
    assert clf.classify("I have to go now, bye") == "goodbye"

def test_normal_chat():
    clf = setup_classifier()
    assert clf.classify("How was your day?") == "normal_chat"
    assert clf.classify("Tell me about yourself") == "normal_chat"

def test_compliment():
    clf = setup_classifier()
    assert clf.classify("You are beautiful") == "compliment"
    assert clf.classify("I love you") == "compliment"

def test_ask_kiss():
    clf = setup_classifier()
    assert clf.classify("Can I kiss you?") == "ask_kiss"

def test_empty_text():
    clf = setup_classifier()
    assert clf.classify("") == "normal_chat"
```

**`tests/test_protocol_translation.py`**:
```python
"""Tests for protocol translation."""
from harmony_bridge.translator import ProtocolTranslator

def test_split_text_into_chunks():
    """Text splitting matches original split_text_like_renpy."""
    text = "Hello there! How are you today? I'm doing great."
    chunks = ProtocolTranslator._split_text_into_chunks(text)
    assert len(chunks) == 3
    assert chunks[0] == "Hello there!"
    assert chunks[1] == "How are you today?"
    assert chunks[2] == "I'm doing great."

def test_format_for_renpy():
    """Response formatting matches original protocol."""
    formatted = ProtocolTranslator._format_for_renpy(
        None, "Hello! How are you?", "happy", "normal_chat"
    )
    assert "|||" in formatted
    assert "/gnormal_chat" in formatted
    assert "happy" in formatted

def test_format_for_renpy_multichunk():
    """Multi-chunk response formatting."""
    formatted = ProtocolTranslator._format_for_renpy(
        None, "Hello! How are you?", "happy", "normal_chat"
    )
    parts = formatted.split("/g")
    assert len(parts) == 2
    chunks = parts[0].split("&&&")
    assert len(chunks) == 2
    for chunk in chunks:
        assert "|||happy" in chunk
```

### 11.3 Integration Test

**`tests/test_integration.py`**:
```python
"""
Integration test - requires Harmony Link running.
Tests the full message flow: RenPy TCP → Bridge → Harmony Link → Bridge → RenPy TCP
"""
import asyncio
import pytest
from socket import AF_INET, SOCK_STREAM, socket

# Skip if Harmony Link is not running
pytestmark = pytest.mark.skipif(
    not _harmony_link_reachable(),
    reason="Harmony Link not running"
)

def _harmony_link_reachable():
    try:
        s = socket(AF_INET, SOCK_STREAM)
        s.settimeout(1)
        s.connect(("127.0.0.1", 28080))
        s.close()
        return True
    except:
        return False

@pytest.mark.asyncio
async def test_full_text_chat_flow():
    """Test complete text chat flow through the bridge."""
    # This test would:
    # 1. Start the bridge
    # 2. Connect a mock RenPy TCP client
    # 3. Send a text message
    # 4. Verify response format
    pass
```

### 11.4 Documentation

**Update `README.md`** — Add Harmony Link section:

```markdown
## Harmony Link Integration

MonikA.I can connect to [Harmony Link](https://github.com/harmony-ai-solutions/harmony-link-private)
for AI-powered conversations using cloud or local LLM providers.

### Quick Start

1. Install Harmony Link and configure an AI provider
2. Install bridge dependencies: `pip install -r requirements-harmony-bridge.txt`
3. Configure: Edit `config/harmony_bridge.yaml`
4. Start Harmony Link
5. Run: `run_harmony_bridge.bat` (Windows) or `./run_harmony_bridge.sh` (Linux/Mac)
6. Launch DDLC and start chatting

### Features

- **Zero submod changes** — Works with existing RenPy MAS submod
- **Harmony Link AI backend** — Use any LLM provider supported by Harmony Link
- **Emotion mapping** — Ekman8 emotions mapped to 24 MonikA.I emotions
- **TTS via Harmony Link** — Use Harmony Link's TTS providers
- **STT via Harmony Link** — Voice input through Harmony Link's STT
```

**Create `docs/harmony-link-setup.md`**:

```markdown
# Harmony Link Bridge Setup Guide

## Prerequisites

- Harmony Link installed and running
- Python 3.9+
- DDLC with MAS and MonikA.I submod installed

## Configuration

Edit `config/harmony_bridge.yaml`:

### Harmony Link Connection
- `ws_endpoint`: WebSocket URL (default: `ws://127.0.0.1:28080`)
- `entity_id`: Entity ID configured in Harmony Link (default: `monika`)

### Features
- `tts.enabled`: Enable TTS via Harmony Link
- `stt.enabled`: Enable STT via Harmony Link
- `emotion.enabled`: Enable emotion mapping
- `action.enabled`: Enable action classification

## Troubleshooting

### Bridge cannot connect to Harmony Link
- Ensure Harmony Link is running
- Check the WebSocket port (default: 28080)
- Check firewall settings

### RenPy cannot connect to bridge
- Ensure bridge is running before launching DDLC
- Check TCP port 12346 is not in use
- Check bridge logs for errors
```

**Update `CHANGELOG.md`**:

```markdown
## [0.1.0] - Harmony Link Bridge

### Added
- Harmony Link bridge process connecting MonikA.I to Harmony Link ecosystem
- WebSocket client for Harmony Link Event Server
- Backward-compatible TCP server on port 12346
- Protocol translation between TCP and Harmony Link events
- Emotion mapping from Ekman8 to 24 MonikA.I emotions
- Regex-based action classification
- TTS integration via Harmony Link TTS module
- STT integration via Harmony Link STT module
- YAML-based configuration system
```

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `tests/__init__.py` | Create | Test package init |
| `tests/test_config.py` | Create | Config loading tests |
| `tests/test_hl_events.py` | Create | Event model tests |
| `tests/test_emotion_mapper.py` | Create | Emotion mapping tests |
| `tests/test_action_classifier.py` | Create | Action classification tests |
| `tests/test_protocol_translation.py` | Create | Protocol translation tests |
| `tests/test_tcp_server.py` | Create | TCP server tests |
| `tests/test_event_registry.py` | Create | Event registry tests |
| `tests/test_integration.py` | Create | End-to-end integration test |
| `README.md` | Modify | Add Harmony Link section |
| `docs/harmony-link-setup.md` | Create | Setup guide |
| `CHANGELOG.md` | Modify | Add bridge entry |

## Progress Checklist

- [ ] Create test directory and `__init__.py`
- [ ] Write `test_config.py` — config loading and defaults
- [ ] Write `test_hl_events.py` — event serialization roundtrip
- [ ] Write `test_emotion_mapper.py` — all Ekman8 emotions map to valid 24-emotions
- [ ] Write `test_action_classifier.py` — keyword classification for all 9 actions
- [ ] Write `test_protocol_translation.py` — TCP format matching
- [ ] Write `test_tcp_server.py` — protocol parsing
- [ ] Write `test_event_registry.py` — dispatch correctness
- [ ] Write `test_integration.py` — end-to-end flow (requires HL running)
- [ ] Update `README.md` with Harmony Link section
- [ ] Create `docs/harmony-link-setup.md` setup guide
- [ ] Update `CHANGELOG.md`
- [ ] All unit tests pass
