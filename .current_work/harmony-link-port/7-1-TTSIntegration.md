# Phase 7: TTS Integration (Harmony Link TTS → RenPy Audio Playback)

## Objective

Implement TTS integration that requests speech generation from Harmony Link's TTS module and plays the audio through RenPy's `mvoice` audio channel. This replaces both the local Coqui/Tortoise TTS in [`main.py:120-152`](../../main.py:120) and the separate [`voicing.py`](../../voicing.py) voice server.

## Investigation Findings: How Default MonikA.I Handles TTS

### Two Separate TTS Systems

MonikA.I has **two independent TTS systems**, both of which play audio through `simpleaudio` in the Python backend — **not through RenPy's audio system**:

#### System 1: `voicing.py` — Always-On Voice Server (Port 12344)

A standalone TCP server that provides TTS for **every line of dialogue**:

```
RenPy renpy.say → monikai_voicing.rpy wraps renpy.say → TCP text to :12344
→ voicing.py generates audio via Coqui YourTTS → simpleaudio plays in Python process
```

Key details from [`voicing.py`](../../voicing.py):
- Listens on `127.0.0.1:12344` as a TCP server
- Uses Coqui YourTTS model
- Receives UTF-8 text, strips RenPy markup
- Plays audio via `simpleaudio` at 16kHz sample rate
- Launched separately via `voice.bat`

The RenPy side in [`monikai_voicing.rpy`](../../game/Submods/AI_submod/monikai_voicing.rpy):
- **Registers `mvoice` channel**: `renpy.music.register_channel("mvoice", mixer="sfx", loop=False)` — line 6
- Connects to port 12344 on init
- **Monkey-patches `renpy.say`** via `get_wrapped_say()` to intercept ALL dialogue — lines 31-36
- Sends every dialogue line's text to the voice server
- Defines `receiveMessage()` (line 8-10) but **never calls it** — dead code
- If connection fails, gracefully sets `connected = False` and skips voicing

#### System 2: `main.py` — Response TTS (Port 12346)

TTS for AI responses only, integrated into the main server loop:

```
AI response received → play_TTS() → generates audio → simpleaudio plays in main.py process
```

Key details from [`main.py:527-543`](../../main.py:527):
- Calls [`scripts/play_tts.py:play_TTS()`](../../scripts/play_tts.py:13) supporting YourTTS, XTTS v2, and Tortoise TTS
- Stops previous playback if still playing
- Plays via `simpleaudio` at the model's native sample rate

### Critical Discovery: The `mvoice` Channel Is Dead Code

The `mvoice` channel registered in [`monikai_voicing.rpy:6`](../../game/Submods/AI_submod/monikai_voicing.rpy:6) is **never used for playback**. Both TTS systems play audio externally via `simpleaudio`, completely bypassing RenPy's audio mixer. This means:

- No volume control through RenPy's settings
- Audio doesn't respect RenPy's SFX mixer volume
- The `mvoice` channel registration is wasted code

**This is a bug we should fix.** Playing TTS audio through the `mvoice` channel gives:
- Proper volume control via RenPy's SFX mixer
- Audio stays in the game's audio pipeline
- Cleaner architecture — no external audio library needed in the bridge

### RenPy Audio Playback

RenPy supports playing audio files programmatically via `renpy.music.play()`:

```python
renpy.music.play("path/to/audio.ogg", channel="mvoice", loop=False)
```

Supported formats: OGG Vorbis, MP3, WAV. The `mvoice` channel is already registered with `mixer="sfx"` and `loop=False` — perfect for voice playback.

### Audio File Location

The existing `game/Submods/AI_submod/audio/` directory already contains [`test.ogg`](../../game/Submods/AI_submod/audio/test.ogg). TTS audio files should be saved here for RenPy access.

## Design: TTS Audio Through RenPy's mvoice Channel

### Approach: Bridge Saves Audio + RenPy Plays on mvoice

```mermaid
sequenceDiagram
    participant B as Bridge
    participant HL as Harmony Link
    participant TTS as TTS Provider
    participant R as RenPy

    Note over B: AI response received
    B->>HL: TTS_GENERATE_SPEECH with text
    HL->>TTS: Forward to TTS provider
    TTS->>HL: Audio file
    HL->>B: AI_SPEECH with audio_file path
    B->>B: Copy audio to game/Submods/AI_submod/audio/
    B->>R: TCP: VOICE:filename.ogg
    R->>R: renpy.music.play on mvoice channel
    B->>R: TCP: response_text/gaction
    R->>R: Display dialogue with emotions
    B->>HL: TTS_PLAYBACK_DONE cleanup
```

### Protocol Extension

The bridge sends audio to RenPy via a new TCP command **before** the text response:

1. **Bridge → RenPy**: `VOICE:harmony_tts_abc123.ogg` — play this file on mvoice
2. **Bridge → RenPy**: `{emotion_text}/g{action}` — display this text (existing protocol)

The submod handles the `VOICE:` prefix by playing the file on the `mvoice` channel before processing the text response.

### Why This Approach

| Aspect | simpleaudio in Bridge | mvoice Channel in RenPy |
|--------|----------------------|------------------------|
| Volume control | System-level only | RenPy SFX mixer |
| Audio format | WAV only | OGG, MP3, WAV |
| Dependency | Requires simpleaudio | No extra dependency |
| Integration | External to game | Part of game audio |
| Fixes dead code | No | Yes — uses mvoice |

## Detailed Implementation Steps

### 7.1 TTS Handler

Create `harmony_bridge/tts_handler.py`:

```python
"""
TTS Handler - Integrates with Harmony Link's TTS module.
Saves audio files for RenPy playback on the mvoice channel.
Replaces local Coqui/Tortoise TTS and voicing.py.
"""
import asyncio
import logging
import os
import shutil
import uuid

from harmony_bridge.hl_events import (
    HarmonyLinkEvent,
    EVENT_STATE_NEW,
    EVENT_STATE_SUCCESS,
    EVENT_TYPE_TTS_GENERATE_SPEECH,
    EVENT_TYPE_TTS_PLAYBACK_DONE,
    EVENT_TYPE_AI_SPEECH,
    UTTERANCE_VERBAL,
)

logger = logging.getLogger(__name__)

# Path where RenPy can access TTS audio files
# Relative to the MonikA.I game directory
RENPY_AUDIO_DIR = os.path.join(
    "game", "Submods", "AI_submod", "audio"
)


class TTSHandler:
    """Handles TTS generation requests and delivers audio to RenPy."""

    def __init__(self, config, hl_client, event_registry, tcp_server):
        self.config = config
        self.hl_client = hl_client
        self.tcp_server = tcp_server

        self.enabled = config.tts.get("enabled", True)
        self.output_type = config.tts.get("output_type", "file")

        # Ensure RenPy audio output directory exists
        os.makedirs(RENPY_AUDIO_DIR, exist_ok=True)

        # Track pending TTS requests: request_id -> client_id
        self._pending_tts = {}

        # Register for AI_SPEECH events (contains TTS audio)
        if self.enabled:
            event_registry.register(EVENT_TYPE_AI_SPEECH, self._on_ai_speech)

    async def request_tts(self, text: str, client_id):
        """
        Request TTS generation from Harmony Link.

        Args:
            text: Text to generate speech for
            client_id: RenPy client to deliver audio to
        """
        if not self.enabled:
            return

        # Strip RenPy markup (matching play_tts.py behavior)
        import re
        clean_text = text.replace("\n", " ")
        clean_text = clean_text.replace("{i}", "")
        clean_text = clean_text.replace("{/i}", ".")
        clean_text = clean_text.replace("~", "!")
        clean_text = re.sub(r'\{.*?\}', '', clean_text)
        clean_text = re.sub(r'\\u[0-9a-fA-F]{4}', '', clean_text)

        if not clean_text.strip():
            return

        request_id = str(uuid.uuid4())
        self._pending_tts[request_id] = client_id

        tts_event = HarmonyLinkEvent(
            event_id=request_id,
            event_type=EVENT_TYPE_TTS_GENERATE_SPEECH,
            status=EVENT_STATE_NEW,
            payload={
                "utterance": {
                    "message_id": request_id,
                    "entity_id": "monika",
                    "type": UTTERANCE_VERBAL,
                    "content": clean_text,
                    "audio": "",
                    "audio_file": "",
                    "audio_type": "wav",
                },
                "tts_output_type": self.output_type,
            }
        )

        await self.hl_client.send_event(tts_event)
        logger.info("TTS requested for: %s (id: %s)", clean_text[:50], request_id)

    def _on_ai_speech(self, event: HarmonyLinkEvent):
        """
        Handle AI_SPEECH event with TTS audio.
        Saves audio file and sends VOICE command to RenPy.
        """
        if event.status != EVENT_STATE_SUCCESS:
            return

        payload = event.payload
        if isinstance(payload, dict):
            utterance = payload
        else:
            return

        audio_file = utterance.get("audio_file", "")
        audio_data = utterance.get("audio", "")

        if not audio_file and not audio_data:
            return

        request_id = event.event_id
        client_id = self._pending_tts.pop(request_id, None)

        if audio_file:
            self._handle_audio_file(audio_file, client_id)
        elif audio_data:
            self._handle_audio_binary(audio_data, request_id, client_id)

    def _handle_audio_file(self, audio_file: str, client_id):
        """Copy audio to RenPy-accessible directory and send VOICE command."""
        try:
            filename = os.path.basename(audio_file)
            local_path = os.path.join(RENPY_AUDIO_DIR, filename)

            if os.path.exists(audio_file):
                shutil.copy2(audio_file, local_path)
                logger.info("TTS audio saved for RenPy: %s", local_path)
            else:
                logger.warning("TTS audio file not found: %s", audio_file)
                return

            # Send VOICE command to RenPy
            self._send_voice_command(filename, client_id)

            # Cleanup: tell Harmony Link to delete the source file
            asyncio.create_task(self._send_playback_done(audio_file))

        except Exception as e:
            logger.error("Error handling TTS audio file: %s", e)

    def _handle_audio_binary(self, audio_data: str, request_id: str, client_id):
        """Save base64 audio data and send VOICE command to RenPy."""
        import base64

        try:
            audio_bytes = base64.b64decode(audio_data)
            filename = f"harmony_tts_{request_id[:8]}.wav"
            local_path = os.path.join(RENPY_AUDIO_DIR, filename)

            with open(local_path, "wb") as f:
                f.write(audio_bytes)

            logger.info("TTS audio saved for RenPy: %s", local_path)
            self._send_voice_command(filename, client_id)

            asyncio.create_task(self._send_playback_done(local_path))

        except Exception as e:
            logger.error("Error saving TTS audio: %s", e)

    def _send_voice_command(self, filename: str, client_id):
        """
        Send VOICE command to RenPy via TCP.
        RenPy submod will play this on the mvoice channel.
        """
        # Relative path from game directory that RenPy can resolve
        voice_path = f"Submods/AI_submod/audio/{filename}"
        command = f"VOICE:{voice_path}"

        if client_id and self.tcp_server:
            asyncio.create_task(
                self.tcp_server.send_to_client(client_id, command)
            )
            logger.info("Sent VOICE command: %s", command)

    async def _send_playback_done(self, audio_file: str):
        """Send TTS_PLAYBACK_DONE to Harmony Link to clean up cached audio."""
        done_event = HarmonyLinkEvent(
            event_id="playback_done",
            event_type=EVENT_TYPE_TTS_PLAYBACK_DONE,
            status=EVENT_STATE_NEW,
            payload=audio_file,
        )
        await self.hl_client.send_event(done_event)
        logger.debug("Sent TTS_PLAYBACK_DONE for: %s", audio_file)

    def cleanup_old_audio(self, max_files=20):
        """Remove old TTS audio files to prevent disk buildup."""
        try:
            files = [
                os.path.join(RENPY_AUDIO_DIR, f)
                for f in os.listdir(RENPY_AUDIO_DIR)
                if f.startswith("harmony_tts_")
            ]
            files.sort(key=os.path.getmtime)
            for old_file in files[:-max_files]:
                os.remove(old_file)
                logger.debug("Cleaned up old TTS audio: %s", old_file)
        except Exception as e:
            logger.error("Error cleaning up TTS audio: %s", e)
```

### 7.2 Integration with Translator

The TTS handler is called after the AI response is received:

```python
# In translator.py, after receiving AI response:
if self.tts_handler.enabled:
    await self.tts_handler.request_tts(response_text, client_id)
    # Wait briefly for TTS audio to arrive before sending text
    # The AI_SPEECH event handler will send VOICE command when audio arrives
    await asyncio.sleep(0.1)  # Small delay to allow VOICE command to arrive first

# Then send the text response to RenPy as normal
```

### 7.3 RenPy Submod Change: Handle VOICE Command

A small additive change in the submod to handle the `VOICE:` command. See [`9-1-RenPySubmodUpdates.md`](9-1-RenPySubmodUpdates.md) for details.

The change adds a check in the message receiving loop:

```renpy
# In monikai_chat.rpy, monikai_get_actions label:
$ message_received = receiveMessage()

# Handle VOICE command (play TTS audio on mvoice channel)
if message_received.startswith("VOICE:"):
    $ voice_path = message_received.replace("VOICE:", "")
    $ renpy.music.play(voice_path, channel="mvoice", loop=False)
    # Wait for the actual text response
    $ message_received = receiveMessage()
```

### 7.4 Optional: Replace voicing.py for Always-On Voicing

See [`7-2-TTSAudioProtocol.md`](7-2-TTSAudioProtocol.md) for the optional enhancement to replace `voicing.py` entirely by listening on port 12344 and using the mvoice channel for all dialogue.

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `harmony_bridge/tts_handler.py` | Create | TTS request, audio saving, VOICE command to RenPy |
| `harmony_bridge/translator.py` | Modify | Call TTS handler after AI response |
| `game/Submods/AI_submod/monikai_chat.rpy` | Modify | Handle VOICE: command prefix |

## Codebase Mapping Documents Consulted

- [`voicing.py`](../../voicing.py) — Voice server on port 12344, Coqui YourTTS, simpleaudio playback
- [`monikai_voicing.rpy`](../../game/Submods/AI_submod/monikai_voicing.rpy) — mvoice channel registration, renpy.say monkey-patch, unused receiveMessage
- [`main.py:120-152`](../../main.py:120) — TTS model initialization
- [`main.py:527-543`](../../main.py:527) — TTS playback in main loop
- [`scripts/play_tts.py`](../../scripts/play_tts.py) — play_TTS function with markup stripping
- [`game/Submods/AI_submod/audio/`](../../game/Submods/AI_submod/audio/) — Existing audio directory
- VNGE [`text_to_speech.py`](vnge-harmony-link-plugin/src/harmony_modules/text_to_speech.py) — TTS event handling, playback queue, cleanup
- [RenPy Audio Documentation](https://www.renpy.org/doc/html/audio.html) — renpy.music.play, register_channel

## Progress Checklist

- [ ] Implement `TTSHandler` class with RenPy audio delivery
- [ ] Implement `request_tts()` — send TTS_GENERATE_SPEECH to Harmony Link
- [ ] Implement `_on_ai_speech()` — receive audio from AI_SPEECH events
- [ ] Implement `_handle_audio_file()` — copy to RenPy audio directory
- [ ] Implement `_handle_audio_binary()` — save base64 audio for RenPy
- [ ] Implement `_send_voice_command()` — send VOICE: path to RenPy via TCP
- [ ] Implement `_send_playback_done()` — cleanup notification
- [ ] Implement `cleanup_old_audio()` — prevent disk buildup
- [ ] Add RenPy markup stripping (matching play_tts.py behavior)
- [ ] Integrate TTS handler call in translator after AI response
- [ ] Add VOICE: command handler in monikai_chat.rpy submod
- [ ] Test: TTS audio saves to RenPy-accessible directory
- [ ] Test: VOICE command triggers playback on mvoice channel
- [ ] Test: Audio plays through RenPy SFX mixer with volume control
