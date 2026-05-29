# Phase 8: STT Integration (Microphone → Harmony Link STT → Text)

## Objective

Implement STT integration that captures microphone audio and sends it to Harmony Link's STT module for transcription. This replaces the local Whisper-based STT in [`main.py:156-180`](../../main.py:156). Includes optional VAD (Voice Activity Detection) support when the Harmony Link entity has it configured.

## Background

### Original STT System
- [`main.py:156-180`](../../main.py:156): Local OpenAI Whisper model
- Uses `speech_recognition` library with `pyaudio` for microphone capture
- Triggered by `"begin_record"` command from RenPy
- Sends `"yes"` or `"no"` back to RenPy to confirm mic availability
- Fixed recording duration (no silence detection)

### Harmony Link STT Flow

```mermaid
sequenceDiagram
    participant R as RenPy
    participant B as Bridge
    participant HL as Harmony Link
    participant STT as STT Provider

    R->>B: begin_record/g0
    B->>R: yes
    B->>HL: STT_START_LISTEN with params
    HL->>B: STT_FETCH_MICROPHONE - request audio chunk
    B->>HL: STT_FETCH_MICROPHONE_RESULT - audio data
    Note over HL: Transcribe audio
    HL->>B: STT_OUTPUT_TEXT with transcription
    B->>HL: STT_STOP_LISTEN
    B->>B: Use transcribed text as user message
```

## Investigation Findings: Harmony Link STT VAD

### VAD Architecture

VAD is **server-side** — Harmony Link handles all voice activity detection. The bridge just needs to stream audio chunks and handle VAD events.

#### VAD Client Interface

From [`modules/stt/client.go`](harmony-link-private/modules/stt/client.go):

```go
type VADClient interface {
    ConnectToBackend() error
    DetectVoiceActivity(audioData []byte) (bool, error)
}
```

Supported VAD providers: `harmonyspeech`, `openai`

#### VAD Configuration

VAD is configured per-entity in Harmony Link's STT module config ([`config/types.go`](harmony-link-private/config/types.go)):

```go
type STTConfig struct {
    Transcription TranscriptionConfig
    VAD           VADConfig
}
```

If `vad.provider` is not `"disabled"`, VAD is available for that entity.

#### How VAD Works in the Streaming Pipeline

From [`modules/stt.go:748-831`](harmony-link-private/modules/stt.go):

1. Bridge sends `STT_START_LISTEN` with `auto_vad: true` and `result_mode: "return"`
2. HL requests audio chunks via `STT_FETCH_MICROPHONE` events
3. Bridge responds with `STT_FETCH_MICROPHONE_RESULT` containing audio data
4. HL runs VAD on each chunk via `vadClient.DetectVoiceActivity()`
5. **Voice detected**: HL sends `STT_SPEECH_STARTED`, adds chunk to transcription queue
6. **No voice for N chunks** (threshold): HL sends `STT_SPEECH_STOPPED`, dispatches transcription
7. HL sends `STT_OUTPUT_TEXT` with the final transcription

#### VAD Events

| Event | Direction | Description |
|-------|-----------|-------------|
| `STT_START_LISTEN` | Bridge → HL | Start recording with `auto_vad` and `result_mode` params |
| `STT_STOP_LISTEN` | Bridge → HL | Stop recording |
| `STT_FETCH_MICROPHONE` | HL → Bridge | Request audio chunk with `start_byte` and `bytes_count` |
| `STT_FETCH_MICROPHONE_RESULT` | Bridge → HL | Audio data response with base64 audio bytes |
| `STT_SPEECH_STARTED` | HL → Bridge | Voice activity detected — user started talking |
| `STT_SPEECH_STOPPED` | HL → Bridge | Voice activity ended — user stopped talking |
| `STT_OUTPUT_TEXT` | HL → Bridge | Transcription result |

#### ListenParams Structure

From [`modules/stt/base.go`](harmony-link-private/modules/stt/base.go):

```go
type ListenParams struct {
    AutoVAD    bool   `json:"auto_vad"`
    ResultMode string `json:"result_mode"` // "process" or "return"
    Channels   int    `json:"channels"`
    BitDepth   int    `json:"bit_depth"`
    SampleRate int    `json:"sample_rate"`
}
```

- `result_mode: "process"` — HL processes transcription internally through cognition pipeline
- `result_mode: "return"` — HL returns transcription via `STT_OUTPUT_TEXT` event for the bridge to handle

### VNGE Plugin Reference Implementation

The VNGE plugin ([`speech_to_text.py`](vnge-harmony-link-plugin/src/harmony_modules/speech_to_text.py)) implements the full streaming pattern:

1. `start_listen()` — starts continuous recording, sends `STT_START_LISTEN` with `auto_vad` from config
2. `MicrophoneRecordingThread` — continuously captures audio into a ring buffer
3. `process_recording_request()` — handles `STT_FETCH_MICROPHONE` by slicing requested bytes from buffer
4. `stop_listen()` — sends `STT_STOP_LISTEN`, stops recording
5. `handle_event()` — handles `STT_OUTPUT_TEXT`, `STT_SPEECH_STARTED`, `STT_SPEECH_STOPPED`

### Key Differences: VNGE vs Bridge

| Aspect | VNGE Plugin | MonikA.I Bridge |
|--------|-------------|-----------------|
| Audio capture | Unity Microphone API | pyaudio |
| Buffer management | Ring buffer with wrap-around | Simple bytearray |
| Recording trigger | `start_listen()` / `stop_listen()` | `begin_record` from RenPy |
| VAD events | Forwarded to other entities | Used for UI feedback in RenPy |
| Result mode | Both process and return | return (bridge handles text) |

## Detailed Implementation Steps

### 8.1 STT Handler (Two Modes)

Create `harmony_bridge/stt_handler.py` with support for both simple and VAD-enhanced modes:

```python
"""
STT Handler - Integrates with Harmony Link's STT module.
Supports two modes:
  - Simple: Record fixed duration, send audio, get transcription
  - VAD: Stream audio to HL, let HL detect speech start/stop, get transcription
"""
import asyncio
import base64
import logging
import os
import struct
import threading
import uuid

from harmony_bridge.hl_events import (
    HarmonyLinkEvent,
    EVENT_STATE_NEW,
    EVENT_STATE_SUCCESS,
    EVENT_TYPE_STT_INPUT_AUDIO,
    EVENT_TYPE_STT_OUTPUT_TEXT,
    EVENT_TYPE_STT_START_LISTEN,
    EVENT_TYPE_STT_STOP_LISTEN,
    EVENT_TYPE_STT_SPEECH_STARTED,
    EVENT_TYPE_STT_SPEECH_STOPPED,
    EVENT_TYPE_STT_FETCH_MICROPHONE,
    EVENT_TYPE_STT_FETCH_MICROPHONE_RESULT,
)

logger = logging.getLogger(__name__)

RESULT_MODE_PROCESS = "process"
RESULT_MODE_RETURN = "return"


class STTHandler:
    """Handles microphone recording and STT via Harmony Link."""

    def __init__(self, config, hl_client, event_registry, tcp_server):
        self.config = config
        self.hl_client = hl_client
        self.tcp_server = tcp_server

        self.enabled = config.stt.get("enabled", True)
        self.sample_rate = config.stt.get("sample_rate", 16000)
        self.channels = config.stt.get("channels", 1)
        self.bit_depth = config.stt.get("bit_depth", 16)

        # VAD configuration
        self.vad_enabled = config.stt.get("vad_enabled", False)
        self.vad_auto_detect = config.stt.get("vad_auto_detect", True)

        # Recording state
        self._is_recording = False
        self._recording_buffer = bytearray()
        self._recording_thread = None
        self._audio_interface = None
        self._buffer_lock = threading.Lock()
        self._total_bytes_recorded = 0

        # STT result state
        self._stt_result = None
        self._stt_event = asyncio.Event()

        # VAD state
        self._is_user_speaking = False

        # Register for all STT events from Harmony Link
        if self.enabled:
            event_registry.register(EVENT_TYPE_STT_OUTPUT_TEXT, self._on_stt_output)
            event_registry.register(EVENT_TYPE_STT_SPEECH_STARTED, self._on_speech_started)
            event_registry.register(EVENT_TYPE_STT_SPEECH_STOPPED, self._on_speech_stopped)
            event_registry.register(EVENT_TYPE_STT_FETCH_MICROPHONE, self._on_fetch_microphone)

    @property
    def is_available(self):
        """Check if microphone is available."""
        if not self.enabled:
            return False
        try:
            import pyaudio
            return True
        except ImportError:
            return False

    # === Simple Mode: Fixed-duration recording ===

    async def handle_begin_record(self, client_id) -> str:
        """
        Handle 'begin_record' command from RenPy.
        Works in both simple and VAD modes.

        Returns:
            "yes" if microphone is ready, "no" if STT unavailable
        """
        if not self.is_available:
            logger.warning("STT requested but microphone not available")
            return "no"

        self._stt_result = None
        self._stt_event.clear()
        self._is_user_speaking = False

        if self.vad_enabled:
            # VAD mode: Start streaming to HL
            return await self._start_vad_recording(client_id)
        else:
            # Simple mode: Fixed-duration recording
            return await self._start_simple_recording(client_id)

    async def _start_simple_recording(self, client_id):
        """Simple mode: record for fixed duration, send all at once."""
        self._start_recording()

        record_timeout = self.config.stt.get("record_timeout", 10)
        await asyncio.sleep(record_timeout)
        self._stop_recording()

        if len(self._recording_buffer) > 0:
            await self._send_audio_direct(client_id)

            try:
                await asyncio.wait_for(self._stt_event.wait(), timeout=30)
            except asyncio.TimeoutError:
                logger.error("Timeout waiting for STT transcription")
                return "no"

        return "yes"

    async def _start_vad_recording(self, client_id):
        """VAD mode: start continuous recording and streaming to HL."""
        # Send STT_START_LISTEN to Harmony Link
        listen_event = HarmonyLinkEvent(
            event_id="start_listen",
            event_type=EVENT_TYPE_STT_START_LISTEN,
            status=EVENT_STATE_NEW,
            payload={
                "auto_vad": True,
                "result_mode": RESULT_MODE_RETURN,
                "channels": self.channels,
                "bit_depth": self.bit_depth,
                "sample_rate": self.sample_rate,
            }
        )
        await self.hl_client.send_event(listen_event)

        # Start continuous recording
        self._start_recording()

        # Wait for transcription result (HL will request chunks via FETCH_MICROPHONE)
        try:
            await asyncio.wait_for(self._stt_event.wait(), timeout=60)
        except asyncio.TimeoutError:
            logger.error("Timeout waiting for VAD STT transcription")
            # Send stop listen
            await self._send_stop_listen()
            self._stop_recording()
            return "no"

        # Stop recording and notify HL
        self._stop_recording()
        await self._send_stop_listen()

        return "yes"

    # === VAD Event Handlers ===

    def _on_fetch_microphone(self, event: HarmonyLinkEvent):
        """
        Handle STT_FETCH_MICROPHONE from HL.
        HL requests a slice of audio from our recording buffer.
        """
        payload = event.payload
        if isinstance(payload, dict):
            start_byte = payload.get("start_byte", 0)
            bytes_count = payload.get("bytes_count", self.sample_rate * self.channels * 2 * 5)
        else:
            return

        # Wait until we have enough data in the buffer
        event_id = event.event_id
        threading.Thread(
            target=self._process_fetch_request,
            args=(event_id, start_byte, bytes_count),
            daemon=True
        ).start()

    def _process_fetch_request(self, event_id, start_byte, bytes_count):
        """Process a fetch microphone request in a thread."""
        end_byte = start_byte + bytes_count

        # Wait for buffer to fill
        while self._is_recording:
            with self._buffer_lock:
                buffer_size = len(self._recording_buffer)
            if buffer_size >= end_byte:
                break
            import time
            time.sleep(0.1)

        # Slice the requested audio
        with self._buffer_lock:
            actual_start = max(0, start_byte)
            actual_end = min(len(self._recording_buffer), end_byte)
            audio_bytes = bytes(self._recording_buffer[actual_start:actual_end])

        if not audio_bytes:
            logger.warning("No audio data available for fetch request")
            return

        # Encode and send result
        encoded = base64.b64encode(audio_bytes).decode("utf-8")

        result_event = HarmonyLinkEvent(
            event_id=event_id,
            event_type=EVENT_TYPE_STT_FETCH_MICROPHONE_RESULT,
            status=EVENT_STATE_NEW,
            payload={
                "audio_bytes": encoded,
                "channels": self.channels,
                "bit_depth": self.bit_depth,
                "sample_rate": self.sample_rate,
            }
        )

        # Schedule the send in the event loop
        asyncio.create_task(self.hl_client.send_event(result_event))
        logger.debug("Sent STT_FETCH_MICROPHONE_RESULT: %d bytes from %d",
                     len(audio_bytes), start_byte)

    def _on_speech_started(self, event: HarmonyLinkEvent):
        """Handle STT_SPEECH_STARTED — user started talking."""
        self._is_user_speaking = True
        logger.info("VAD: User started speaking")
        # Could notify RenPy to show "listening..." indicator

    def _on_speech_stopped(self, event: HarmonyLinkEvent):
        """Handle STT_SPEECH_STOPPED — user stopped talking."""
        self._is_user_speaking = False
        logger.info("VAD: User stopped speaking")

    def _on_stt_output(self, event: HarmonyLinkEvent):
        """Handle STT_OUTPUT_TEXT from Harmony Link."""
        payload = event.payload
        if isinstance(payload, dict):
            text = payload.get("text", payload.get("content", ""))
        elif isinstance(payload, str):
            text = payload
        else:
            text = ""

        logger.info("STT transcription: %s", text)
        self._stt_result = text
        self._stt_event.set()

    # === Audio Recording ===

    def _start_recording(self):
        """Start recording from microphone."""
        try:
            import pyaudio

            self._recording_buffer = bytearray()
            self._total_bytes_recorded = 0
            self._is_recording = True

            self._audio_interface = pyaudio.PyAudio()

            self._recording_thread = threading.Thread(
                target=self._record_loop,
                daemon=True
            )
            self._recording_thread.start()

            logger.info("Microphone recording started")

        except Exception as e:
            logger.error("Failed to start recording: %s", e)
            self._is_recording = False

    def _record_loop(self):
        """Recording loop that runs in a separate thread."""
        import pyaudio

        try:
            stream = self._audio_interface.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                frames_per_buffer=1024,
            )

            while self._is_recording:
                data = stream.read(1024, exception_on_overflow=False)
                with self._buffer_lock:
                    self._recording_buffer.extend(data)
                    self._total_bytes_recorded += len(data)

            stream.stop_stream()
            stream.close()

        except Exception as e:
            logger.error("Recording error: %s", e)

    def _stop_recording(self):
        """Stop recording."""
        self._is_recording = False
        if self._recording_thread:
            self._recording_thread.join(timeout=2)

        if self._audio_interface:
            self._audio_interface.terminate()
            self._audio_interface = None

        logger.info("Recording stopped. Buffer: %d bytes", len(self._recording_buffer))

    # === Direct Audio Send (Simple Mode) ===

    async def _send_audio_direct(self, client_id):
        """Send recorded audio directly for transcription (simple mode)."""
        request_id = str(uuid.uuid4())

        audio_base64 = base64.b64encode(
            bytes(self._recording_buffer)
        ).decode("utf-8")

        stt_event = HarmonyLinkEvent(
            event_id=request_id,
            event_type=EVENT_TYPE_STT_INPUT_AUDIO,
            status=EVENT_STATE_NEW,
            payload={
                "audio": audio_base64,
                "audio_type": "wav",
                "sample_rate": self.sample_rate,
                "channels": self.channels,
                "language": "en",
            }
        )

        await self.hl_client.send_event(stt_event)
        logger.info("Sent STT_INPUT_AUDIO (%d bytes)", len(self._recording_buffer))

    async def _send_stop_listen(self):
        """Send STT_STOP_LISTEN to Harmony Link."""
        stop_event = HarmonyLinkEvent(
            event_id="stop_listen",
            event_type=EVENT_TYPE_STT_STOP_LISTEN,
            status=EVENT_STATE_NEW,
            payload={}
        )
        await self.hl_client.send_event(stop_event)

    # === Public API ===

    def get_transcription(self) -> str:
        """Get the last STT transcription result."""
        return self._stt_result or ""

    def detect_vad_capability(self, entity_capabilities: dict):
        """
        Auto-detect VAD capability from entity capabilities.
        Called when entity config is received from Harmony Link.
        """
        if not self.vad_auto_detect:
            return

        stt_caps = entity_capabilities.get("stt", {})
        vad_available = stt_caps.get("vad", False)

        if vad_available and not self.vad_enabled:
            logger.info("VAD capability detected from entity config, enabling VAD mode")
            self.vad_enabled = True
        elif not vad_available and self.vad_enabled:
            logger.info("VAD not available in entity config, disabling VAD mode")
            self.vad_enabled = False
```

### 8.2 Integration with Translator

Update the translator to handle voice messages through the STT handler:

```python
# In translator.py handle_renpy_message():
elif msg_type == "voice":
    stt_result = await self.stt_handler.handle_begin_record(client_id)
    if stt_result == "yes":
        # Send "yes" to RenPy to confirm mic is ready
        await self.tcp_server.send_to_client(client_id, "yes")

        # Get transcription
        transcription = self.stt_handler.get_transcription()
        if transcription:
            # Process as normal text message
            await self._send_user_utterance(transcription, client_id, step)
            return await self._wait_for_response(client_id, timeout=120)
    else:
        return "no"
```

### 8.3 Configuration

```yaml
# config.yaml STT section
stt:
  enabled: true
  sample_rate: 16000
  channels: 1
  bit_depth: 16
  record_timeout: 10  # seconds (simple mode only)

  # VAD configuration
  vad_enabled: false      # Enable VAD mode (auto-overridden if auto_detect is true)
  vad_auto_detect: true   # Auto-detect VAD from HL entity capabilities
```

## Files to Create/Modify

| File | Action | Purpose |
|------|--------|---------|
| `harmony_bridge/stt_handler.py` | Create | STT recording, VAD streaming, transcription |
| `harmony_bridge/translator.py` | Modify | Add voice message handling |
| `config.yaml` | Modify | Add STT/VAD configuration |

## Codebase Mapping Documents Consulted

- [`main.py:156-180`](../../main.py:156) — Original Whisper STT with pyaudio
- [`main.py:412-433`](../../main.py:412) — Original `begin_record` handling
- [`monikai_chat.rpy:428-455`](../../game/Submods/AI_submod/monikai_chat.rpy:428) — RenPy voice chat flow
- HL [`modules/stt.go:611-831`](harmony-link-private/modules/stt.go:611) — ListenToPluginAudioStream, VAD processing, streaming pipeline
- HL [`modules/stt/client.go`](harmony-link-private/modules/stt/client.go) — VADClient interface
- HL [`modules/stt/base.go`](harmony-link-private/modules/stt/base.go) — ListenParams, AudioChunk, FetchMicrophoneChunk
- HL [`events/events.go:39-47`](harmony-link-private/events/events.go:39) — STT event types
- VNGE [`speech_to_text.py`](vnge-harmony-link-plugin/src/harmony_modules/speech_to_text.py) — Full streaming STT implementation with VAD

## Progress Checklist

- [ ] Implement `STTHandler` class with dual-mode support
- [ ] Implement simple mode: fixed-duration recording + direct audio send
- [ ] Implement VAD mode: continuous recording + streaming to HL
- [ ] Implement `_start_recording()` with pyaudio
- [ ] Implement `_record_loop()` with thread-safe buffer
- [ ] Implement `_on_fetch_microphone()` — respond to HL audio chunk requests
- [ ] Implement `_on_stt_output()` — receive transcription results
- [ ] Implement `_on_speech_started()` / `_on_speech_stopped()` — VAD events
- [ ] Implement `_send_stop_listen()` — cleanup
- [ ] Implement `detect_vad_capability()` — auto-detect from entity config
- [ ] Handle `begin_record` → `yes`/`no` flow matching original protocol
- [ ] Update translator to handle voice messages via STT handler
- [ ] Handle missing `pyaudio` gracefully (STT disabled)
- [ ] Test: Simple mode recording produces transcription
- [ ] Test: VAD mode streams audio and detects speech boundaries
- [ ] Test: VAD auto-detection from entity capabilities
